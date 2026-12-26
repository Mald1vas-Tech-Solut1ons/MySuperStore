import uuid
from django.conf import settings
from django.db import models
from django.db.models import Sum


class Cart(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Usuário logado ou sessão anônima (ambos podem coexistir)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="cart"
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

    def __str__(self):
        return f"Carrinho de {self.user or self.session_key}"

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
        """Frete grátis quando os produtos com desconto atingem settings.FREE_SHIPPING_MIN."""
        from decimal import Decimal
        from django.conf import settings
        return Decimal(str(self.products_total)) >= settings.FREE_SHIPPING_MIN

    @property
    def quoted_shipping_total(self):
        """Frete cotado (Melhor Envio), antes do frete grátis — só das lojas com peça na sacola.

        selected_shipping pode guardar cotações antigas de lojas que já saíram do carrinho;
        somar tudo cobrava frete fantasma (ex.: R$ 53,79 de uma loja sem item na sacola).
        """
        from decimal import Decimal
        sellers_in_cart = {str(s) for s in self.items.values_list("variant__product__seller_id", flat=True)}
        return sum((self.seller_shipping_price(sid) for sid in sellers_in_cart), Decimal("0.00"))

    def seller_shipping_price(self, seller_id):
        """Frete de UMA loja. No modo fixo o servidor impõe o preço; senão vale a cotação escolhida."""
        from decimal import Decimal
        from django.conf import settings
        if settings.SHIPPING_MODE == "flat":
            return settings.FLAT_SHIPPING_PRICE
        data = (self.selected_shipping or {}).get(str(seller_id)) or {}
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
        from django.conf import settings
        if settings.SHIPPING_MODE == "flat" or self.free_shipping:
            return []
        sellers = {str(s) for s in self.items.values_list("variant__product__seller_id", flat=True)}
        return [s for s in sellers if s not in (self.selected_shipping or {})]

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
