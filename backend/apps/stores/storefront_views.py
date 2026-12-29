"""O que a vitrine pergunta sobre a loja do domínio. Tudo aqui é público."""
import re
from urllib.parse import urlsplit

from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.catalog.models import Category, Product, ProductImage
from apps.catalog.serializers import get_clean_image_url
from apps.sellers.models import Seller
from django.db.models import Prefetch

from .models import StoreEvent, normalize_host
from .tenancy import current_store, store_settings, visible_stores


def _public(view):
    view.permission_classes = [permissions.AllowAny]
    view.authentication_classes = []
    return view


@_public
class StorefrontConfigView(APIView):
    """GET /api/v1/storefront/config/ — marca, cores e regras da loja do domínio.

    {"store": null} = domínio sem loja: a vitrine usa a marca do próprio site.
    """

    def get(self, request):
        store = current_store()
        if store is None:
            return Response({"store": None})
        conf = store_settings(store)
        primary = store.domains.order_by("-is_primary", "id").first()
        brand = conf.brand if conf else {}
        if isinstance(brand.get("chat"), dict):
            # "knowledge" é instrução do assistente, não texto da página.
            brand = {**brand, "chat": {k: v for k, v in brand["chat"].items() if k != "knowledge"}}
        return Response({"store": {
            "slug": store.slug,
            "name": store.store_name,
            "exclusive": bool(conf and conf.exclusive),
            "catalog_only": bool(conf and conf.catalog_only),
            "brand": brand,
            "palette": conf.palette if conf else {},
            "logo": get_clean_image_url(store.logo, request, store.logo_external),
            "description": store.description,
            "url": f"https://{primary.host}" if primary else None,
            "categories": self._categories(store),
            "free_shipping_min": str(conf.free_shipping_min) if conf and conf.free_shipping_min is not None else None,
        }})


    @staticmethod
    def _categories(store):
        """Menu da loja: só categorias com produto à venda."""
        return list(
            Category.objects.filter(is_active=True, products__seller=store, products__is_available=True)
            .distinct().order_by("order", "name").values("name", "slug")[:12]
        )


@_public
class StorefrontSitemapView(APIView):
    """GET /api/v1/storefront/sitemap/ — produtos publicados, para o mapa do site no Google."""

    def get(self, request):
        products = (
            Product.objects.filter(visible_stores("seller__"), is_available=True, seller__status="approved")
            .prefetch_related(Prefetch("images", queryset=ProductImage.objects.order_by("-is_primary", "order")))
            .order_by("-updated_at")[:5000]
        )
        store = current_store()
        return Response({"categories": StorefrontConfigView._categories(store) if store else [], "products": [
            {
                "slug": p.slug,
                "updated_at": p.updated_at,
                "image": next(
                    (get_clean_image_url(i.image, request, i.external_url) for i in p.images.all()), None
                ),
            }
            for p in products
        ]})


class EventThrottle(AnonRateThrottle):
    scope = "store_event"
    rate = "120/min"


class EventSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=[k for k, _ in StoreEvent.KINDS])
    visit = serializers.RegexField(r"^[A-Za-z0-9-]{8,36}$")
    product = serializers.SlugField(required=False, allow_blank=True, max_length=260)
    referrer = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    utm_source = serializers.CharField(required=False, allow_blank=True, max_length=200)
    utm_campaign = serializers.CharField(required=False, allow_blank=True, max_length=200)


KNOWN_SOURCES = [
    ("instagram", "Instagram"), ("facebook", "Facebook"), ("fb.", "Facebook"), ("google", "Google"),
    ("whatsapp", "WhatsApp"), ("wa.me", "WhatsApp"), ("tiktok", "TikTok"), ("youtube", "YouTube"),
    ("pinterest", "Pinterest"), ("bing", "Bing"), ("t.co", "X"), ("twitter", "X"),
]
SHORT_SOURCES = {"ig": "Instagram", "fb": "Facebook", "wpp": "WhatsApp", "zap": "WhatsApp"}
BOTS = re.compile(r"bot|crawl|spider|preview|lighthouse|headless|facebookexternalhit|curl|python", re.I)


def source_of(utm_source, referrer, own_host):
    """Nome da origem para o painel: "Instagram", "Google", "Direto"... Guarda só o site, nunca o endereço."""
    tag = (utm_source or "").strip().lower()
    if not tag:
        try:
            host = normalize_host(urlsplit(referrer or "").hostname or "")
        except ValueError:  # endereço malformado
            host = ""
        if not host or host == own_host:
            return "Direto"
        tag = host
    if tag in SHORT_SOURCES:
        return SHORT_SOURCES[tag]
    return next((label for key, label in KNOWN_SOURCES if key in tag), tag[:60])


def store_being_visited(product):
    """Loja do domínio; sem domínio, a do produto ou a única loja da vitrine."""
    store = current_store()
    if store is not None:
        return store
    if product is not None:
        return product.seller
    stores = list(Seller.objects.filter(visible_stores(), status="approved")[:2])
    return stores[0] if len(stores) == 1 else None


@_public
class StorefrontEventView(APIView):
    """POST /api/v1/storefront/event/ — passo de uma visita. Responde 204 mesmo quando ignora."""
    throttle_classes = [EventThrottle]

    def post(self, request):
        agent = request.META.get("HTTP_USER_AGENT", "")
        serializer = EventSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        nothing = Response(status=status.HTTP_204_NO_CONTENT)
        if not agent or BOTS.search(agent):
            return nothing

        product = None
        if data.get("product"):
            product = Product.objects.select_related("seller").filter(
                visible_stores("seller__"), slug=data["product"], is_available=True
            ).first()
            if product is None:
                return nothing
        store = store_being_visited(product)
        if store is None or (product is not None and product.seller_id != store.pk):
            return nothing

        key = {"seller": store, "visit": data["visit"], "kind": data["kind"], "product": product}
        if StoreEvent.objects.filter(**key).exists():
            return nothing  # recarregar a página não conta outra visita
        StoreEvent.objects.create(
            **key,
            source=source_of(data.get("utm_source"), data.get("referrer"), normalize_host(request.headers.get("Origin", ""))),
            campaign=(data.get("utm_campaign") or "").strip()[:80],
            device="celular" if re.search(r"Mobi|Android|iPhone", agent) else "computador",
        )
        return nothing
