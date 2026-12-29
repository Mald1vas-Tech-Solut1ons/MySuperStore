"""Painel da própria loja: marca, frete, categorias, tamanhos e cores, dinheiro e movimento.

A loja é sempre a da conta logada (core.store_access), nunca um id vindo do cliente.
"""
import uuid

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count, Q
from django.utils.text import slugify
from rest_framework import permissions, serializers, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Attribute, AttributeValue, Category, Product, ProductVariant
from apps.orders.models import OrderItem
from apps.sellers.models import SellerMember
from core.permissions import StoreRole
from core.store_access import ALL_ROLES, MANAGE_ROLES, OWNER, get_store

from . import reports
from .branding import clean_brand, clean_palette, merge
from .crypto import encrypt
from .models import ShippingMode, StoreSettings


class MyStoresView(APIView):
    """GET /sellers/me/stores/ — lojas de que a pessoa é membro, para o seletor do painel."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        current = get_store(request.user)
        rows = SellerMember.objects.filter(user=request.user).select_related("seller").order_by("seller__store_name")
        return Response([
            {
                "id": str(m.seller_id), "name": m.seller.store_name, "slug": m.seller.slug, "role": m.role,
                "status": m.seller.status, "current": current is not None and m.seller_id == current.pk,
            }
            for m in rows
        ])


# -- Marca, cores e frete ------------------------------------------------------

class StoreSettingsSerializer(serializers.ModelSerializer):
    melhor_envio_token = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=4000)
    has_melhor_envio_token = serializers.SerializerMethodField()
    domains = serializers.SerializerMethodField()
    store_name = serializers.CharField(source="seller.store_name", read_only=True)

    class Meta:
        model = StoreSettings
        fields = [
            "store_name", "exclusive", "domains", "catalog_only", "brand", "palette", "shipping_mode",
            "flat_shipping_price", "free_shipping_min", "melhor_envio_token", "has_melhor_envio_token",
        ]
        read_only_fields = ["exclusive"]  # quem decide é a plataforma
        extra_kwargs = {
            "flat_shipping_price": {"min_value": 0},
            "free_shipping_min": {"min_value": 0},
        }

    def get_has_melhor_envio_token(self, obj):
        return bool(obj.melhor_envio_token_encrypted)

    def get_domains(self, obj):
        return [{"host": d.host, "is_primary": d.is_primary} for d in obj.seller.domains.all()]

    def validate_brand(self, value):
        return merge(getattr(self.instance, "brand", None), clean_brand(value))

    def validate_palette(self, value):
        return clean_palette(value)

    def validate(self, data):
        def final(name):
            return data.get(name, getattr(self.instance, name, None))

        mode = final("shipping_mode")
        if mode == ShippingMode.FLAT and final("flat_shipping_price") is None:
            raise serializers.ValidationError({"flat_shipping_price": "Informe o preço do envio."})
        if "melhor_envio_token" in data:
            data["melhor_envio_token_encrypted"] = encrypt(data.pop("melhor_envio_token").strip())
        if mode == ShippingMode.MELHOR_ENVIO and not final("melhor_envio_token_encrypted"):
            raise serializers.ValidationError({"melhor_envio_token": "Cole o token da conta da loja no Melhor Envio."})
        return data


class StoreStorefrontView(APIView):
    """/sellers/me/storefront/ — todos da equipe leem; só a dona/dono altera."""

    def get_permissions(self):
        roles = ALL_ROLES if self.request.method in permissions.SAFE_METHODS else (OWNER,)
        return [StoreRole(*roles)()]

    def _settings(self, request):
        return StoreSettings.objects.get_or_create(seller=get_store(request.user))[0]

    def get(self, request):
        return Response(StoreSettingsSerializer(self._settings(request)).data)

    def patch(self, request):
        serializer = StoreSettingsSerializer(self._settings(request), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class _ImageUpload(serializers.Serializer):
    image = serializers.ImageField()

    def validate_image(self, value):
        if value.size > settings.PRODUCT_PHOTO_MAX_BYTES:
            raise serializers.ValidationError("Imagem passa de 10 MB. Use uma imagem menor.")
        width, height = value.image.size
        if width * height > settings.PRODUCT_PHOTO_MAX_PIXELS:
            raise serializers.ValidationError("Imagem com resolução alta demais. Use até 40 megapixels.")
        if value.image.format not in ("JPEG", "PNG", "WEBP"):
            raise serializers.ValidationError("Use uma imagem JPG, PNG ou WebP.")
        return value


class StoreImageView(APIView):
    """POST /sellers/me/storefront/image/ — guarda uma imagem da marca e devolve o endereço."""
    permission_classes = [StoreRole(OWNER)]

    def post(self, request):
        serializer = _ImageUpload(data=request.data)
        serializer.is_valid(raise_exception=True)
        image = serializer.validated_data["image"]
        extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[image.image.format]
        # Nome sorteado: o nome original do arquivo nunca vai para o endereço.
        name = default_storage.save(f"stores/{get_store(request.user).pk}/{uuid.uuid4().hex}.{extension}", image)
        return Response({"url": request.build_absolute_uri(default_storage.url(name))}, status=status.HTTP_201_CREATED)


# -- Categorias ----------------------------------------------------------------

class StoreCategorySerializer(serializers.ModelSerializer):
    own = serializers.SerializerMethodField()
    products_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "parent", "order", "is_active", "own", "products_count"]
        read_only_fields = ["id", "slug"]

    def get_own(self, obj):
        return obj.seller_id is not None

    def _store(self):
        return get_store(self.context["request"].user)

    def validate_name(self, value):
        value = value.strip()
        same = Category.objects.filter(seller=self._store(), name__iexact=value)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError("Você já tem uma categoria com este nome.")
        return value

    def validate_parent(self, value):
        if value is None:
            return value
        if value.seller_id != self._store().pk or value.parent_id or (self.instance and value.pk == self.instance.pk):
            raise serializers.ValidationError("Escolha uma categoria principal da sua loja.")
        if self.instance and self.instance.children.exists():
            raise serializers.ValidationError("Esta categoria já tem subcategorias.")
        return value

    def create(self, data):
        store = self._store()
        base = slugify(data["name"])[:80] or "categoria"
        # O endereço é único na plataforma toda: se outra loja já usa, entra o nome desta.
        options = [base, f"{base}-{store.slug[:25]}"]
        slug = next((s for s in options if not Category.objects.filter(slug=s).exists()), None)
        return Category.objects.create(seller=store, slug=slug or f"{base}-{uuid.uuid4().hex[:8]}", **data)


class StoreCategoryViewSet(viewsets.ModelViewSet):
    """/sellers/me/categories/ — as da loja (que ela edita) e as da plataforma que ela já usa."""
    serializer_class = StoreCategorySerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        roles = ALL_ROLES if self.request.method in permissions.SAFE_METHODS else MANAGE_ROLES
        return [StoreRole(*roles)()]

    def get_queryset(self):
        store = get_store(self.request.user)
        mine = Q(products__seller=store)
        qs = Category.objects.annotate(products_count=Count("products", filter=mine)).order_by("order", "name")
        if self.request.method not in permissions.SAFE_METHODS:
            return qs.filter(seller=store)
        used = Product.objects.filter(seller=store).values("category_id")
        return qs.filter(Q(seller=store) | Q(seller__isnull=True, pk__in=used))


# -- Tamanhos, cores e estoque -------------------------------------------------

class GridRowSerializer(serializers.Serializer):
    id = serializers.UUIDField(required=False)
    attributes = serializers.DictField(child=serializers.CharField(max_length=100), required=False)
    sku = serializers.CharField(max_length=100, required=False, allow_blank=True)
    price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, allow_null=True, required=False)
    cost = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, allow_null=True, required=False)
    stock = serializers.IntegerField(min_value=0, max_value=1_000_000)

    def validate_attributes(self, value):
        clean = {k.strip(): v.strip() for k, v in value.items() if k.strip() and v.strip()}
        if len(clean) > 3 or any(len(k) > 50 for k in clean):
            raise serializers.ValidationError("Use até 3 opções por produto, como Tamanho e Cor.")
        return clean


def _options(variant):
    return {a.attribute.name: a.value for a in variant.attributes.all()}


def _key(options):
    return frozenset((k.lower(), v.lower()) for k, v in options.items())


class VariantGridView(APIView):
    """/sellers/me/products/<id>/grid/ — a grade inteira do produto de uma vez.

    PUT com as linhas que devem existir. Linha que sumiu é apagada, ou só desligada
    quando já foi vendida, para o pedido antigo continuar apontando para ela.
    """
    permission_classes = [StoreRole(*ALL_ROLES)]

    def _product(self, request, product_pk):
        from django.shortcuts import get_object_or_404
        return get_object_or_404(Product, pk=product_pk, seller=get_store(request.user))

    def _read(self, product):
        variants = product.variants.filter(is_active=True).prefetch_related("attributes__attribute")
        return [
            {"id": str(v.pk), "attributes": _options(v), "sku": v.sku, "price": v.price, "cost": v.cost, "stock": v.stock}
            for v in variants
        ]

    def get(self, request, product_pk):
        return Response(self._read(self._product(request, product_pk)))

    def put(self, request, product_pk):
        product = self._product(request, product_pk)
        if not isinstance(request.data, list) or not 1 <= len(request.data) <= 200:
            return Response({"detail": "Envie de 1 a 200 linhas."}, status=400)
        serializer = GridRowSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        rows = serializer.validated_data

        keys = [_key(r.get("attributes", {})) for r in rows]
        if len(set(keys)) != len(keys):
            return Response({"detail": "Há duas linhas com a mesma combinação."}, status=400)
        if len({frozenset(n for n, _ in k) for k in keys}) > 1:
            return Response({"detail": "Todas as linhas precisam das mesmas opções, como Tamanho e Cor."}, status=400)
        skus = [r["sku"].strip() for r in rows if r.get("sku", "").strip()]
        if len(set(skus)) != len(skus):
            return Response({"detail": "Há códigos (SKU) repetidos."}, status=400)
        taken = ProductVariant.objects.filter(
            sku__in=skus, product__seller=product.seller
        ).exclude(product=product).values_list("sku", flat=True).first()
        if taken:
            return Response({"detail": f"O código {taken} já é usado em outro produto."}, status=400)

        with transaction.atomic():
            Product.objects.select_for_update().get(pk=product.pk)
            existing = list(product.variants.select_for_update().order_by("pk"))
            options = {v.pk: _key(_options(v)) for v in existing}
            kept = set()
            for position, (row, key) in enumerate(zip(rows, keys)):
                variant = next((v for v in existing if v.pk == row.get("id") and v.pk not in kept), None) or next(
                    (v for v in existing if options[v.pk] == key and v.pk not in kept), None
                ) or ProductVariant(product=product)
                variant.stock, variant.is_active, variant.position = row["stock"], True, position
                for field in ("price", "cost"):
                    if field in row:
                        setattr(variant, field, row[field])
                variant.sku = (row.get("sku") or "").strip() or variant.sku or self._new_sku(product, row)
                variant.save()
                kept.add(variant.pk)
                if options.get(variant.pk) != key:
                    variant.attributes.set([self._value(n, v) for n, v in row.get("attributes", {}).items()])
            for variant in existing:
                if variant.pk in kept:
                    continue
                if OrderItem.objects.filter(variant=variant).exists():
                    variant.is_active = False
                    variant.save(update_fields=["is_active"])
                else:
                    variant.delete()
        return Response(self._read(product))

    @staticmethod
    def _new_sku(product, row):
        tail = "-".join(slugify(v)[:12] for v in row.get("attributes", {}).values())
        return "-".join(p for p in (product.slug[:40], tail, uuid.uuid4().hex[:6]) if p)[:100]

    @staticmethod
    def _value(name, value):
        attribute = Attribute.objects.filter(name__iexact=name).first() or Attribute.objects.get_or_create(name=name)[0]
        return AttributeValue.objects.get_or_create(attribute=attribute, value=value)[0]


# -- Números -------------------------------------------------------------------

def _days(request):
    try:
        return min(max(int(request.query_params.get("days", 30)), 1), 365)
    except ValueError:
        return 30


class StoreFinanceView(APIView):
    """GET /sellers/me/finance/?days=30 — vendas, comissão, custo e lucro."""
    permission_classes = [StoreRole(*MANAGE_ROLES)]

    def get(self, request):
        return Response(reports.finance(get_store(request.user), _days(request)))


class StoreTrafficView(APIView):
    """GET /sellers/me/traffic/?days=30 — visitas, origem e etapas até a compra."""
    permission_classes = [StoreRole(*MANAGE_ROLES)]

    def get(self, request):
        return Response(reports.traffic(get_store(request.user), _days(request)))
