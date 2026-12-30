from rest_framework import serializers
from apps.orders.models import Coupon
from apps.sellers.models import Seller
from apps.users.models import User

class AdminCouponSerializer(serializers.ModelSerializer):
    seller_name = serializers.CharField(source="seller.store_name", read_only=True)

    class Meta:
        model = Coupon
        fields = [
            "id", "code", "seller", "seller_name",
            "discount_percentage", "discount_amount",
            "valid_from", "valid_to", "active"
        ]

    def validate_code(self, value):
        code = (value or "").strip().upper()
        if not code or not code.replace("-", "").replace("_", "").isalnum():
            raise serializers.ValidationError("Use só letras, números, - ou _.")
        return code

    def validate(self, data):
        code = data.get("code", getattr(self.instance, "code", ""))
        seller = data.get("seller", getattr(self.instance, "seller", None))
        same = Coupon.objects.filter(code__iexact=code, seller=seller)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError({"code": "Este código já está em uso nesta loja. Escolha outro."})

        # Um tipo de desconto só, contando o que já está salvo quando a edição é parcial.
        percentage = data.get("discount_percentage", getattr(self.instance, "discount_percentage", None))
        amount = data.get("discount_amount", getattr(self.instance, "discount_amount", None))
        if percentage is not None and percentage and not (0 < percentage <= 100):
            raise serializers.ValidationError({"discount_percentage": "Percentual entre 1 e 100."})
        if amount is not None and amount and amount <= 0:
            raise serializers.ValidationError({"discount_amount": "Valor precisa ser maior que zero."})

        if percentage and amount:
            raise serializers.ValidationError("Um cupom não pode ter porcentagem e valor fixo ao mesmo tempo.")
        if not percentage and not amount:
            raise serializers.ValidationError("Informe o percentual ou o valor de desconto.")
        if data.get("valid_from") and data.get("valid_to"):
            if data["valid_from"] >= data["valid_to"]:
                raise serializers.ValidationError("A data de início deve ser anterior à data de término.")
        return data

class AdminSellerListSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.SerializerMethodField()

    class Meta:
        model = Seller
        fields = [
            "id", "store_name", "slug", "status", "created_at",
            "user_email", "user_name", "max_installments"
        ]

    def get_user_name(self, obj):
        return obj.user.full_name

from apps.catalog.models import Banner

class AdminBannerSerializer(serializers.ModelSerializer):
    link = serializers.CharField(source="link_url", required=False, allow_blank=True)

    class Meta:
        model = Banner
        fields = ["id", "title", "image", "link", "active", "order", "created_at"]

