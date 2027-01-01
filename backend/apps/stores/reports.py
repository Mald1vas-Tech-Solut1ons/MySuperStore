"""Números do painel da loja: dinheiro e movimento da vitrine."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.orders.models import OrderItem, OrderStatus, ReturnStatus, SubOrder
from apps.payments.models import Payout, PayoutStatus

from .models import StoreEvent

ZERO = Decimal("0.00")
# Um item devolvido sai da venda; o resto do pedido continua contando.
PRODUCTS = F("subtotal") - F("refunded_amount")
COMMISSION = F("commission") - F("refunded_commission")
NET = F("seller_amount") - F("refunded_amount") + F("refunded_commission")
PAID = [OrderStatus.CONFIRMED, OrderStatus.PROCESSING, OrderStatus.SHIPPED, OrderStatus.DELIVERED]


def _since(days):
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return today - timedelta(days=days - 1)


def _by_day(rows, days, fields):
    start = _since(days).date()
    found = {r["day"]: r for r in rows}
    return [
        {"date": day.isoformat(), **{f: (found.get(day) or {}).get(f) or 0 for f in fields}}
        for day in (start + timedelta(days=n) for n in range(days))
    ]


def finance(seller, days):
    subs = SubOrder.objects.filter(seller=seller, status__in=PAID, created_at__gte=_since(days))
    totals = subs.aggregate(
        orders=Count("id"), products=Sum(PRODUCTS), shipping=Sum("shipping"),
        commission=Sum(COMMISSION), net=Sum(NET),
        returned=Sum("refunded_amount"), with_return=Count("id", filter=Q(refunded_amount__gt=0)),
    )
    items = OrderItem.objects.filter(sub_order__in=subs).exclude(return_request__status=ReturnStatus.REFUNDED)
    line_cost = ExpressionWrapper(F("unit_cost") * F("quantity"), output_field=DecimalField(max_digits=12, decimal_places=2))
    costs = items.aggregate(cost=Sum(line_cost), missing=Count("id", filter=Q(unit_cost__isnull=True)))
    money = {k: totals[k] or ZERO for k in ("products", "shipping", "commission", "net")}
    cost = costs["cost"] or ZERO
    # Só afirma lucro quando todas as peças vendidas têm custo informado.
    complete = totals["orders"] > 0 and costs["missing"] == 0
    refunded = SubOrder.objects.filter(
        seller=seller, status=OrderStatus.REFUNDED, created_at__gte=_since(days)
    ).aggregate(v=Sum("subtotal"), n=Count("id"))
    payouts = {
        r["status"]: r["v"]
        for r in Payout.objects.filter(seller=seller, sub_order__in=subs).values("status").annotate(v=Sum("amount"))
    }
    return {
        "days": days,
        "orders": totals["orders"],
        "products": money["products"],
        "shipping": money["shipping"],
        "commission": money["commission"],
        "net": money["net"],
        "average_ticket": (money["products"] / totals["orders"]).quantize(ZERO) if totals["orders"] else ZERO,
        "cost": cost,
        "items_without_cost": costs["missing"],
        "profit": money["products"] - money["commission"] - cost if complete else None,
        "refunded": {
            "value": (refunded["v"] or ZERO) + (totals["returned"] or ZERO),
            "orders": refunded["n"] + totals["with_return"],
        },
        "received": payouts.get(PayoutStatus.COMPLETED, ZERO),
        "to_receive": money["net"] - (payouts.get(PayoutStatus.COMPLETED) or ZERO),
        "by_day": _by_day(
            subs.annotate(day=TruncDate("created_at")).values("day").annotate(products=Sum(PRODUCTS), orders=Count("id")),
            days, ("products", "orders"),
        ),
        "by_product": list(
            items.values("product_name").annotate(
                cost=Sum(line_cost), quantity=Sum("quantity"), revenue=Sum("total"),
                without_cost=Count("id", filter=Q(unit_cost__isnull=True)),
            ).order_by("-revenue")[:20]
        ),
        "by_channel": list(subs.values(channel=F("order__channel")).annotate(orders=Count("id"), products=Sum(PRODUCTS))),
    }


def traffic(seller, days):
    events = StoreEvent.objects.filter(seller=seller, created_at__gte=_since(days))
    steps = {
        r["kind"]: r["v"] for r in events.values("kind").annotate(v=Count("visit", distinct=True)).order_by()
    }
    visits = events.values("visit").distinct().count()
    visitors = Count("visit", distinct=True)
    first = events.filter(kind=StoreEvent.VISIT)
    orders = SubOrder.objects.filter(seller=seller, status__in=PAID, created_at__gte=_since(days)).count()
    return {
        "days": days,
        "visits": visits,
        "funnel": [
            {"step": "Visitas", "value": visits},
            {"step": "Viram um produto", "value": steps.get(StoreEvent.PRODUCT, 0)},
            {"step": "Puseram na sacola", "value": steps.get(StoreEvent.CART, 0)},
            {"step": "Foram para o pagamento", "value": steps.get(StoreEvent.CHECKOUT, 0)},
            {"step": "Pedidos pagos", "value": orders},
        ],
        "sources": list(first.values("source").annotate(visits=visitors).order_by("-visits")[:15]),
        "campaigns": list(first.exclude(campaign="").values("campaign").annotate(visits=visitors).order_by("-visits")[:15]),
        "devices": list(first.values("device").annotate(visits=visitors).order_by("-visits")),
        "products": list(
            events.filter(kind=StoreEvent.PRODUCT, product__isnull=False)
            .values(name=F("product__name"), slug=F("product__slug")).annotate(visits=visitors).order_by("-visits")[:10]
        ),
        "by_day": _by_day(
            events.annotate(day=TruncDate("created_at")).values("day").annotate(visits=visitors), days, ("visits",)
        ),
    }
