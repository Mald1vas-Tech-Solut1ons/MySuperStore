"""Regra de frete de cada loja, com a da plataforma como padrão."""
from django.conf import settings

from apps.stores.crypto import decrypt
from apps.stores.models import ShippingMode
from apps.stores.tenancy import store_settings


def flat_price(seller):
    """Preço fixo de envio desta loja, ou None quando o frete é cotado."""
    conf = store_settings(seller)
    mode = conf.shipping_mode if conf else ShippingMode.PLATFORM
    if mode == ShippingMode.FLAT:
        return conf.flat_shipping_price if conf.flat_shipping_price is not None else settings.FLAT_SHIPPING_PRICE
    if mode == ShippingMode.PLATFORM and settings.SHIPPING_MODE == "flat":
        return settings.FLAT_SHIPPING_PRICE
    return None


def melhor_envio_token(seller):
    conf = store_settings(seller)
    if conf and conf.shipping_mode == ShippingMode.MELHOR_ENVIO:
        return decrypt(conf.melhor_envio_token_encrypted) or None
    return None


def free_shipping_min(sellers):
    """Mínimo para frete grátis. A regra da loja só vale quando a sacola é toda dela."""
    if len(sellers) == 1:
        conf = store_settings(sellers[0])
        if conf and conf.free_shipping_min is not None:
            return conf.free_shipping_min
    return settings.FREE_SHIPPING_MIN
