"""Atalhos para montar loja, produto, cliente e pedido nos testes."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

PASSWORD = "Senha!Forte9"
ADDRESS = {
    "address_recipient": "Cliente", "address_cep": "01001000", "address_logradouro": "Rua A",
    "address_numero": "1", "address_bairro": "Centro", "address_cidade": "São Paulo", "address_uf": "SP",
}


@override_settings(SHIPPING_MODE="flat", FLAT_SHIPPING_PRICE=Decimal("0"), FREE_SHIPPING_MIN=Decimal("999999"))
class StoreTestCase(TestCase):
    def setUp(self):
        cache.clear()  # limites de tentativa ficam no cache

    def user(self, name, **fields):
        user = get_user_model().objects.create_user(
            email=f"{name}@test.com", password=PASSWORD, first_name=name, last_name="T"
        )
        for key, value in {"is_active": True, "email_verified_at": timezone.now(), **fields}.items():
            setattr(user, key, value)
        user.save()
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(get_user_model().objects.get(pk=user.pk))
        return client

    def shop(self, name, **fields):
        from apps.sellers.models import Seller
        owner = self.user(name)
        return owner, Seller.objects.create(
            user=owner, store_name=name, slug=name,
            **{"status": "approved", "origin_cep": "01001000", **fields},
        )

    def variant(self, seller, name, price, stock=10, **fields):
        from apps.catalog.models import Product, ProductVariant
        product = Product.objects.create(
            seller=seller, name=name, slug=name, base_price=Decimal(price), **{"is_available": True, **fields}
        )
        return ProductVariant.objects.create(product=product, sku=name, stock=stock)

    def add(self, client, variant, quantity=1):
        return client.post("/api/v1/cart/items/", {"variant_id": str(variant.id), "quantity": quantity}, format="json")

    def order(self, client, *variants, **extra):
        from apps.orders.models import Order
        for variant in variants:
            response = self.add(client, variant)
            self.assertEqual(response.status_code, 201, response.data)
        response = client.post("/api/v1/orders/", {**ADDRESS, **extra}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return Order.objects.get(pk=response.data["id"])

    def pay(self, order, **fields):
        from apps.payments.models import Payment
        from apps.payments.processing import process_successful_payment
        payment = Payment.objects.create(order=order, method="pix", amount=order.total, efi_txid="tx", **fields)
        process_successful_payment(order)
        payment.refresh_from_db()
        order.refresh_from_db()
        return payment
