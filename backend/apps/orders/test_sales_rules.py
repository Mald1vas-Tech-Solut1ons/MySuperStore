"""Regras de dinheiro, estoque e frete vistas por fora, pela API."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.orders.models import Coupon, Order, OrderItem, OrderStatus
from apps.orders.tasks import expire_pending_pix_orders
from apps.payments.models import Payment, PaymentStatus, Payout
from apps.payments.processing import process_successful_payment, settle_payout
from core.testing import ADDRESS, StoreTestCase


def coupon(code, **fields):
    now = timezone.now()
    return Coupon.objects.create(
        code=code, valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1), **fields
    )


@override_settings(SHIPPING_MODE="melhor_envio", ALLOW_MOCK_INTEGRATIONS=True)
class QuotedShippingTest(StoreTestCase):
    def setUp(self):
        super().setUp()
        _, self.seller = self.shop("loja")
        self.item = self.variant(self.seller, "bolsa", "100")
        self.c = self.client_for(self.user("cliente"))
        self.add(self.c, self.item)

    def quote(self):
        return self.c.post("/api/v1/cart/shipping/quote/", {"destination_cep": "01001000"}, format="json")

    def select(self, option):
        return self.c.post(
            "/api/v1/cart/shipping/select/", {"selected_shipping": {str(self.seller.id): option}}, format="json"
        )

    def test_preco_vem_da_cotacao_do_servidor(self):
        self.quote()
        self.assertEqual(self.select({"id": 1, "price": "-99"}).data["shipping_total"], "18.50")
        self.assertEqual(self.c.post("/api/v1/orders/", ADDRESS, format="json").data["total"], "118.50")

    def test_opcao_inexistente_ou_sem_cotacao_e_recusada(self):
        self.assertEqual(self.select({"id": 1, "price": "1"}).status_code, 400)
        self.quote()
        self.assertEqual(self.select({"id": 77, "price": "1"}).status_code, 400)

    def test_pedido_exige_frete_escolhido(self):
        self.quote()
        self.assertEqual(self.c.post("/api/v1/orders/", ADDRESS, format="json").status_code, 400)

    def test_mudar_a_sacola_derruba_o_frete_escolhido(self):
        self.quote()
        self.select({"id": 1})
        self.assertEqual(self.add(self.c, self.item).data["selected_shipping"], {})

    @override_settings(ALLOW_MOCK_INTEGRATIONS=False, MELHOR_ENVIO_TOKEN="")
    def test_sem_token_nao_inventa_frete(self):
        quote = self.quote().data[str(self.seller.id)]
        self.assertIn("error", quote)
        self.assertNotIn("options", quote)


class CouponRulesTest(StoreTestCase):
    def test_cupom_fixo_da_loja_nao_passa_do_valor_dela(self):
        _, a = self.shop("a")
        _, b = self.shop("b")
        coupon("X500", discount_amount=Decimal("500"), seller=a)
        order = self.order(
            self.client_for(self.user("c")), self.variant(a, "pa", "10"), self.variant(b, "pb", "600"), coupon_code="X500"
        )
        self.assertEqual(order.total, Decimal("600"))
        self.assertEqual(sum(s.seller_amount + s.commission for s in order.sub_orders.all()), order.total)

    def test_codigo_nao_diferencia_maiusculas(self):
        _, a = self.shop("a")
        coupon("natal10", discount_percentage=Decimal("10"))
        c = self.client_for(self.user("c"))
        self.add(c, self.variant(a, "p", "100"))
        self.assertEqual(c.post("/api/v1/cart/apply_coupon/", {"code": "NATAL10"}, format="json").data["total"], "90.00")
        self.assertEqual(c.post("/api/v1/orders/", ADDRESS, format="json").data["total"], "90.00")

    def test_cancelar_devolve_o_uso(self):
        _, a = self.shop("a")
        used = coupon("UM", discount_percentage=Decimal("10"), max_uses=1)
        c = self.client_for(self.user("c"))
        order = self.order(c, self.variant(a, "p", "100"), coupon_code="UM")
        used.refresh_from_db()
        self.assertEqual(used.current_uses, 1)
        payment = Payment.objects.create(order=order, method="pix", amount=order.total)
        self.assertEqual(c.post(f"/api/v1/payments/{payment.id}/cancel/").status_code, 200)
        used.refresh_from_db()
        self.assertEqual(used.current_uses, 0)


class SellerOrderPanelTest(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.owner, self.seller = self.shop("loja")
        self.buyer = self.user("cliente")
        self.sale = self.order(self.client_for(self.buyer), self.variant(self.seller, "p", "10"))
        self.sub = self.sale.sub_orders.get()
        self.c = self.client_for(self.owner)
        self.url = f"/api/v1/orders/seller/{self.sub.id}/"

    def set_status(self, status, **extra):
        return self.c.patch(f"{self.url}update_status/", {"status": status, **extra}, format="json")

    def test_loja_nao_altera_o_proprio_repasse(self):
        self.assertEqual(self.c.patch(self.url, {"seller_amount": "9999"}, format="json").status_code, 405)
        self.assertEqual(self.c.post("/api/v1/orders/seller/", {}, format="json").status_code, 405)

    def test_endereco_so_aparece_depois_do_pagamento(self):
        self.assertIsNone(self.c.get(self.url).data["delivery"])
        self.pay(self.sale)
        self.assertEqual(self.c.get(self.url).data["delivery"]["cep"], "01001000")

    def test_nao_envia_sem_pagamento(self):
        self.assertEqual(self.set_status("delivered").status_code, 400)

    def test_fluxo_de_envio(self):
        self.pay(self.sale)
        self.assertEqual(self.set_status("processing").status_code, 200)
        sent = self.set_status("shipped", tracking_code="BR1", carrier_name="Correios", estimated_delivery_date="")
        self.assertEqual((sent.status_code, sent.data["tracking_code"]), (200, "BR1"))
        self.assertEqual(self.set_status("shipped", tracking_code="x" * 301).status_code, 400)
        self.assertEqual(self.set_status("refunded").status_code, 400)
        self.assertEqual(self.set_status("delivered").status_code, 200)

    def test_nota_fiscal(self):
        url = f"{self.url}upload_invoice/"
        self.assertEqual(self.c.post(url, {"invoice_link": "javascript:alert(1)"}, format="json").status_code, 400)
        self.assertEqual(self.c.post(url, {"invoice_link": "https://nf.com/1.pdf"}, format="json").status_code, 200)

    def test_cliente_nao_aprova_a_propria_devolucao(self):
        self.pay(self.sale)
        self.sale.sub_orders.update(status="delivered")
        c = self.client_for(self.buyer)
        item = OrderItem.objects.get()
        body = {"order_item_id": str(item.id), "reason": "remorse"}
        self.assertEqual(c.post("/api/v1/orders/returns/", {**body, "reason": "x"}, format="json").status_code, 400)
        created = c.post("/api/v1/orders/returns/", body, format="json")
        self.assertEqual(created.status_code, 201)
        url = f"/api/v1/orders/returns/{created.data['id']}/"
        self.assertEqual(c.patch(url, {"status": "refunded"}, format="json").status_code, 405)


class PaymentLifecycleTest(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.owner, self.seller = self.shop("loja")
        self.item = self.variant(self.seller, "p", "10", stock=1)
        self.c = self.client_for(self.user("cliente"))

    def stock(self):
        self.item.refresh_from_db()
        return self.item.stock

    def test_abandonado_ou_recusado_devolve_o_estoque(self):
        for status in (None, PaymentStatus.REJECTED):
            order = self.order(self.c, self.item)
            if status:
                Payment.objects.create(order=order, method="credit_card", amount=order.total, status=status)
            Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(hours=2))
            expire_pending_pix_orders()
            order.refresh_from_db()
            self.assertEqual((order.status, self.stock()), ("cancelled", 1))
            order.user.carts.get().items.all().delete()

    def test_cartao_em_analise_nao_expira(self):
        order = self.order(self.c, self.item)
        Payment.objects.create(order=order, method="credit_card", amount=order.total)
        Order.objects.update(created_at=timezone.now() - timedelta(hours=2))
        expire_pending_pix_orders()
        order.refresh_from_db()
        self.assertEqual(order.status, "pending")

    @patch("apps.payments.processing.dispatch_post_payment_tasks")
    @patch("apps.payments.services.EfiPixService.is_paid", return_value=True)
    @patch("apps.payments.services.EfiPixService.is_configured", return_value=True)
    def test_pix_pago_com_aviso_perdido_e_confirmado(self, *_):
        order = self.order(self.c, self.item)
        Payment.objects.create(order=order, method="pix", amount=order.total, efi_txid="t")
        Order.objects.update(created_at=timezone.now() - timedelta(hours=2))
        expire_pending_pix_orders()
        order.refresh_from_db()
        self.assertEqual((order.status, self.stock()), ("confirmed", 0))

    def test_pago_depois_de_cancelado(self):
        order = self.order(self.c, self.item)
        payment = Payment.objects.create(order=order, method="pix", amount=order.total)
        self.c.post(f"/api/v1/payments/{payment.id}/cancel/")
        self.assertEqual(self.stock(), 1)
        self.assertTrue(process_successful_payment(order))
        order.refresh_from_db()
        self.assertEqual((order.status, self.stock()), ("confirmed", 0))

    def test_pago_depois_de_cancelado_e_esgotado_fica_para_estorno(self):
        order = self.order(self.c, self.item)
        payment = Payment.objects.create(order=order, method="pix", amount=order.total, efi_txid="t")
        self.c.post(f"/api/v1/payments/{payment.id}/cancel/")
        type(self.item).objects.update(stock=0)
        self.assertFalse(process_successful_payment(order))
        order.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual((order.status, payment.status, self.stock()), ("cancelled", "approved", 0))
        self.assertEqual(Payout.objects.count(), 0)
        # O estorno devolve o dinheiro, mas não cria estoque.
        self.assertEqual(self.refund(self.owner, payment).status_code, 200)
        self.assertEqual(self.stock(), 0)

    def refund(self, user, payment):
        with patch("apps.payments.services.EfiPixService.is_configured", return_value=True), \
                patch("apps.payments.services.EfiPixService.refund_pix", return_value={"id": "1"}):
            return self.client_for(user).post(f"/api/v1/payments/{payment.id}/refund/", {}, format="json")

    @override_settings(EFI_WEBHOOK_SECRET="s")
    def test_aviso_do_efi_nao_reativa_pedido_estornado(self):
        order = self.order(self.c, self.item)
        payment = self.pay(order)
        self.assertEqual(self.refund(self.owner, payment).status_code, 200)
        body = {"pix": [{"txid": "tx", "valor": str(payment.amount), "devolucoes": [{"id": "1"}]}]}
        self.assertEqual(APIClient().post("/api/v1/payments/efi-webhook/?hmac=s", body, format="json").status_code, 200)
        order.refresh_from_db()
        payment.refresh_from_db()
        self.assertEqual((order.status, payment.status, self.stock()), ("refunded", "refunded", 1))

    def test_loja_nao_estorna_venda_de_outra(self):
        other_owner, other = self.shop("outra")
        order = self.order(self.c, self.item, self.variant(other, "q", "600"))
        payment = self.pay(order)
        self.assertEqual(self.refund(self.owner, payment).status_code, 403)
        self.assertEqual(self.refund(self.user("adm", role="admin", is_staff=True), payment).status_code, 200)

    def test_venda_estornada_nao_gera_repasse(self):
        order = self.order(self.c, self.item)
        self.pay(order)
        order.sub_orders.update(status=OrderStatus.REFUNDED)
        with patch("apps.payments.services.EfiPixService.send_to_seller") as send:
            self.assertFalse(settle_payout(Payout.objects.get()))
        send.assert_not_called()

    @override_settings(ALLOW_MOCK_INTEGRATIONS=False)
    def test_pix_fora_do_ar_da_erro_claro(self):
        order = self.order(self.c, self.item)
        body = {"order_id": str(order.id), "payment_method": "pix"}
        with patch("apps.payments.services.EfiPixService.is_configured", return_value=False):
            self.assertEqual(self.c.post("/api/v1/payments/process/", body, format="json").status_code, 503)
        with patch("apps.payments.services.EfiPixService.is_configured", return_value=True), \
                patch("apps.payments.services.EfiPixService.create_charge", side_effect=RuntimeError("x")):
            response = self.c.post("/api/v1/payments/process/", body, format="json")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(Payment.objects.get().pix_qr_code, "")

    def test_clique_duplo_no_cartao_nao_cobra_duas_vezes(self):
        order = self.order(self.c, self.item)
        body = {"order_id": str(order.id), "payment_method": "credit_card", "payment_token": "t",
                "customer": {"name": "x"}, "billing_address": {"city": "x"}}
        second = []

        def charge(**_):
            second.append(self.c.post("/api/v1/payments/process/", body, format="json").status_code)
            return {"success": False, "error": "recusado"}

        with patch("apps.payments.services.EfiCardService.create_card_charge", side_effect=charge) as create:
            self.assertEqual(self.c.post("/api/v1/payments/process/", body, format="json").status_code, 400)
        self.assertEqual((create.call_count, second), (1, [409]))

    def test_produto_fora_da_vitrine_nao_vende(self):
        hidden = self.variant(self.seller, "oculto", "10", is_available=False)
        self.assertEqual(self.add(self.c, hidden).status_code, 400)
        self.add(self.c, self.item)
        type(self.seller).objects.update(status="suspended")
        self.assertEqual(self.c.post("/api/v1/orders/", ADDRESS, format="json").status_code, 400)


CARD = "apps.payments.services.EfiCardService"


class CardInReviewTest(StoreTestCase):
    """Cartão que o Efí deixou em análise se resolve sozinho."""

    def setUp(self):
        super().setUp()
        _, self.seller = self.shop("loja")
        self.item = self.variant(self.seller, "p", "10", stock=1)
        self.c = self.client_for(self.user("cliente"))
        self.sale = self.order(self.c, self.item)

    def pay_card(self, status, method="credit_card"):
        body = {"order_id": str(self.sale.id), "payment_method": method, "payment_token": "t",
                "customer": {"name": "x"}, "billing_address": {"city": "x"}}
        answer = {"success": True, "charge_id": "77", "status": status, "raw_response": {"code": 200}}
        with patch(f"{CARD}.create_card_charge", return_value=answer) as self.charge:
            return self.c.post("/api/v1/payments/process/", body, format="json")

    def check(self, status, hours=0):
        Order.objects.update(created_at=timezone.now() - timedelta(hours=hours))
        with patch(f"{CARD}.charge_status", return_value=status):
            expire_pending_pix_orders()
        return self.state()

    def state(self):
        self.sale.refresh_from_db()
        self.item.refresh_from_db()
        return self.sale.status, Payment.objects.get().status, self.item.stock

    def test_aprovado_depois_confirma_o_pedido(self):
        self.assertEqual(self.pay_card("waiting").data["status"], "pending")
        self.assertEqual(self.check("waiting", hours=2), ("pending", "pending", 0))
        self.assertEqual(self.check("", hours=2), ("pending", "pending", 0))  # Efí fora do ar
        self.assertEqual(self.check("approved"), ("confirmed", "approved", 0))
        self.assertEqual(Payout.objects.count(), 1)

    def test_recusado_depois_libera_nova_tentativa_e_no_prazo_devolve_o_estoque(self):
        self.pay_card("waiting")
        self.assertEqual(self.check("unpaid"), ("pending", "rejected", 0))
        self.assertEqual(self.check("unpaid", hours=2), ("cancelled", "cancelled", 1))

    def test_recusado_na_hora_avisa_o_cliente(self):
        self.assertEqual(self.pay_card("unpaid").status_code, 400)
        self.assertEqual(self.state(), ("pending", "rejected", 0))
        self.assertEqual(self.pay_card("approved").status_code, 201)
        self.assertEqual(self.state(), ("confirmed", "approved", 0))

    def test_nao_cobra_de_novo_enquanto_analisa(self):
        self.pay_card("waiting")
        for method in ("credit_card", "pix"):
            with patch(f"{CARD}.charge_status", return_value="waiting"):
                self.assertEqual(self.pay_card("approved", method).status_code, 409)
            self.charge.assert_not_called()

    def test_cancelar_desiste_da_cobranca_antes(self):
        self.pay_card("waiting")
        url = f"/api/v1/payments/{Payment.objects.get().id}/cancel/"
        with patch(f"{CARD}.charge_status", return_value="waiting"), patch(f"{CARD}.cancel_charge") as cancel:
            cancel.return_value = False
            self.assertEqual(self.c.post(url).status_code, 409)
            self.assertEqual(self.state(), ("pending", "pending", 0))
            cancel.return_value = True
            self.assertEqual(self.c.post(url).status_code, 200)
        self.assertEqual(self.state(), ("cancelled", "cancelled", 1))

    def test_erro_do_efi_vira_resposta_vazia(self):
        from apps.payments.services import EfiCardService
        for answer in ("{'code': 500}", {"code": 404}, None, {"data": {"status": "PAID"}}):
            with patch(f"{CARD}._client") as client:
                client.return_value.detail_charge.return_value = answer
                self.assertEqual(EfiCardService.charge_status("1"), "paid" if isinstance(answer, dict) and "data" in answer else "")


class ItemReturnTest(StoreTestCase):
    """Devolver um item estorna só a parte dele."""

    def setUp(self):
        super().setUp()
        self.owner, self.seller = self.shop("loja", commission_rate=Decimal("0.10"))
        self.a = self.variant(self.seller, "a", "100")
        self.b = self.variant(self.seller, "b", "50")
        coupon("DEZ", discount_percentage=Decimal("10"))
        self.buyer = self.client_for(self.user("cliente"))
        self.sale = self.order(self.buyer, self.a, self.b, coupon_code="DEZ")  # paga 135
        self.payment = self.pay(self.sale)
        self.sub = self.sale.sub_orders.get()
        self.sale.sub_orders.update(status="delivered")
        self.c = self.client_for(self.owner)

    def ask(self, name):
        item = self.sub.items.get(product_name=name)
        created = self.buyer.post(
            "/api/v1/orders/returns/", {"order_item_id": str(item.id), "reason": "remorse"}, format="json"
        )
        return f"/api/v1/orders/returns/{created.data['id']}/update_status/"

    def give_back(self, url, answer=None, status="refunded"):
        with patch("apps.payments.services.EfiPixService.is_configured", return_value=True), \
                patch("apps.payments.services.EfiPixService.refund_pix", return_value=answer or {"id": "1"}) as self.pix, \
                patch(f"{CARD}._client") as client:
            self.card = client.return_value
            self.card.refund_card.return_value = answer or {"code": 200, "data": "Reembolso em processamento"}
            self.card.detail_charge.return_value = {"data": {"status": "paid"}}
            return self.c.patch(url, {"status": status}, format="json")

    def state(self):
        for obj in (self.sub, self.sale, self.payment, self.a, self.b):
            obj.refresh_from_db()
        return self.sub.status, self.sale.status, self.payment.status, self.payment.refunded_amount

    def finance(self):
        return self.c.get("/api/v1/sellers/me/finance/").data

    def test_um_item_volta_e_o_resto_continua_valendo(self):
        url = self.ask("a")
        listed = self.c.get("/api/v1/orders/returns/").data
        row = (listed["results"] if "results" in listed else listed)[0]
        self.assertEqual((row["product_name"], row["refund_value"]), ("a", "90.00"))
        self.assertEqual(self.give_back(url).status_code, 200)
        self.assertEqual(self.pix.call_args.args[1], Decimal("90.00"))  # com o cupom, não os 100 da etiqueta
        self.assertEqual(self.state(), ("delivered", "confirmed", "approved", Decimal("90.00")))
        self.assertEqual((self.a.stock, self.b.stock), (10, 9))
        self.assertEqual(Payout.objects.get().amount, Decimal("40.50"))
        self.assertEqual(self.sub.commission_entry.amount, Decimal("4.50"))
        data = self.finance()
        self.assertEqual(
            (data["orders"], data["products"], data["commission"], data["net"], data["to_receive"], data["refunded"]),
            (1, Decimal("45.00"), Decimal("4.50"), Decimal("40.50"), Decimal("40.50"),
             {"value": Decimal("90.00"), "orders": 1}),
        )
        self.assertEqual([p["product_name"] for p in data["by_product"]], ["b"])
        self.assertEqual(self.c.get("/api/v1/sellers/me/analytics/").data["kpis"]["total_revenue"], Decimal("40.50"))

    def test_todos_os_itens_devolvidos_fecham_a_venda(self):
        for name in ("a", "b"):
            self.assertEqual(self.give_back(self.ask(name)).status_code, 200)
        self.assertEqual(self.state(), ("refunded", "refunded", "refunded", Decimal("135.00")))
        self.assertEqual((self.a.stock, self.b.stock), (10, 10))
        self.assertEqual(self.finance()["refunded"], {"value": Decimal("135.00"), "orders": 1})

    def test_devolucao_estornada_nao_reabre(self):
        url = self.ask("a")
        self.give_back(url)
        for status in ("approved", "refunded"):
            self.assertEqual(self.give_back(url, status=status).status_code, 400)
        self.assertEqual(self.state()[3], Decimal("90.00"))

    def test_estorno_recusado_nao_muda_nada(self):
        url = self.ask("a")
        self.assertEqual(self.give_back(url, answer={"nome": "erro"}).status_code, 502)
        self.assertEqual(self.state(), ("delivered", "confirmed", "approved", Decimal("0.00")))
        self.assertEqual((self.a.stock, self.sub.refunded_amount, Payout.objects.get().amount), (9, 0, Decimal("121.50")))
        self.assertEqual(self.give_back(url).status_code, 200)

    def test_cartao_estorna_so_o_item_em_centavos(self):
        Payment.objects.update(method="credit_card", efi_charge_id="77")
        self.assertEqual(self.give_back(self.ask("a")).status_code, 200)
        self.card.refund_card.assert_called_once_with(params={"id": "77"}, body={"amount": 9000})
        self.card.cancel_charge.assert_not_called()

    def test_estorno_total_depois_de_devolver_um_item(self):
        self.give_back(self.ask("a"))
        with patch("apps.payments.services.EfiPixService.is_configured", return_value=True), \
                patch("apps.payments.services.EfiPixService.refund_pix", return_value={"id": "1"}) as pix:
            self.assertEqual(self.c.post(f"/api/v1/payments/{self.payment.id}/refund/", {}, format="json").status_code, 200)
        self.assertEqual(pix.call_args.args[1], Decimal("45.00"))
        self.assertEqual(self.state()[:3], ("refunded", "refunded", "refunded"))
        self.assertEqual((self.a.stock, self.b.stock), (10, 10))
