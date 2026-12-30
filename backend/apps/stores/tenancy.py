"""Qual loja atende esta requisição.

A vitrine diz de que domínio veio: o servidor do Next.js pelo cabeçalho X-Store-Host, o
navegador pelo Origin. Isso só escolhe QUAL loja pública mostrar. Permissão de painel
continua vindo da conta logada (core.store_access), nunca do domínio.

Sem domínio cadastrado, `current_store()` é None e vale o comportamento da plataforma.
"""
from contextlib import contextmanager

from asgiref.local import Local
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q

from .models import StoreDomain, normalize_host

_state = Local()
_MISS = 0
CACHE_SECONDS = 60


def _cache_key(host):
    return f"store-host:{host}"


def store_id_for_host(host):
    host = normalize_host(host)
    if not host or len(host) > 253:
        return None
    found = cache.get(_cache_key(host))
    if found is None:
        found = (
            StoreDomain.objects.filter(host=host, seller__status="approved").values_list("seller_id", flat=True).first()
            or _MISS
        )
        cache.set(_cache_key(host), found, CACHE_SECONDS)
    return found or None


def forget_host(host):
    cache.delete(_cache_key(normalize_host(host)))


def store_from_request(request):
    from apps.sellers.models import Seller

    for host in (request.headers.get("X-Store-Host"), request.headers.get("Origin")):
        store_id = store_id_for_host(host) if host else None
        if store_id:
            return Seller.objects.select_related("settings").filter(pk=store_id, status="approved").first()
    return None


class StoreMiddleware:
    """Guarda a requisição atual e resolve a loja só quando alguém pergunta."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        previous = getattr(_state, "request", None)
        _state.request = request
        try:
            return self.get_response(request)
        finally:
            _state.request = previous


def current_request():
    return getattr(_state, "request", None)


def current_store():
    forced = getattr(_state, "store", None)
    if forced is not None:
        return forced[0]
    request = current_request()
    if request is None:
        return None
    if not hasattr(request, "_store"):
        request._store = store_from_request(request)
    return request._store


@contextmanager
def use_store(store):
    """Fora de uma requisição da vitrine (webhook, Celery): age em nome desta loja."""
    previous = getattr(_state, "store", None)
    _state.store = (store,)
    try:
        yield
    finally:
        _state.store = previous


def client_ip(request=None):
    """IP do visitante. O Caddy descarta o X-Forwarded-For que o cliente inventar."""
    request = request or current_request()
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "")
    try:
        import ipaddress
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def visible_stores(prefix=""):
    """Filtro das lojas que aparecem nesta vitrine: a do domínio, ou as não exclusivas."""
    store = current_store()
    if store is not None:
        return Q(**{f"{prefix}pk": store.pk})
    # NULL = loja sem configuração própria, que não é exclusiva.
    return Q(**{f"{prefix}settings__isnull": True}) | Q(**{f"{prefix}settings__exclusive": False})


def store_settings(seller):
    return getattr(seller, "settings", None) if seller is not None else None


# -- Identidade usada em e-mails, chat e Pix -----------------------------------

class Identity:
    def __init__(self, store=None):
        conf = store_settings(store)
        brand = conf.brand if conf else {}
        self.custom = conf is not None and conf.exclusive
        if self.custom:
            self.name = brand.get("name") or store.store_name
            self.full_name = brand.get("fullName") or self.name
            self.segment = brand.get("segment") or ""
            self.about = store.description or self.full_name
        else:
            self.name = settings.STORE_NAME
            self.full_name = settings.STORE_FULL_NAME
            self.segment = settings.STORE_SEGMENT
            self.about = settings.STORE_ABOUT
        domain = store.domains.order_by("-is_primary", "id").first() if store is not None else None
        self.url = f"https://{domain.host}" if domain else settings.FRONTEND_URL.rstrip("/")


def identity(store=None):
    return Identity(store if store is not None else current_store())


def order_store(order):
    """Loja em nome da qual falar com o cliente deste pedido."""
    if order.store_id:
        return order.store
    sellers = {s.seller_id: s.seller for s in order.sub_orders.select_related("seller") if s.seller_id}
    return next(iter(sellers.values())) if len(sellers) == 1 else None
