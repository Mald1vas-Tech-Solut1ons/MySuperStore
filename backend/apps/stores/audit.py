"""Trilha de auditoria: registra o que uma pessoa logada mudou pelos painéis.

Só entram os campos listados aqui. Dado sensível aparece como "alterado", nunca o valor.
Mudanças automáticas (baixa de estoque numa venda, webhook de pagamento) não têm autor
e ficam de fora: já estão no pedido e no pagamento.
"""
from decimal import Decimal

from django.db.models.signals import post_delete, post_save, pre_save

from .models import AuditLog
from .tenancy import client_ip, current_request

HIDDEN = "alterado"

# "app.Modelo": (campos acompanhados, campos sensíveis)
WATCHED = {
    "sellers.Seller": (
        ["store_name", "slug", "status", "commission_rate", "receives_in_master", "featured_rank",
         "max_installments", "origin_cep", "description"],
        ["pix_key", "efi_payee_code", "cpf_cnpj"],
    ),
    "sellers.SellerMember": (["role", "user_id"], []),
    "stores.StoreDomain": (["host", "is_primary"], []),
    "stores.StoreSettings": (
        ["exclusive", "catalog_only", "brand", "palette", "shipping_mode", "flat_shipping_price", "free_shipping_min"],
        ["melhor_envio_token_encrypted"],
    ),
    "catalog.Product": (
        ["name", "base_price", "promotional_price", "is_available", "approval_status", "category_id"], [],
    ),
    "catalog.ProductVariant": (["sku", "price", "cost", "stock", "is_active"], []),
    "catalog.Category": (["name", "is_active", "category_commission_rate"], []),
    "catalog.Banner": (["title", "active", "order", "link_url"], []),
    "orders.Coupon": (
        ["code", "discount_percentage", "discount_amount", "valid_from", "valid_to", "active", "max_uses",
         "min_cart_value", "is_first_purchase_only"], [],
    ),
    "orders.SubOrder": (["status", "tracking_code", "carrier_name", "invoice_link"], []),
    "orders.ReturnRequest": (["status", "seller_notes"], []),
    "payments.Payment": (["status", "refunded_amount"], []),
    "users.User": (["role", "is_staff", "is_active", "is_superuser"], ["password", "totp_secret_encrypted"]),
}


def _plain(value):
    if isinstance(value, Decimal):
        return str(value.normalize()) if value else "0"
    if value is None or isinstance(value, (bool, int, float, str, dict, list)):
        return value[:300] if isinstance(value, str) else value
    return str(value)


def _snapshot(instance, fields):
    return {f: _plain(getattr(instance, f, None)) for f in fields}


def _actor():
    user = getattr(current_request(), "user", None)
    return user if user is not None and getattr(user, "is_authenticated", False) else None


def _seller_id(instance):
    label = instance._meta.label
    if label == "sellers.Seller":
        return instance.pk
    if label == "catalog.ProductVariant":
        return instance.product.seller_id
    if label == "orders.ReturnRequest":
        return instance.order_item.sub_order.seller_id
    return getattr(instance, "seller_id", None)


def _write(instance, action, changes):
    actor = _actor()
    seller_id = None if action == "delete" and instance._meta.label == "sellers.Seller" else _seller_id(instance)
    AuditLog.objects.create(
        actor=actor, actor_email=actor.email, seller_id=seller_id, action=action,
        target_type=instance._meta.label, target_id=str(instance.pk), target_label=str(instance)[:255],
        changes=changes, ip=client_ip(),
    )


def _before(sender, instance, raw=False, **kwargs):
    instance._audit_old = None
    if raw or _actor() is None or instance._state.adding:
        return
    fields, secret = WATCHED[sender._meta.label]
    old = sender._default_manager.filter(pk=instance.pk).first()
    instance._audit_old = _snapshot(old, fields + secret) if old else None


def _after(sender, instance, created, raw=False, update_fields=None, **kwargs):
    if raw or _actor() is None:
        return
    fields, secret = WATCHED[sender._meta.label]
    if created:
        if sender._meta.label in ("users.User", "payments.Payment", "orders.SubOrder"):
            return  # cadastro e compra do próprio cliente não são ação de painel
        values = {k: v for k, v in _snapshot(instance, fields).items() if v not in (None, "", {}, [])}
        _write(instance, "create", {k: [None, v] for k, v in values.items()})
        return
    old = getattr(instance, "_audit_old", None)
    if old is None:
        return
    new = _snapshot(instance, fields + secret)
    changes = {
        k: ([HIDDEN, HIDDEN] if k in secret else [old[k], new[k]])
        for k in new
        if old[k] != new[k] and (update_fields is None or k in update_fields or k.removesuffix("_id") in update_fields)
    }
    if changes:
        _write(instance, "update", changes)


def _deleted(sender, instance, **kwargs):
    if _actor() is None:
        return
    fields, _ = WATCHED[sender._meta.label]
    _write(instance, "delete", {k: [v, None] for k, v in _snapshot(instance, fields).items() if v not in (None, "")})


def _connect():
    from django.apps import apps
    for label in WATCHED:
        model = apps.get_model(label)
        pre_save.connect(_before, sender=model, dispatch_uid=f"audit-before-{label}")
        post_save.connect(_after, sender=model, dispatch_uid=f"audit-after-{label}")
        post_delete.connect(_deleted, sender=model, dispatch_uid=f"audit-deleted-{label}")


_connect()
