"""Painel do lojista: banners da home, cupons e equipe (membros da loja).

Tudo filtrado pela loja do usuário logado (core.store_access), nunca pelo id
vindo do cliente. Papéis:
  banners  — owner, manager, editor
  cupons   — owner, manager
  equipe   — qualquer membro lista; só owner adiciona/altera/remove
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.response import Response

from apps.catalog.models import Banner
from apps.orders.models import Coupon
from core.permissions import StoreRole
from core.store_access import ALL_ROLES, MANAGE_ROLES, OWNER, get_store, get_store_access

from .models import MemberRole, SellerMember

User = get_user_model()


# -- Banners -------------------------------------------------------------------

class StoreBannerSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Banner
        fields = ["id", "title", "subtitle", "cta_text", "image", "image_url", "link_url", "active", "order", "created_at"]
        read_only_fields = ["id", "image_url", "created_at"]
        extra_kwargs = {"image": {"write_only": True, "required": False}}

    def get_image_url(self, obj):
        if not obj.image:
            return None
        request = self.context.get("request")
        url = obj.image.url
        return request.build_absolute_uri(url) if request and url.startswith("/") else url

    def validate_image(self, value):
        if value is None:
            return value
        if value.size > settings.PRODUCT_PHOTO_MAX_BYTES:
            raise serializers.ValidationError("Imagem passa de 10 MB. Use uma imagem menor.")
        pil = getattr(value, "image", None)
        if pil is not None and pil.size[0] * pil.size[1] > settings.PRODUCT_PHOTO_MAX_PIXELS:
            raise serializers.ValidationError("Imagem com resolução alta demais. Use até 40 megapixels.")
        return value

    def validate_link_url(self, value):
        value = (value or "").strip()
        # Só link interno (/...) ou https — evita javascript:, data: etc.
        if value and not (value.startswith("/") or value.startswith("https://")):
            raise serializers.ValidationError("Use um link da própria loja (começando com /) ou https://.")
        return value

    def validate(self, data):
        if self.instance is None and not data.get("image"):
            raise serializers.ValidationError({"image": "Envie a imagem do banner."})
        return data


class StoreBannerViewSet(viewsets.ModelViewSet):
    """/api/v1/sellers/me/banners/ — banners da home da loja."""
    serializer_class = StoreBannerSerializer
    permission_classes = [StoreRole(*ALL_ROLES)]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Banner.objects.filter(seller=get_store(self.request.user)).order_by("order", "-created_at")

    def perform_create(self, serializer):
        extra = {}
        if "active" not in self.request.data:
            # Envio de formulário sem o campo vira False no DRF e o banner nascia escondido.
            extra["active"] = True
        serializer.save(seller=get_store(self.request.user), **extra)


# -- Cupons --------------------------------------------------------------------

class StoreCouponSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = [
            "id", "code", "discount_percentage", "discount_amount", "valid_from", "valid_to",
            "active", "is_first_purchase_only", "min_cart_value", "max_uses", "current_uses",
        ]
        read_only_fields = ["id", "current_uses"]

    def validate_code(self, value):
        code = (value or "").strip().upper()
        if not code or not code.replace("-", "").replace("_", "").isalnum():
            raise serializers.ValidationError("Use só letras, números, - ou _.")
        qs = Coupon.objects.filter(code__iexact=code, seller=get_store(self.context["request"].user))
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Este código já está em uso. Escolha outro.")
        return code

    def validate(self, data):
        pct = data.get("discount_percentage", getattr(self.instance, "discount_percentage", None))
        amount = data.get("discount_amount", getattr(self.instance, "discount_amount", None))
        if pct and amount:
            raise serializers.ValidationError("Escolha percentual OU valor fixo, não os dois.")
        if not pct and not amount:
            raise serializers.ValidationError("Informe o percentual ou o valor de desconto.")
        if pct is not None and pct and not (0 < pct <= 100):
            raise serializers.ValidationError({"discount_percentage": "Percentual entre 1 e 100."})
        if amount is not None and amount and amount <= 0:
            raise serializers.ValidationError({"discount_amount": "Valor precisa ser maior que zero."})
        vf = data.get("valid_from", getattr(self.instance, "valid_from", None))
        vt = data.get("valid_to", getattr(self.instance, "valid_to", None))
        if vf and vt and vf >= vt:
            raise serializers.ValidationError({"valid_to": "O fim precisa ser depois do início."})
        return data


class StoreCouponViewSet(viewsets.ModelViewSet):
    """/api/v1/sellers/me/coupons/ — cupons da loja (dona/dono e gerente)."""
    serializer_class = StoreCouponSerializer
    permission_classes = [StoreRole(*MANAGE_ROLES)]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Coupon.objects.filter(seller=get_store(self.request.user)).order_by("-valid_from")

    def perform_create(self, serializer):
        serializer.save(seller=get_store(self.request.user))


# -- Equipe --------------------------------------------------------------------

class StoreMemberSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    name = serializers.CharField(source="user.full_name", read_only=True)
    is_you = serializers.SerializerMethodField()

    class Meta:
        model = SellerMember
        fields = ["id", "email", "name", "role", "is_you", "created_at"]
        read_only_fields = ["id", "email", "name", "is_you", "created_at"]

    def get_is_you(self, obj):
        request = self.context.get("request")
        return bool(request and obj.user_id == request.user.pk)


class AddMemberSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=[MemberRole.MANAGER, MemberRole.EDITOR])


class StoreMemberViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin,
                         mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """/api/v1/sellers/me/members/ — quem administra a loja, cada um com login próprio."""
    serializer_class = StoreMemberSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [StoreRole(*ALL_ROLES)()]
        return [StoreRole(OWNER)()]

    def get_queryset(self):
        return SellerMember.objects.filter(seller=get_store(self.request.user)).select_related("user")

    def create(self, request):
        ser = AddMemberSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        seller = get_store(request.user)
        user = User.objects.filter(email__iexact=ser.validated_data["email"], is_active=True).first()
        if user is None:
            return Response(
                {"email": ["Não achamos conta ativa com este e-mail. Peça para a pessoa se cadastrar primeiro."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        member, created = SellerMember.objects.get_or_create(
            seller=seller, user=user,
            defaults={"role": ser.validated_data["role"], "invited_by": request.user},
        )
        if not created:
            return Response({"email": ["Esta pessoa já faz parte da equipe."]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(member).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        member = serializer.instance
        new_role = serializer.validated_data.get("role", member.role)
        if member.role == OWNER or new_role == OWNER:
            raise serializers.ValidationError({"role": "A titularidade da loja não muda por aqui. Fale com o suporte."})
        serializer.save()

    def perform_destroy(self, instance):
        if instance.role == OWNER:
            raise serializers.ValidationError({"detail": "A dona/dono da loja não pode ser removida da equipe."})
        instance.delete()
