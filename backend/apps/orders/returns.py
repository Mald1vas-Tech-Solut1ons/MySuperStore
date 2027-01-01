"""Estorno de um item devolvido: só a parte dele sai da venda, o resto continua valendo."""
from decimal import Decimal

from django.db.models import F, Sum

from apps.catalog.models import ProductVariant
from apps.payments.models import CommissionEntry, Payment, Payout, PayoutStatus
from apps.payments.refunds import RefundError, refund_payment

from .models import Order, OrderItem, OrderStatus, ReturnStatus, SubOrder

CENT = Decimal("0.01")


class ReturnError(RefundError):
    pass


def _still_sold(sub_order):
    return sub_order.items.exclude(return_request__status=ReturnStatus.REFUNDED)


def item_refund(item: OrderItem, sub_order: SubOrder) -> tuple[Decimal, Decimal]:
    """(valor, comissão) que voltam com o item: o que o cliente pagou por ele, já com o cupom."""
    left = sub_order.subtotal - sub_order.refunded_amount
    left_commission = sub_order.commission - sub_order.refunded_commission
    if not _still_sold(sub_order).exclude(pk=item.pk).exists():
        return left, left_commission  # último item leva a sobra dos centavos
    gross = sub_order.items.aggregate(v=Sum("total"))["v"]
    part = item.total / gross if gross else Decimal("0")
    return (
        min(left, (sub_order.subtotal * part).quantize(CENT)),
        min(left_commission, (sub_order.commission * part).quantize(CENT)),
    )


def refund_item(return_request) -> None:
    """
    Estorna o item da devolução, que já deve estar gravada como estornada. Chamar dentro de
    uma transação: o Efí é o último passo, então se ele recusar tudo volta atrás.
    """
    item = return_request.order_item
    sub_order = SubOrder.objects.select_for_update().get(pk=item.sub_order_id)
    if sub_order.status in (OrderStatus.PENDING, OrderStatus.CANCELLED, OrderStatus.REFUNDED):
        raise ReturnError(f"Esta venda está como '{sub_order.get_status_display()}' e não pode ser estornada.")

    value, commission = item_refund(item, sub_order)
    sub_order.refunded_amount += value
    sub_order.refunded_commission += commission
    if not _still_sold(sub_order).exists():
        sub_order.status = OrderStatus.REFUNDED
    sub_order.save(update_fields=["refunded_amount", "refunded_commission", "status", "updated_at"])
    if not sub_order.order.sub_orders.exclude(status=OrderStatus.REFUNDED).exists():
        order = Order.objects.select_for_update().get(pk=sub_order.order_id)
        order.status = OrderStatus.REFUNDED
        order.save(update_fields=["status", "updated_at"])

    CommissionEntry.objects.filter(sub_order=sub_order).update(amount=F("amount") - commission)
    # Repasse já enviado não muda: a diferença aparece no financeiro da loja. Na loja da
    # casa o dinheiro está na conta da plataforma, de onde sai o estorno.
    payouts = Payout.objects.filter(sub_order=sub_order)
    if not (sub_order.seller and sub_order.seller.receives_in_master):
        payouts = payouts.filter(status=PayoutStatus.PENDING)
    payouts.update(amount=F("amount") - (value - commission))

    if item.variant_id:
        ProductVariant.objects.filter(pk=item.variant_id).update(stock=F("stock") + item.quantity)

    payment = Payment.objects.filter(order=sub_order.order_id).first()
    if payment and value > 0:
        try:
            refund_payment(payment.pk, value)
        except RefundError as exc:
            raise ReturnError(exc.message, exc.status_code)
