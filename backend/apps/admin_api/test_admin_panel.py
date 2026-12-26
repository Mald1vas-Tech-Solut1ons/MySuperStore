import importlib
from datetime import timedelta

from django.test import override_settings
from django.urls import clear_url_caches
from django.utils import timezone

import config.urls
from core.testing import StoreTestCase


class AdminPanelTest(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.client_for(self.user("adm", role="admin", is_staff=True))

    def metrics(self):
        return self.admin.get("/api/v1/admin/dashboard/metrics/").data

    def test_faturamento_conta_so_venda_paga(self):
        _, seller = self.shop("loja")
        c = self.client_for(self.user("cliente"))
        item = self.variant(seller, "p", "100")
        self.order(c, item)  # não paga
        self.assertEqual(self.metrics()["revenue"], {"value": 0.0, "change": None, "is_positive": True})
        self.pay(self.order(c))
        data = self.metrics()
        self.assertEqual(data["revenue"]["value"], 100.0)
        self.assertEqual(len(data["monthly"]), 6)
        self.assertEqual(data["monthly"][-1]["revenue"], 100.0)
        self.assertNotIn("churn", data)

    def create_coupon(self, **fields):
        now = timezone.now()
        body = {"valid_from": now - timedelta(days=1), "valid_to": now + timedelta(days=1), **fields}
        return self.admin.post("/api/v1/admin/coupons/", body, format="json")

    def test_cupom_tem_limite_e_codigo_padronizado(self):
        self.assertEqual(self.create_coupon(code="mega", discount_percentage="500").status_code, 400)
        self.assertEqual(self.create_coupon(code="natal10", discount_percentage="10").data["code"], "NATAL10")
        self.assertEqual(self.create_coupon(code="Natal10", discount_percentage="10").status_code, 400)


class MediaRouteTest(StoreTestCase):
    def tearDown(self):
        importlib.reload(config.urls)
        clear_url_caches()

    def test_sem_pasta_de_midia_a_rota_nao_existe(self):
        with override_settings(MEDIA_ROOT=""):
            importlib.reload(config.urls)
            clear_url_caches()
            self.assertEqual(self.client.get("/media/manage.py").status_code, 404)
