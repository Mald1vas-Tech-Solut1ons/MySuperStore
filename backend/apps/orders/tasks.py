from celery import shared_task
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from .models import Order


@shared_task
def send_order_confirmation_email_task(order_id):
    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        return f"Pedido {order_id} não encontrado."

    from apps.users.notifications import notify_order_confirmed_customer
    notify_order_confirmed_customer(order)
    return f"Notificações de confirmação enviadas para o pedido #{order.order_number}"


@shared_task
def send_seller_sale_notification_email_task(order_id):
    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        return f"Pedido {order_id} não encontrado."

    from apps.users.notifications import notify_new_sale_seller
    for sub_order in order.sub_orders.select_related("seller__user"):
        if sub_order.seller and sub_order.seller.user.email:
            notify_new_sale_seller(sub_order)

    return f"Notificações de nova venda enviadas para os vendedores do pedido #{order.order_number}"


def expire_pending_pix_orders():
    """
    Monitora pedidos PIX pendentes.
    - Se > 10 min: envia lembrete de carrinho/PIX abandonado.
    - Se > 60 min: cancela pedido, expira PIX e devolve o estoque.
    """
    from django.utils import timezone
    from datetime import timedelta
    from apps.orders.models import OrderStatus
    from apps.payments.models import PaymentStatus, Payment

    now = timezone.now()
    ten_mins_ago = now - timedelta(minutes=10)
    sixty_mins_ago = now - timedelta(minutes=60)

    # 1. Enviar Lembrete (pedidos pendentes criados entre 10 e 15 minutos atrás, para enviar só uma vez)
    fifteen_mins_ago = now - timedelta(minutes=15)
    orders_to_remind = Order.objects.filter(
        status=OrderStatus.PENDING,
        created_at__lte=ten_mins_ago,
        created_at__gt=fifteen_mins_ago
    )
    for order in orders_to_remind:
        # Apenas para pagamentos PIX
        payment = Payment.objects.filter(order=order).first()
        if payment and payment.method == "pix" and payment.status == PaymentStatus.PENDING:
            # Enviar e-mail/notificação
            from apps.users.notifications import notify_order_pending_customer
            # Evita envio duplicado verificando log ou flag, mas pelo filtro de tempo já limita.
            try:
                notify_order_pending_customer(order)
            except Exception as e:
                pass

    # 2. Cancelar pedidos que passaram do prazo sem pagamento. Vale também para quem
    # abandonou antes de escolher como pagar ou teve o cartão recusado: sem isto o
    # estoque ficava preso para sempre.
    from apps.payments.processing import (
        cancel_unpaid_order, dispatch_post_payment_tasks, process_successful_payment, sync_card_payments,
    )
    from apps.payments.services import EfiPixService

    # Cartão em análise: o Efí não avisa, então a resposta é buscada a cada rodada.
    sync_card_payments()

    for order in Order.objects.filter(status=OrderStatus.PENDING, created_at__lte=sixty_mins_ago):
        payment = Payment.objects.filter(order=order).first()
        if payment and payment.method != "pix" and payment.status in (PaymentStatus.PENDING, PaymentStatus.IN_PROCESS):
            continue  # cartão ainda em análise no Efí: pode ser aprovado
        if payment and payment.efi_txid and EfiPixService.is_configured() and EfiPixService.is_paid(payment.efi_txid):
            # O aviso do Efí não chegou, mas o cliente pagou: confirma em vez de cancelar.
            if process_successful_payment(order, raw_response={"provider": "efi", "txid": payment.efi_txid}):
                dispatch_post_payment_tasks(order)
            continue
        cancel_unpaid_order(order)

    return f"Checagem concluída. Avisos enviados e expirados."

@shared_task
def check_pending_pix_orders_task():
    return expire_pending_pix_orders()
