import uuid
from django.conf import settings
from django.db import models
from django.db.models import Sum


class Cart(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Usuário logado ou sessão anônima (ambos podem coexistir)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="carts"
    )
    # Uma sacola por loja: o que a pessoa põe numa loja não aparece na outra.
    # Vazio = vitrine da plataforma.
    store = models.ForeignKey(
        "sellers.Seller", on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    session_key = models.CharField(max_length=40, blank=True)
    coupon = models.ForeignKey("orders.Coupon", on_delete=models.SET_NULL, null=True, blank=True)
    
    # Logística
    destination_cep = models.CharField(max_length=9, blank=True)
    # Formato: {"seller_id": {"id": 1, "company": "Correios", "name": "PAC", "price": "18.50", "delivery_time": 5}}
    selected_shipping = models.JSONField(default=dict, blank=True)
    # Última cotação feita pelo servidor: {"seller_id": {"id da opção": {...opção}}}.
    # A escolha do cliente só aponta para uma destas opções; o preço nunca vem do navegador.
    shipping_quotes = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "carrinho"
        verbose_name_plural = "carrinhos"
        constraints = [
            models.UniqueConstraint(fields=["user", "store"], name="uniq_cart_per_store"),
            models.UniqueConstraint(
                fields=["user"], condition=models.Q(store__isnull=True), name="uniq_platform_cart"
            ),
        ]

    def __str__(self):
        return f"Carrinho de {self.user or self.session_key}"

    @classmethod
    def of(cls, user, store=None):
        """Sacola da pessoa nesta loja. A da plataforma vem junto se só tiver peças desta loja."""
        cart = cls.objects.filter(user=user, store=store).first()
        if cart is None and store is not None:
            old = cls.objects.filter(user=user, store__isnull=True).first()
            if old and old.items.exists() and not old.items.exclude(variant__product__seller=store).exists():
                old.store = store
                old.save(update_fields=["store"])
                return old
        return cart or cls.objects.get_or_create(user=user, store=store)[0]

    @property
    def subtotal(self):
        return sum(item.subtotal for item in self.items.all())

    @property
    def total(self):
        return self.products_total + self.shipping_total

    @property
    def products_total(self):
        """Produtos já com o desconto do cupom (sem frete)."""
        from apps.orders.pricing import coupon_discount
        if not self.coupon_id:
            return self.subtotal
        items = list(self.items.select_related("variant__product"))
        return sum(item.subtotal for item in items) - coupon_discount(self.coupon, items)

    @property
    def free_shipping(self):
        """Frete grátis quando os produtos com desconto atingem o mínimo da loja."""
        from decimal import Decimal
        return Decimal(str(self.products_total)) >= self.free_shipping_min

    @property
    def free_shipping_min(self):
        from apps.orders.shipping import free_shipping_min
        return free_shipping_min(self.sellers())

    def sellers(self):
        from apps.sellers.models import Seller
        ids = self.items.values_list("variant__product__seller_id", flat=True)
        return list(Seller.objects.filter(pk__in=set(ids)).select_related("settings"))

    @property
    def quoted_shipping_total(self):
        """Frete cotado (Melhor Envio), antes do frete grátis — só das lojas com peça na sacola.

        selected_shipping pode guardar cotações antigas de lojas que já saíram do carrinho;
        somar tudo cobrava frete fantasma (ex.: R$ 53,79 de uma loja sem item na sacola).
        """
        from decimal import Decimal
        return sum((self.seller_shipping_price(seller) for seller in self.sellers()), Decimal("0.00"))

    def seller_shipping_price(self, seller):
        """Frete de UMA loja. No modo fixo o servidor impõe o preço; senão vale a cotação escolhida."""
        from decimal import Decimal
        from apps.orders.shipping import flat_price
        fixed = flat_price(seller)
        if fixed is not None:
            return fixed
        data = (self.selected_shipping or {}).get(str(seller.pk)) or {}
        return Decimal(str(data.get("price", 0) or 0))

    @property
    def shipping_total(self):
        """Frete cobrado do cliente: zero quando há frete grátis (a loja paga a etiqueta)."""
        from decimal import Decimal
        return Decimal("0.00") if self.free_shipping else self.quoted_shipping_total

    def invalidate_shipping(self):
        """A sacola mudou (peso, valor, lojas): a cotação antiga não vale mais."""
        if self.selected_shipping or self.shipping_quotes:
            self.selected_shipping = {}
            self.shipping_quotes = {}
            self.save(update_fields=["selected_shipping", "shipping_quotes", "updated_at"])

    def sellers_missing_shipping(self):
        """Ids das lojas da sacola que ainda não têm frete escolhido (só no modo de cotação)."""
        from apps.orders.shipping import flat_price
        if self.free_shipping:
            return []
        return [
            str(s.pk) for s in self.sellers()
            if flat_price(s) is None and str(s.pk) not in (self.selected_shipping or {})
        ]

    @property
    def item_count(self):
        return self.items.aggregate(count=Sum("quantity"))["count"] or 0


class CartItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        verbose_name = "item do carrinho"
        verbose_name_plural = "itens do carrinho"
        unique_together = [("cart", "variant")]

    def __str__(self):
        return f"{self.quantity}x {self.variant}"

    @property
    def subtotal(self):
        return self.variant.effective_price * self.quantity
