from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

import logging
logger = logging.getLogger(__name__)

from apps.orders.models import Order, OrderStatus
from .models import Payment, PaymentMethod, PaymentStatus
from .processing import (
    cancel_unpaid_order,
    dispatch_post_payment_tasks,
    process_successful_payment,
    restore_stock,
    sync_card_payment,
)
from .serializers import ProcessPaymentSerializer, PaymentSerializer, RefundSerializer
from .services import EfiCardService, EfiPixService, PixService

class PaymentViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PaymentSerializer
    queryset = Payment.objects.all()
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        # Sem isto, GET /payments/ listava os pagamentos de TODOS os usuários.
        return Payment.objects.filter(order__user=self.request.user)

    def create(self, request, *args, **kwargs):
        return Response(
            {"detail": "Utilize POST /api/v1/payments/process/ para iniciar o checkout."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    def retrieve(self, request, pk=None):
        try:
            payment = Payment.objects.get(id=pk, order__user=request.user)
        except Payment.DoesNotExist:
            return Response({"detail": "Pagamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)
        return Response(self.get_serializer(payment).data)

_CARD_STATE = {
    PaymentStatus.APPROVED: "O pagamento deste pedido acabou de ser aprovado. Atualize a página.",
    PaymentStatus.PENDING: "Seu cartão ainda está em análise. Aguarde alguns minutos.",
    PaymentStatus.IN_PROCESS: "Seu cartão ainda está em análise. Aguarde alguns minutos.",
}


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def process_payment_view(request):
    """
    POST /api/v1/payments/process/
    Processa o pagamento via Efí.
    """
    serializer = ProcessPaymentSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    
    order = Order.objects.get(id=serializer.validated_data["order_id"])
    method = serializer.validated_data["payment_method"]

    is_card = method in (PaymentMethod.CREDIT_CARD, PaymentMethod.DEBIT_CARD)
    # Cartão em análise ainda pode ser aprovado: outra cobrança agora seria cobrar duas vezes.
    previous = Payment.objects.filter(order=order).first()
    if previous and previous.method != PaymentMethod.PIX and previous.efi_charge_id and sync_card_payment(previous) != PaymentStatus.REJECTED:
        return Response({"detail": _CARD_STATE.get(previous.status, "Este pedido já tem um pagamento em andamento.")},
                        status=status.HTTP_409_CONFLICT)
    with transaction.atomic():
        # Trava o pedido: dois cliques em "pagar" não podem virar duas cobranças no cartão.
        order = Order.objects.select_for_update().get(pk=order.pk)
        if order.status != OrderStatus.PENDING:
            return Response({"detail": "Este pedido não está mais aguardando pagamento."},
                            status=status.HTTP_409_CONFLICT)
        payment, _ = Payment.objects.get_or_create(
            order=order,
            defaults={"method": method, "amount": order.total, "status": PaymentStatus.PENDING},
        )
        if payment.status == PaymentStatus.IN_PROCESS and payment.updated_at > timezone.now() - timedelta(minutes=3):
            return Response({"detail": "Seu pagamento já está sendo processado. Aguarde um instante."},
                            status=status.HTTP_409_CONFLICT)
        payment.method = method
        payment.efi_charge_id = ""  # a cobrança anterior, se houve, foi recusada
        payment.amount = order.total
        payment.status = PaymentStatus.IN_PROCESS if is_card else PaymentStatus.PENDING
        payment.save()

    if method == PaymentMethod.PIX:
        if EfiPixService.is_configured():
            try:
                txid, copia_cola, qr_base64 = EfiPixService.create_charge(order)
            except Exception as exc:
                logger.error("Falha ao criar cobrança PIX no Efí: %s", exc)
                return Response(
                    {"detail": "Não conseguimos gerar o Pix agora. Tente de novo em instantes ou pague com cartão."},
                    status=status.HTTP_502_BAD_GATEWAY,
                )
            payment.efi_txid = txid
            payment.raw_response = {"provider": "efi", "txid": txid}
        elif settings.ALLOW_MOCK_INTEGRATIONS:
            copia_cola, qr_base64 = PixService.generate_brcode(order)
            payment.raw_response = {"provider": "local"}
        else:
            logger.error("Pix solicitado sem credenciais do Efí configuradas.")
            return Response(
                {"detail": "O pagamento por Pix está indisponível no momento. Pague com cartão."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        payment.pix_qr_code = copia_cola
        payment.pix_qr_code_base64 = qr_base64
        payment.save()
        try:
            from apps.users.notifications import notify_order_pending_customer
            notify_order_pending_customer(order)
        except Exception as e:
            logger.error("Falha ao enviar notificacao de PIX pendente: %s", e)

        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)

    elif is_card:
        response = EfiCardService.create_card_charge(
            order=order,
            payment_token=serializer.validated_data["payment_token"],
            installments=serializer.validated_data["installments"],
            customer_data=serializer.validated_data["customer"],
            billing_address=serializer.validated_data["billing_address"]
        )
        
        if response.get("success"):
            payment.efi_charge_id = response.get("charge_id")
            payment.raw_response = response.get("raw_response")
            
            charge_status = (response.get("status") or "").lower()
            if charge_status in EfiCardService.PAID:
                processed = process_successful_payment(
                    order, raw_response=response.get("raw_response"), charge_id=response.get("charge_id")
                )
                if processed:
                    dispatch_post_payment_tasks(order)
                payment.refresh_from_db()
            elif charge_status in EfiCardService.REFUSED:
                payment.status = PaymentStatus.REJECTED
                payment.save()
                return Response({"detail": "O cartão foi recusado. Confira os dados ou pague de outra forma."},
                                status=status.HTTP_400_BAD_REQUEST)
            else:
                # Em análise: sync_card_payments confere a cada 5 minutos.
                payment.status = PaymentStatus.PENDING
                payment.save()

            return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)
        else:
            payment.status = PaymentStatus.REJECTED
            payment.save()
            return Response(
                {"detail": response.get("error", "Erro ao processar cartão.")},
                status=status.HTTP_400_BAD_REQUEST
            )


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def simulate_pix_payment_view(request, pk):
    """
    POST /api/v1/payments/{id}/simulate-pix/
    """
    if not settings.DEBUG:
        return Response({"detail": "Indisponível em produção."}, status=status.HTTP_403_FORBIDDEN)

    try:
        payment = Payment.objects.get(id=pk, order__user=request.user, method=PaymentMethod.PIX)
    except Payment.DoesNotExist:
        return Response({"detail": "Pagamento PIX não encontrado."}, status=status.HTTP_404_NOT_FOUND)

    processed = process_successful_payment(
        payment.order, raw_response={"simulated_pix": True, "metadata": {"type": "pix"}}
    )
    if processed:
        dispatch_post_payment_tasks(payment.order)

    payment.refresh_from_db()
    return Response(PaymentSerializer(payment, context={"request": request}).data)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def confirm_pix_view(request, pk):
    """
    POST /api/v1/payments/{id}/confirm-pix/
    Consulta a cobrança no Efí (polling).
    """
    try:
        payment = Payment.objects.get(id=pk, order__user=request.user, method=PaymentMethod.PIX)
    except Payment.DoesNotExist:
        return Response({"detail": "Pagamento PIX não encontrado."}, status=status.HTTP_404_NOT_FOUND)

    if payment.status == PaymentStatus.APPROVED:
        return Response(PaymentSerializer(payment, context={"request": request}).data)

    txid = payment.efi_txid
    if not (txid and EfiPixService.is_configured()):
        return Response(
            {"detail": "Confirmação automática indisponível; aguardando baixa.", "status": payment.status},
            status=status.HTTP_202_ACCEPTED,
        )

    if EfiPixService.is_paid(txid):
        processed = process_successful_payment(
            payment.order, raw_response={"provider": "efi", "txid": txid, "metadata": {"type": "pix"}}
        )
        if processed:
            dispatch_post_payment_tasks(payment.order)
        payment.refresh_from_db()
        return Response(PaymentSerializer(payment, context={"request": request}).data)

    return Response(
        {"detail": "Pagamento ainda não identificado.", "status": payment.status},
        status=status.HTTP_202_ACCEPTED,
    )


@csrf_exempt
@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def efi_webhook(request):
    """
    POST /api/v1/payments/efi-webhook/
    """
    import hmac as _hmac
    import logging
    from decimal import Decimal, InvalidOperation

    logger = logging.getLogger(__name__)

    # O endpoint é público (o Efí não autentica por JWT). Sem prova de origem,
    # qualquer um que soubesse um txid marcaria o pedido como pago. O segredo vai
    # na URL registrada no Efí (register_efi_webhook já anexa ?hmac=...&ignorar=).
    secret = getattr(settings, "EFI_WEBHOOK_SECRET", "")
    if not secret:
        if not settings.DEBUG:
            logger.error("EFI_WEBHOOK_SECRET ausente — webhook Pix recusado (fail-closed).")
            return Response({"detail": "Webhook não configurado."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    elif not _hmac.compare_digest(request.query_params.get("hmac", ""), secret):
        logger.warning("Webhook Pix com hmac inválido (ip=%s).", request.META.get("REMOTE_ADDR"))
        return Response({"detail": "Não autorizado."}, status=status.HTTP_401_UNAUTHORIZED)

    data = request.data if isinstance(request.data, dict) else {}
    for pix in data.get("pix", []) or []:
        txid = pix.get("txid")
        if not txid:
            continue
        payment = Payment.objects.filter(efi_txid=txid, method=PaymentMethod.PIX).first()
        if payment and payment.status not in (PaymentStatus.APPROVED, PaymentStatus.REFUNDED):
            try:
                paid = Decimal(str(pix.get("valor", "0")))
            except InvalidOperation:
                paid = Decimal("0")
            if paid < payment.amount:
                logger.error("Pix %s pago a menor (%s < %s) — não confirmado.", txid, paid, payment.amount)
                continue
            processed = process_successful_payment(
                payment.order, raw_response={"provider": "efi", "txid": txid, "metadata": {"type": "pix"}}
            )
            if processed:
                dispatch_post_payment_tasks(payment.order)
    return Response({"status": "ok"}, status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def cancel_payment_view(request, pk):
    """
    POST /api/v1/payments/{id}/cancel/
    """
    try:
        payment = Payment.objects.get(id=pk, order__user=request.user)
    except Payment.DoesNotExist:
        return Response({"detail": "Pagamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)

    order = payment.order
    if order.status not in (OrderStatus.PENDING,):
        return Response(
            {"detail": f"Não é possível cancelar um pedido '{order.get_status_display()}'. Use estorno."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Cartão em análise: primeiro desiste da cobrança. Cancelar só aqui deixaria o
    # cliente sem o pedido e com a compra na fatura.
    state = sync_card_payment(payment)
    if state == PaymentStatus.APPROVED:
        return Response({"detail": _CARD_STATE[state]}, status=status.HTTP_409_CONFLICT)
    if state == PaymentStatus.IN_PROCESS and payment.updated_at > timezone.now() - timedelta(minutes=3):
        return Response({"detail": "Seu pagamento está sendo processado. Aguarde um instante."},
                        status=status.HTTP_409_CONFLICT)
    if (payment.efi_charge_id and payment.method != PaymentMethod.PIX and state != PaymentStatus.REJECTED
            and not EfiCardService.cancel_charge(payment.efi_charge_id)):
        return Response({"detail": "O cartão está em análise e a cobrança ainda não pode ser cancelada. "
                                   "Tente de novo em alguns minutos."}, status=status.HTTP_409_CONFLICT)

    if not cancel_unpaid_order(order):
        return Response({"detail": "Este pedido acabou de mudar de status. Atualize a página."},
                        status=status.HTTP_409_CONFLICT)
    order.refresh_from_db()
    return Response({"detail": "Pedido cancelado e estoque restaurado.",
                     "order_status": order.status})


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def refund_payment_view(request, pk):
    """
    POST /api/v1/payments/{id}/refund/
    """
    try:
        payment = Payment.objects.get(id=pk)
    except Payment.DoesNotExist:
        return Response({"detail": "Pagamento não encontrado."}, status=status.HTTP_404_NOT_FOUND)

    from .refunds import RefundError, refund_payment

    order = payment.order
    # Estorno é decisão de quem vende (ou do admin). O cliente pede pela devolução;
    # antes ele mesmo podia se estornar sem devolver a peça.
    from core.permissions import is_platform_admin
    is_admin = request.user.is_staff or is_platform_admin(request.user)
    from core.store_access import MANAGE_ROLES, get_store_access
    store, store_role = get_store_access(request.user)
    is_seller = bool(store and store_role in MANAGE_ROLES and order.sub_orders.filter(seller=store).exists())
    if is_seller and not is_admin and order.sub_orders.exclude(seller=store).exists():
        # O pagamento é um só: estornar tudo mexeria na venda das outras lojas.
        return Response(
            {"detail": "Este pedido tem itens de outras lojas. Estorne pela devolução do item ou fale com a plataforma."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if not (is_admin or is_seller):
        return Response({"detail": "Sem permissão para estornar este pedido."},
                        status=status.HTTP_403_FORBIDDEN)

    ser = RefundSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    try:
        payment, refunded_value, full_refund = refund_payment(payment.pk, ser.validated_data.get("amount"))
    except RefundError as exc:
        return Response({"detail": exc.message}, status=exc.status_code)

    if full_refund:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=order.pk)
            # Pedido já cancelado devolveu o estoque no cancelamento.
            if order.status != OrderStatus.CANCELLED:
                restore_stock(order)
            order.status = OrderStatus.REFUNDED
            order.save(update_fields=["status", "updated_at"])
            for sub in order.sub_orders.all():
                sub.status = OrderStatus.REFUNDED
                sub.save(update_fields=["status", "updated_at"])
    refunded_total = payment.refunded_amount

    return Response({
        "detail": "Estorno processado." if full_refund else "Estorno parcial processado.",
        "refunded_amount": str(refunded_total),
        "order_status": order.status,
    })
