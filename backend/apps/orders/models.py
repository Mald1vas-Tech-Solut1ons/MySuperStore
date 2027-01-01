import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper


class OrderStatus(models.TextChoices):
    PENDING = "pending", "Aguardando pagamento"
    CONFIRMED = "confirmed", "Pagamento confirmado"
    PROCESSING = "processing", "Em processamento"
    SHIPPED = "shipped", "Enviado"
    DELIVERED = "delivered", "Entregue"
    CANCELLED = "cancelled", "Cancelado"
    REFUNDED = "refunded", "Reembolsado"

class Coupon(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=50, db_index=True)
    seller = models.ForeignKey("sellers.Seller", on_delete=models.CASCADE, null=True, blank=True, related_name="coupons")
    discount_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    active = models.BooleanField(default=True)
    
    # Regras de Negócio Avançadas
    is_first_purchase_only = models.BooleanField(default=False)
    min_cart_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    current_uses = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "cupom"
        verbose_name_plural = "cupons"
        constraints = [
            # Cada loja tem os próprios códigos: duas lojas podem ter BEMVINDO10.
            models.UniqueConstraint("seller", Upper("code"), name="uniq_coupon_code_per_store"),
            models.UniqueConstraint(
                Upper("code"), condition=Q(seller__isnull=True), name="uniq_platform_coupon_code"
            ),
        ]

    def __str__(self):
        return self.code

class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="orders"
    )
    # Loja em cujo domínio a compra foi feita. Vazio = vitrine da plataforma.
    store = models.ForeignKey(
        "sellers.Seller", on_delete=models.SET_NULL, null=True, blank=True, related_name="store_orders"
    )
    # Por onde a venda entrou. Hoje só "site"; Mercado Livre e Shopee entram com outro valor.
    channel = models.CharField(max_length=30, default="site", db_default="site")
    # Snapshot do endereço no momento da compra
    address_recipient = models.CharField(max_length=150)
    address_cep = models.CharField(max_length=8)
    address_logradouro = models.CharField(max_length=200)
    address_numero = models.CharField(max_length=20)
    address_complemento = models.CharField(max_length=100, blank=True)
    address_bairro = models.CharField(max_length=100)
    address_cidade = models.CharField(max_length=100)
    address_uf = models.CharField(max_length=2)

    order_number = models.CharField(max_length=30, unique=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    shipping = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    notes = models.TextField(blank=True)
    # Cupom consumido por este pedido: o uso é devolvido se o pedido for cancelado sem pagamento.
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"
        ordering = ["-created_at"]

    def __str__(self):
        return self.order_number


class SubOrder(models.Model):
    """Sub-pedido por vendedor — permite fulfillment independente por loja."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="sub_orders")
    seller = models.ForeignKey("sellers.Seller", on_delete=models.SET_NULL, null=True, related_name="sub_orders")
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    # Frete deste lojista (pago pelo cliente; repassado ao lojista p/ a etiqueta)
    shipping = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Comissão da plataforma = subtotal × seller.commission_rate (não incide no frete)
    commission = models.DecimalField(max_digits=10, decimal_places=2)
    # Valor que o vendedor recebe = (subtotal - commission) + shipping
    seller_amount = models.DecimalField(max_digits=10, decimal_places=2)
    # Parte de `subtotal` e de `commission` desfeita por devolução de item. A venda guarda o valor original.
    refunded_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0, db_default=0)
    refunded_commission = models.DecimalField(max_digits=10, decimal_places=2, default=0, db_default=0)
    status = models.CharField(max_length=20, choices=OrderStatus.choices, default=OrderStatus.PENDING)
    tracking_code = models.CharField(max_length=300, blank=True, help_text="Código ou link de rastreio")
    carrier_name = models.CharField(max_length=50, blank=True, help_text="Ex: Correios, Jadlog, Lalamove")
    estimated_delivery_date = models.DateField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    invoice_link = models.URLField(max_length=500, blank=True, help_text="Link para a Nota Fiscal (PDF)")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "sub-pedido"
        verbose_name_plural = "sub-pedidos"

    def __str__(self):
        return f"{self.order.order_number} — {self.seller}"


class OrderItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sub_order = models.ForeignKey(SubOrder, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.SET_NULL, null=True)
    product_name = models.CharField(max_length=250)
    variant_sku = models.CharField(max_length=100)
    variant_attributes = models.JSONField(default=dict)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    # Custo da peça no dia da venda; vazio quando a loja não informou.
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "item do pedido"
        verbose_name_plural = "itens do pedido"

    def __str__(self):
        return f"{self.quantity}x {self.product_name}"

class ReturnStatus(models.TextChoices):
    REQUESTED = "requested", "Solicitado"
    APPROVED = "approved", "Aprovado (Aguardando Envio)"
    SHIPPED_BACK = "shipped_back", "Em Devolução (Correios)"
    REFUNDED = "refunded", "Estornado"
    REJECTED = "rejected", "Rejeitado"

class ReturnReason(models.TextChoices):
    REMORSE = "remorse", "Arrependimento (7 dias)"
    DEFECT = "defect", "Produto com defeito"
    WRONG = "wrong", "Produto errado"
    LATE = "late", "Atraso extremo na entrega"

class ReturnRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_item = models.OneToOneField(OrderItem, on_delete=models.CASCADE, related_name="return_request")
    reason = models.CharField(max_length=20, choices=ReturnReason.choices)
    status = models.CharField(max_length=20, choices=ReturnStatus.choices, default=ReturnStatus.REQUESTED)
    customer_notes = models.TextField(blank=True)
    seller_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "solicitação de devolução"
        verbose_name_plural = "solicitações de devolução"

    def __str__(self):
        return f"Devolução: {self.order_item.product_name} - {self.status}"
