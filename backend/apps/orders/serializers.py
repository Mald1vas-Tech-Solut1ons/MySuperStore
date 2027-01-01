from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from apps.carts.models import Cart
from apps.catalog.models import ProductVariant
from apps.stores.tenancy import client_ip, current_store, store_settings
from .models import Order, OrderItem, OrderStatus, ReturnStatus, SubOrder, ReturnRequest
from .pricing import coupon_discount, coupon_problem, find_coupon

class ReturnRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReturnRequest
        fields = ["id", "reason", "status", "customer_notes", "seller_notes", "created_at", "updated_at"]

class ReturnPanelSerializer(ReturnRequestSerializer):
    """Devolução na lista: qual item, de qual pedido e quanto volta para o cliente."""
    product_name = serializers.CharField(source="order_item.product_name", read_only=True)
    quantity = serializers.IntegerField(source="order_item.quantity", read_only=True)
    order_number = serializers.CharField(source="order_item.sub_order.order.order_number", read_only=True)
    refund_value = serializers.SerializerMethodField()

    class Meta(ReturnRequestSerializer.Meta):
        fields = [*ReturnRequestSerializer.Meta.fields, "product_name", "quantity", "order_number", "refund_value"]

    def get_refund_value(self, obj):
        from .returns import item_refund
        if obj.status in (ReturnStatus.REFUNDED, ReturnStatus.REJECTED):
            return None
        return str(item_refund(obj.order_item, obj.order_item.sub_order)[0])


class OrderItemSerializer(serializers.ModelSerializer):
    return_request = ReturnRequestSerializer(read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product_name",
            "variant_sku",
            "variant_attributes",
            "quantity",
            "unit_price",
            "total",
            "return_request",
            "created_at",
        ]


class SubOrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    seller_name = serializers.CharField(source="seller.store_name", read_only=True)

    class Meta:
        model = SubOrder
        fields = [
            "id",
            "seller",
            "seller_name",
            "subtotal",
            "shipping",
            "commission",
            "seller_amount",
            "refunded_amount",
            "refunded_commission",
            "status",
            "tracking_code",
            "carrier_name",
            "estimated_delivery_date",
            "dispatched_at",
            "invoice_link",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class SellerSubOrderSerializer(SubOrderSerializer):
    """Venda vista pela loja: com o endereço de entrega, que só aparece depois do pagamento."""
    delivery = serializers.SerializerMethodField()

    class Meta(SubOrderSerializer.Meta):
        fields = [*SubOrderSerializer.Meta.fields, "delivery"]
        read_only_fields = fields

    def get_delivery(self, obj):
        if obj.status not in (
            OrderStatus.CONFIRMED, OrderStatus.PROCESSING, OrderStatus.SHIPPED, OrderStatus.DELIVERED
        ):
            return None
        order = obj.order
        return {
            field: getattr(order, f"address_{field}")
            for field in ("recipient", "cep", "logradouro", "numero", "complemento", "bairro", "cidade", "uf")
        }


class DispatchSerializer(serializers.Serializer):
    """O que o lojista pode mudar numa venda: andamento e dados de envio. Nunca valores."""
    status = serializers.ChoiceField(choices=OrderStatus.choices)
    tracking_code = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=300)
    carrier_name = serializers.CharField(required=False, allow_blank=True, allow_null=True, max_length=50)
    estimated_delivery_date = serializers.DateField(required=False, allow_null=True)


class OrderSerializer(serializers.ModelSerializer):
    sub_orders = SubOrderSerializer(many=True, read_only=True)
    payment = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "subtotal",
            "shipping",
            "total",
            "status",
            "address_recipient",
            "address_cep",
            "address_logradouro",
            "address_numero",
            "address_complemento",
            "address_bairro",
            "address_cidade",
            "address_uf",
            "notes",
            "payment",
            "sub_orders",
            "created_at",
            "updated_at",
        ]

    def get_payment(self, obj):
        p = getattr(obj, "payment", None)
        if not p:
            return None
        return {
            "id": str(p.id),
            "status": p.status,
            "method": p.method,
            "refunded_amount": str(p.refunded_amount),
        }


class OrderCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = [
            "address_recipient",
            "address_cep",
            "address_logradouro",
            "address_numero",
            "address_complemento",
            "address_bairro",
            "address_cidade",
            "address_uf",
            "notes",
            "coupon_code",
        ]

    coupon_code = serializers.CharField(required=False, write_only=True)

    def validate(self, data):
        user = self.context["request"].user
        try:
            cart = Cart.objects.get(user=user, store=current_store())
        except Cart.DoesNotExist:
            raise serializers.ValidationError("Carrinho não encontrado.")

        if not cart.items.exists():
            raise serializers.ValidationError("O carrinho está vazio.")

        # Validação transacional de estoque
        for item in cart.items.all():
            variant = item.variant
            conf = store_settings(variant.product.seller)
            if not variant.is_purchasable or (conf and conf.catalog_only):
                raise serializers.ValidationError(
                    f"{variant.product.name} não está mais à venda. Remova da sacola para continuar."
                )
            if variant.stock < item.quantity:
                raise serializers.ValidationError(
                    f"Estoque insuficiente para o produto {variant.product.name} ({variant.sku}). Restam apenas {variant.stock} unidades."
                )

        coupon_code = data.get("coupon_code")
        if coupon_code:
            problem = coupon_problem(find_coupon(coupon_code, cart.sellers()), user, list(cart.items.select_related("variant__product")))
            if problem:
                raise serializers.ValidationError({"coupon_code": problem})

        return data

    def create(self, validated_data):
        user = self.context["request"].user
        store = current_store()
        cart = Cart.objects.get(user=user, store=store)
        cart_items = list(cart.items.select_related("variant__product__seller"))

        with transaction.atomic():
            # 1. Bloqueia os registros no banco para evitar race conditions
            for item in cart_items:
                ProductVariant.objects.select_for_update().get(id=item.variant.id)

            # 2. Gera o número do pedido legível
            # (6 dígitos: com 4, o sorteio repetia em dias de movimento e o pedido falhava)
            import secrets
            order_number = f"{timezone.localdate():%Y%m%d}-{secrets.randbelow(10**6):06d}"

            # 3. Calcula totais do pedido principal
            from decimal import Decimal, ROUND_HALF_UP
            subtotal = sum(item.subtotal for item in cart_items)
            # Frete: o CLIENTE paga. Vem das cotações que ele selecionou no carrinho
            # (cart.selected_shipping = {seller_id: {price, ...}}, via Melhor Envio).
            shipping = cart.quoted_shipping_total  # frete cotado; o grátis é decidido abaixo, com o desconto deste pedido

            # Sem código explícito, vale o cupom aplicado na sacola: o total que o
            # cliente viu já tinha esse desconto e o pedido precisa bater com ele.
            coupon_code = validated_data.pop("coupon_code", None)
            found = find_coupon(coupon_code, cart.sellers()) if coupon_code else cart.coupon
            discount = 0
            coupon = None
            if coupon_code or found:
                from django.db.models import F
                from apps.orders.models import Coupon

                # O "aplicar cupom" do carrinho é só consultivo: aqui, dentro da
                # transação e com o cupom travado, revalida tudo e consome 1 uso.
                coupon = Coupon.objects.select_for_update().get(pk=found.pk) if found else None
                problem = coupon_problem(coupon, user, cart_items)
                if problem:
                    raise serializers.ValidationError({"coupon_code": problem})
                Coupon.objects.filter(pk=coupon.pk).update(current_uses=F("current_uses") + 1)
                discount = coupon_discount(coupon, cart_items)

                validated_data["notes"] = f"Cupom aplicado: {coupon.code} (-R$ {discount:.2f})\n" + validated_data.get("notes", "")

            # Frete grátis medido nos produtos já com o desconto DESTE pedido (o servidor decide,
            # não o carrinho: o cupom do checkout pode diferir do salvo no carrinho).
            free_shipping = (Decimal(str(subtotal)) - Decimal(str(discount or 0))) >= cart.free_shipping_min
            if free_shipping:
                shipping = Decimal("0")
            elif cart.sellers_missing_shipping():
                raise serializers.ValidationError(
                    {"detail": "Escolha o frete de cada loja antes de fechar o pedido."}
                )
            # Total final = (produtos - desconto) + frete. O desconto NÃO incide no frete.
            total = max(Decimal("0"), Decimal(str(subtotal)) - Decimal(str(discount or 0))) + Decimal(str(shipping))

            # 4. Cria a Order principal
            order = Order.objects.create(
                user=user,
                store=store,
                order_number=order_number,
                subtotal=subtotal,
                shipping=shipping,
                total=total,
                coupon=coupon,
                ip_address=client_ip(self.context["request"]),
                **validated_data,
            )

            # 5. Agrupa itens por vendedor para criar SubOrders
            items_by_seller = {}
            for item in cart_items:
                seller = item.variant.product.seller
                if seller not in items_by_seller:
                    items_by_seller[seller] = []
                items_by_seller[seller].append(item)

            # 5a. Rateia o desconto do cupom por vendedor para conservar o valor:
            # a soma dos seller_amount + comissões precisa bater com o total pago.
            # - Cupom de loja: o desconto recai só sobre os itens daquela loja.
            # - Cupom da plataforma: rateado proporcionalmente ao subtotal de cada loja
            #   (a sobra de arredondamento vai para o último vendedor, fechando exato).
            seller_groups = list(items_by_seller.items())
            discount_dec = Decimal(str(discount or 0))
            discount_by_seller = {}
            if discount_dec > 0 and subtotal > 0:
                if coupon and coupon.seller:
                    for seller, items in seller_groups:
                        discount_by_seller[seller] = discount_dec if seller == coupon.seller else Decimal("0")
                else:
                    running = Decimal("0")
                    last_idx = len(seller_groups) - 1
                    for idx, (seller, items) in enumerate(seller_groups):
                        if idx == last_idx:
                            alloc = discount_dec - running
                        else:
                            s_sub = Decimal(str(sum(item.subtotal for item in items)))
                            alloc = (discount_dec * s_sub / Decimal(str(subtotal))).quantize(
                                Decimal("0.01"), rounding=ROUND_HALF_UP
                            )
                            running += alloc
                        discount_by_seller[seller] = alloc

            for seller, items in seller_groups:
                gross_subtotal = sum(item.subtotal for item in items)
                alloc = discount_by_seller.get(seller, Decimal("0"))
                # Subtotal efetivo = o que o cliente realmente pagou por esta loja.
                sub_subtotal = max(Decimal("0"), Decimal(str(gross_subtotal)) - alloc)
                # Frete deste lojista (cliente paga; o valor vai para o lojista
                # pagar a etiqueta no Melhor Envio). Comissão NÃO incide sobre frete.
                # Frete grátis: o cliente não paga e a loja não recebe frete (ela paga a etiqueta).
                sub_shipping = Decimal("0") if free_shipping else cart.seller_shipping_price(seller)
                commission = round(sub_subtotal * seller.commission_rate, 2)
                # Lojista recebe: (produto - comissão) + frete cheio.
                seller_amount = (sub_subtotal - commission) + sub_shipping

                sub_order = SubOrder.objects.create(
                    order=order,
                    seller=seller,
                    subtotal=sub_subtotal,
                    shipping=sub_shipping,
                    commission=commission,
                    seller_amount=seller_amount,
                )

                for item in items:
                    # Coleta os atributos da variante
                    attributes = {}
                    for attr_val in item.variant.attributes.all():
                        attributes[attr_val.attribute.name] = attr_val.value

                    # Cria o item do pedido
                    OrderItem.objects.create(
                        sub_order=sub_order,
                        variant=item.variant,
                        product_name=item.variant.product.name,
                        variant_sku=item.variant.sku,
                        variant_attributes=attributes,
                        quantity=item.quantity,
                        unit_price=item.variant.effective_price,
                        unit_cost=item.variant.cost,
                        total=item.subtotal,
                    )

                    # Baixa atômica e condicional: só desconta se ainda houver unidades no banco
                    # AGORA (não no objeto lido antes). Duas compras simultâneas da mesma peça
                    # única: uma passa, a outra recebe 'esgotou' e o pedido inteiro é desfeito.
                    from django.db.models import F as _F
                    baixou = ProductVariant.objects.filter(
                        id=item.variant_id, stock__gte=item.quantity
                    ).update(stock=_F("stock") - item.quantity)
                    if not baixou:
                        raise serializers.ValidationError(
                            {"detail": f"{item.variant.product.name} acabou de esgotar. Atualize sua sacola."}
                        )

            # 6. Atualiza data do carrinho para fins de analytics (carrinho já não é limpo imediatamente)
            cart.updated_at = timezone.now()
            cart.save(update_fields=["updated_at"])

        return order
