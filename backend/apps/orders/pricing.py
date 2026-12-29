"""Regras de cupom usadas pela sacola e pelo fechamento do pedido.

Um lugar só: o total que o cliente vê na sacola é o total que ele paga.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

ZERO = Decimal("0.00")


def find_coupon(code, sellers=()):
    """Cupom com este código para as lojas da sacola, sem diferenciar maiúsculas.

    Códigos se repetem entre lojas: vale primeiro o da loja da sacola, depois o da plataforma.
    Fora disso devolve o de outra loja, para o motivo da recusa ficar claro.
    """
    from .models import Coupon

    code = (code or "").strip()
    if not code:
        return None
    ids = {s.pk for s in sellers}
    found = list(Coupon.objects.filter(code__iexact=code))
    found.sort(key=lambda c: (c.seller_id not in ids, c.seller_id is not None, not c.active))
    return found[0] if found else None


def coupon_problem(coupon, user, items):
    """Motivo pelo qual o cupom não vale para esta sacola, ou None se vale."""
    from .models import Order, OrderStatus

    now = timezone.now()
    if not coupon or not coupon.active:
        return "Cupom inválido ou expirado."
    if not (coupon.valid_from <= now <= coupon.valid_to):
        return "Este cupom não está vigente."
    if coupon.max_uses is not None and coupon.current_uses >= coupon.max_uses:
        return "Este cupom esgotou o limite de usos."
    if coupon.min_cart_value and sum((i.subtotal for i in items), ZERO) < coupon.min_cart_value:
        return f"Este cupom exige um valor mínimo de R$ {coupon.min_cart_value}."
    if coupon.is_first_purchase_only:
        past = Order.objects.filter(user=user).exclude(status=OrderStatus.CANCELLED)
        if coupon.seller_id:
            past = past.filter(sub_orders__seller=coupon.seller_id)  # primeira compra NESTA loja
        if past.exists():
            return "Este cupom é válido apenas para a primeira compra."
    if coupon.seller_id and not any(i.variant.product.seller_id == coupon.seller_id for i in items):
        return "Este cupom não vale para os produtos do carrinho."
    return None


def coupon_discount(coupon, items):
    """Desconto em reais. Nunca passa do valor dos itens a que o cupom se aplica."""
    if not coupon or not coupon.active:
        return ZERO
    base = sum(
        (i.subtotal for i in items if not coupon.seller_id or i.variant.product.seller_id == coupon.seller_id),
        ZERO,
    )
    if coupon.discount_percentage:
        value = base * coupon.discount_percentage / 100
    else:
        value = coupon.discount_amount or ZERO
    return min(max(value, ZERO), base).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
