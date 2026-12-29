import importlib
import time
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.carts.models import Cart
from apps.catalog.models import Category, Product
from apps.orders.models import Coupon, Order
from apps.sellers.models import Seller, SellerMember
from core.testing import PASSWORD, StoreTestCase
from rest_framework.test import APIClient

from . import totp
from .crypto import decrypt, encrypt
from .models import AuditLog, LoginEvent, StoreDomain, StoreEvent, StoreSettings, SystemPulse
from .storefront_views import source_of
from .tasks import heartbeat_task, purge_old_records_task

BROWSER = "Mozilla/5.0 (iPhone) Mobile Safari"
SURF, OBRA = "https://surf.com.br", "https://obra.com.br"


class TwoStores(StoreTestCase):
    """Duas lojas exclusivas, cada uma no seu domínio, e uma loja comum da plataforma."""

    def setUp(self):
        super().setUp()
        self.surf_owner, self.surf = self.exclusive("surf", "surf.com.br", brand={"name": "Surf Shop"})
        self.obra_owner, self.obra = self.exclusive("obra", "obra.com.br")
        self.atelie_owner, self.atelie = self.shop("atelie")
        self.prancha = self.variant(self.surf, "prancha", "100")
        self.cimento = self.variant(self.obra, "cimento", "40")
        self.painel = self.variant(self.atelie, "painel", "70")
        self.buyer = self.user("cliente")

    def exclusive(self, name, host, **conf):
        owner, seller = self.shop(name)
        StoreSettings.objects.create(seller=seller, exclusive=True, **conf)
        StoreDomain.objects.create(seller=seller, host=host, is_primary=True)
        return owner, seller

    def on(self, origin, user=None):
        client = APIClient(HTTP_ORIGIN=origin) if origin else APIClient()
        if user:
            client.force_authenticate(get_user_model().objects.get(pk=user.pk))
        return client

    def names(self, response):
        rows = response.data["results"] if "results" in response.data else response.data
        return sorted(r["name"] for r in rows)


class StorefrontIsolationTest(TwoStores):
    URL = "/api/v1/catalog/products/"

    def test_cada_dominio_mostra_so_a_propria_loja(self):
        self.assertEqual(self.names(self.on(SURF).get(self.URL)), ["prancha"])
        self.assertEqual(self.names(self.on("https://www.obra.com.br").get(self.URL)), ["cimento"])
        # Loja exclusiva não aparece na vitrine da plataforma nem no endereço dela.
        self.assertEqual(self.names(self.on(None).get(self.URL)), ["painel"])
        self.assertEqual(self.on(SURF).get(f"{self.URL}cimento/").status_code, 404)
        self.assertEqual(self.on(None).get(f"{self.URL}cimento/").status_code, 404)

    def test_servidor_do_site_diz_o_dominio_pelo_cabecalho(self):
        r = APIClient().get("/api/v1/storefront/config/", HTTP_X_STORE_HOST="surf.com.br")
        self.assertEqual(r.data["store"]["brand"], {"name": "Surf Shop"})
        self.assertTrue(r.data["store"]["exclusive"])
        self.assertEqual(r.data["store"]["url"], SURF)
        self.assertEqual(self.on("https://desconhecido.com.br").get("/api/v1/storefront/config/").data, {"store": None})

    def test_loja_suspensa_sai_do_ar(self):
        Seller.objects.filter(pk=self.surf.pk).update(status="suspended")
        self.assertIsNone(self.on(SURF).get("/api/v1/storefront/config/").data["store"])
        self.assertEqual(self.names(self.on(SURF).get(self.URL)), ["painel"])

    def test_lojas_exclusivas_fora_da_lista_publica(self):
        self.assertNotIn("surf", str(self.on(None).get("/api/v1/sellers/").data))
        self.assertIn("atelie", str(self.on(None).get("/api/v1/sellers/").data))

    def test_mapa_do_site_por_loja(self):
        slugs = [p["slug"] for p in self.on(SURF).get("/api/v1/storefront/sitemap/").data["products"]]
        self.assertEqual(slugs, ["prancha"])

    @override_settings(CORS_ALLOW_ALL_ORIGINS=False, CORS_ALLOWED_ORIGINS=[])
    def test_dominio_cadastrado_pode_chamar_a_api(self):
        def allowed(origin):
            return self.on(origin).get(self.URL).headers.get("Access-Control-Allow-Origin")
        self.assertEqual(allowed(SURF), SURF)
        self.assertIsNone(allowed("https://desconhecido.com.br"))
        self.assertIsNone(allowed("http://surf.com.br"))

    def test_trocar_o_dominio_vale_na_hora(self):
        self.on(SURF).get(self.URL)
        domain = StoreDomain.objects.get(host="surf.com.br")
        domain.host = "ondas.com.br"
        domain.save()
        self.assertIsNone(self.on(SURF).get("/api/v1/storefront/config/").data["store"])
        self.assertEqual(self.names(self.on("https://ondas.com.br").get(self.URL)), ["prancha"])


class CartPerStoreTest(TwoStores):
    def test_sacola_e_pedidos_separados(self):
        surf, obra = self.on(SURF, self.buyer), self.on(OBRA, self.buyer)
        self.assertEqual(self.add(surf, self.prancha).status_code, 201)
        self.assertEqual(self.add(surf, self.cimento).status_code, 400)  # peça de outra loja
        self.assertEqual(obra.get("/api/v1/cart/").data["items"], [])
        order = self.order(surf)
        self.assertEqual((order.store, order.channel), (self.surf, "site"))
        self.assertEqual(len(surf.get("/api/v1/orders/").data["results"]), 1)
        self.assertEqual(len(obra.get("/api/v1/orders/").data["results"]), 0)
        self.pay(order)
        self.assertEqual(Cart.of(self.buyer, self.surf).items.count(), 0)

    def test_sacola_da_plataforma_acompanha_a_loja_que_ganha_dominio(self):
        self.add(self.on(None, self.buyer), self.painel)
        StoreDomain.objects.create(seller=self.atelie, host="atelie.com.br", is_primary=True)
        items = self.on("https://atelie.com.br", self.buyer).get("/api/v1/cart/").data["items"]
        self.assertEqual(len(items), 1)

    def test_loja_que_so_divulga_nao_vende(self):
        self.obra.settings.catalog_only = True
        self.obra.settings.save()
        self.assertEqual(self.add(self.on(OBRA, self.buyer), self.cimento).status_code, 400)

    def test_mesmo_codigo_de_cupom_em_duas_lojas(self):
        now = timezone.now()
        body = {"code": "bemvindo", "valid_from": now - timedelta(days=1), "valid_to": now + timedelta(days=1)}
        for owner, pct in ((self.surf_owner, "10"), (self.obra_owner, "50")):
            r = self.client_for(owner).post("/api/v1/sellers/me/coupons/", {**body, "discount_percentage": pct}, format="json")
            self.assertEqual(r.status_code, 201, r.data)
        again = self.client_for(self.surf_owner).post(
            "/api/v1/sellers/me/coupons/", {**body, "discount_percentage": "5"}, format="json"
        )
        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.order(self.on(SURF, self.buyer), self.prancha, coupon_code="BEMVINDO").total, Decimal("90.00"))
        self.assertEqual(self.order(self.on(OBRA, self.buyer), self.cimento, coupon_code="BEMVINDO").total, Decimal("20.00"))

    def test_primeira_compra_conta_por_loja(self):
        now = timezone.now()
        for seller in (self.surf, self.obra):
            Coupon.objects.create(
                code="PRIMEIRA", seller=seller, discount_percentage=10, is_first_purchase_only=True,
                valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1),
            )
        self.order(self.on(SURF, self.buyer), self.prancha, coupon_code="PRIMEIRA")
        self.assertEqual(self.order(self.on(OBRA, self.buyer), self.cimento, coupon_code="PRIMEIRA").total, Decimal("36.00"))


class ShippingPerStoreTest(TwoStores):
    def total(self, origin, variant, quantity=1):
        client = self.on(origin, self.buyer)
        self.add(client, variant, quantity)
        return client.post("/api/v1/orders/", self._address(), format="json").data["shipping"]

    def _address(self):
        from core.testing import ADDRESS
        return ADDRESS

    def test_cada_loja_com_seu_preco_e_seu_frete_gratis(self):
        StoreSettings.objects.filter(seller=self.surf).update(
            shipping_mode="flat", flat_shipping_price=Decimal("18"), free_shipping_min=Decimal("250")
        )
        StoreSettings.objects.filter(seller=self.obra).update(shipping_mode="flat", flat_shipping_price=Decimal("90"))
        self.assertEqual(Decimal(self.total(SURF, self.prancha)), Decimal("18"))
        self.assertEqual(Decimal(self.total(SURF, self.prancha, 3)), Decimal("0"))
        self.assertEqual(Decimal(self.total(OBRA, self.cimento)), Decimal("90"))

    def test_cotacao_usa_a_conta_da_propria_loja(self):
        StoreSettings.objects.filter(seller=self.surf).update(
            shipping_mode="melhor_envio", melhor_envio_token_encrypted=encrypt("token-da-surf")
        )
        client = self.on(SURF, self.buyer)
        self.add(client, self.prancha)
        used = []

        def calculate(service, *args, **kwargs):
            used.append(service.token)
            return [{"id": 1, "name": "PAC", "price": "22.00", "custom_price": "22.00", "company": {"name": "Correios"}}]

        with mock.patch("apps.orders.services.melhor_envio.MelhorEnvioService.calculate_shipping", calculate):
            r = client.post("/api/v1/cart/shipping/quote/", {"destination_cep": "20040002"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(used, ["token-da-surf"])


class PanelTest(TwoStores):
    def grid(self, user, variant, rows):
        return self.client_for(user).put(f"/api/v1/sellers/me/products/{variant.product_id}/grid/", rows, format="json")

    def test_grade_de_tamanho_e_cor(self):
        rows = [
            {"attributes": {"Tamanho": t, "Cor": c}, "price": None, "stock": 3, "cost": "20"}
            for t in ("P", "M") for c in ("Azul", "Preto")
        ]
        r = self.grid(self.surf_owner, self.prancha, rows)
        self.assertEqual((r.status_code, len(r.data)), (200, 4), r.data)
        public = self.on(SURF).get("/api/v1/catalog/products/prancha/").data
        self.assertEqual(len(public["variants"]), 4)
        self.assertEqual([[a["value"] for a in v["attributes"]] for v in public["variants"]],
                         [["P", "Azul"], ["P", "Preto"], ["M", "Azul"], ["M", "Preto"]])  # na ordem da grade
        self.assertNotIn("cost", str(public))  # custo é segredo da loja

        # Vende uma, tira a grade inteira menos P/Azul: a vendida só é desligada.
        sold = next(v for v in r.data if v["attributes"] == {"Tamanho": "M", "Cor": "Preto"})
        self.order(self.on(SURF, self.buyer), self.prancha.product.variants.get(pk=sold["id"]))
        keep = next(v for v in r.data if v["attributes"] == {"Tamanho": "P", "Cor": "Azul"})
        r = self.grid(self.surf_owner, self.prancha, [{**keep, "stock": 9}])
        self.assertEqual([(v["id"], v["stock"]) for v in r.data], [(keep["id"], 9)])
        self.assertEqual(self.prancha.product.variants.filter(is_active=False).count(), 1)

    def test_grade_recusa_linha_repetida_e_produto_de_outra_loja(self):
        row = {"attributes": {"Tamanho": "P"}, "stock": 1}
        self.assertEqual(self.grid(self.surf_owner, self.prancha, [row, {**row, "attributes": {"tamanho": "p"}}]).status_code, 400)
        self.assertEqual(self.grid(self.surf_owner, self.prancha, [row, {"attributes": {"Cor": "Azul"}, "stock": 1}]).status_code, 400)
        self.assertEqual(self.grid(self.surf_owner, self.cimento, [row]).status_code, 404)

    def test_mesmo_sku_em_lojas_diferentes(self):
        self.assertEqual(self.grid(self.surf_owner, self.prancha, [{"sku": "001", "stock": 1}]).status_code, 200)
        self.assertEqual(self.grid(self.obra_owner, self.cimento, [{"sku": "001", "stock": 1}]).status_code, 200)
        other = self.variant(self.surf, "quilha", "10")
        self.assertEqual(self.grid(self.surf_owner, other, [{"sku": "001", "stock": 1}]).status_code, 400)

    def test_categorias_sao_de_cada_loja(self):
        url = "/api/v1/sellers/me/categories/"
        surf, obra = self.client_for(self.surf_owner), self.client_for(self.obra_owner)
        a = surf.post(url, {"name": "Ofertas"}, format="json")
        b = obra.post(url, {"name": "Ofertas"}, format="json")
        self.assertEqual((a.status_code, b.status_code), (201, 201))
        self.assertNotEqual(a.data["slug"], b.data["slug"])
        self.assertEqual(surf.post(url, {"name": "ofertas"}, format="json").status_code, 400)
        self.assertEqual([c["name"] for c in surf.get(url).data], ["Ofertas"])
        self.assertEqual(surf.delete(f"{url}{b.data['id']}/").status_code, 404)
        self.assertEqual(self.names(self.on(SURF).get("/api/v1/catalog/categories/")), ["Ofertas"])
        r = surf.patch(f"/api/v1/sellers/me/products/{self.prancha.product_id}/", {"category": b.data["id"]}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_marca_e_frete_pelo_painel(self):
        url, owner = "/api/v1/sellers/me/storefront/", self.client_for(self.surf_owner)
        r = owner.patch(url, {
            "brand": {"hero": {"title": "Boas ondas"}, "whatsapp": "+55 (11) 99999-8888"},
            "palette": {"clay": "#0077AA"}, "shipping_mode": "melhor_envio", "melhor_envio_token": "segredo-123",
            "exclusive": False,
        }, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["brand"], {"name": "Surf Shop", "hero": {"title": "Boas ondas"}, "whatsapp": "5511999998888"})
        self.assertTrue(r.data["exclusive"])  # só a plataforma muda
        self.assertNotIn("segredo-123", str(r.data) + str(AuditLog.objects.values_list("changes", flat=True)))
        conf = StoreSettings.objects.get(seller=self.surf)
        self.assertNotIn("segredo-123", conf.melhor_envio_token_encrypted)
        self.assertEqual(decrypt(conf.melhor_envio_token_encrypted), "segredo-123")
        for bad in (
            {"brand": {"images": {"hero": "javascript:alert(1)"}}}, {"brand": {"xpto": "a"}},
            {"palette": {"clay": "red;}body{"}}, {"shipping_mode": "flat"}, {"flat_shipping_price": "-1"},
        ):
            self.assertEqual(owner.patch(url, bad, format="json").status_code, 400, bad)

    def test_equipe_le_mas_nao_muda_a_marca(self):
        helper = self.user("ajudante")
        SellerMember.objects.create(seller=self.surf, user=helper, role="manager")
        client = self.client_for(helper)
        self.assertEqual(client.get("/api/v1/sellers/me/storefront/").status_code, 200)
        self.assertEqual(client.patch("/api/v1/sellers/me/storefront/", {"catalog_only": True}, format="json").status_code, 403)

    def test_quem_cuida_de_duas_lojas_escolhe(self):
        SellerMember.objects.create(seller=self.obra, user=self.surf_owner, role="editor")
        def current(**headers):
            rows = self.client_for(self.surf_owner).get("/api/v1/sellers/me/stores/", **headers).data
            return next(r["slug"] for r in rows if r["current"])
        self.assertEqual(current(), "surf")
        self.assertEqual(current(HTTP_X_STORE_ID=str(self.obra.pk)), "obra")
        self.assertEqual(current(HTTP_ORIGIN=OBRA), "obra")
        # Pedir uma loja de que não é membro não abre nada.
        self.assertEqual(current(HTTP_X_STORE_ID=str(self.atelie.pk)), "surf")

    def test_financeiro_so_afirma_lucro_com_custo_informado(self):
        client = self.client_for(self.surf_owner)
        self.pay(self.order(self.on(SURF, self.buyer), self.prancha))
        data = client.get("/api/v1/sellers/me/finance/").data
        self.assertEqual((data["orders"], data["products"], data["profit"], data["items_without_cost"]), (1, Decimal("100.00"), None, 1))
        Order.objects.all().first().sub_orders.first().items.update(unit_cost=Decimal("30"))
        data = client.get("/api/v1/sellers/me/finance/").data
        self.assertEqual(data["profit"], Decimal("58.00"))  # 100 - 12 de comissão - 30 de custo
        self.assertEqual(len(data["by_day"]), 30)
        self.assertEqual(data["by_day"][-1]["products"], Decimal("100.00"))
        self.assertEqual(self.client_for(self.obra_owner).get("/api/v1/sellers/me/finance/").data["orders"], 0)

    def test_custo_fica_gravado_no_pedido(self):
        self.prancha.cost = Decimal("33")
        self.prancha.save()
        order = self.order(self.on(SURF, self.buyer), self.prancha)
        self.assertEqual(order.sub_orders.first().items.first().unit_cost, Decimal("33.00"))


class TrafficTest(TwoStores):
    def event(self, origin, kind, visit="visita-0001", agent=BROWSER, **data):
        return self.on(origin).post(
            "/api/v1/storefront/event/", {"kind": kind, "visit": visit, **data}, format="json", HTTP_USER_AGENT=agent
        )

    def test_origem_e_funil(self):
        self.event(SURF, "visit", referrer="https://l.instagram.com/?u=x")
        self.event(SURF, "visit", referrer="https://l.instagram.com/?u=x")  # recarregou
        self.event(SURF, "product_view", product="prancha")
        self.event(SURF, "visit", visit="visita-0002", utm_source="google", utm_campaign="verao")
        self.event(SURF, "product_view", visit="visita-0002", product="cimento")  # de outra loja
        self.event(SURF, "visit", visit="visita-0003", agent="Googlebot/2.1")
        data = self.client_for(self.surf_owner).get("/api/v1/sellers/me/traffic/").data
        self.assertEqual(data["visits"], 2)
        self.assertEqual([s["value"] for s in data["funnel"]], [2, 1, 0, 0, 0])
        self.assertEqual({s["source"]: s["visits"] for s in data["sources"]}, {"Instagram": 1, "Google": 1})
        self.assertEqual(data["campaigns"], [{"campaign": "verao", "visits": 1}])
        self.assertEqual(self.client_for(self.obra_owner).get("/api/v1/sellers/me/traffic/").data["visits"], 0)

    def test_sem_dominio_conta_para_a_unica_loja_da_vitrine(self):
        self.event(None, "visit")
        self.assertEqual(StoreEvent.objects.get().seller, self.atelie)

    def test_origem_legivel(self):
        self.assertEqual(source_of("", "", "surf.com.br"), "Direto")
        self.assertEqual(source_of("", "https://surf.com.br/produto/x", "surf.com.br"), "Direto")
        self.assertEqual(source_of("ig", "", ""), "Instagram")
        self.assertEqual(source_of("", "https://blog.exemplo.com/post?email=a@b.c", ""), "blog.exemplo.com")
        self.assertEqual(source_of("", "http://[quebrado", ""), "Direto")

    def test_evento_invalido(self):
        self.assertEqual(self.event(SURF, "xpto").status_code, 400)
        self.assertEqual(self.event(SURF, "visit", visit="<script>").status_code, 400)


class AdminTest(TwoStores):
    def setUp(self):
        super().setUp()
        self.boss = self.user("chefe", role="admin", is_staff=True)
        self.admin = self.client_for(self.boss)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", FRONTEND_URL="https://plataforma.test")
    def test_abre_loja_nova_pronta_para_configurar(self):
        r = self.admin.post("/api/v1/admin/stores/", {
            "store_name": "Loja de Surf Norte", "owner_email": "Nova@Dona.com", "owner_first_name": "Nova",
            "domain": "https://www.surfnorte.com.br/", "whatsapp": "5511988887777", "commission_rate": "0.05",
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual([d["host"] for d in r.data["domains"]], ["surfnorte.com.br"])
        self.assertTrue(r.data["exclusive"] and r.data["invite_sent"])
        self.assertIn("https://plataforma.test/redefinir-senha", mail.outbox[0].body)
        owner = get_user_model().objects.get(email="nova@dona.com")
        self.assertFalse(owner.has_usable_password())
        self.assertFalse(owner.is_staff)
        panel = self.client_for(owner).get("/api/v1/sellers/me/storefront/")
        self.assertEqual(panel.data["brand"]["name"], "Loja de Surf Norte")
        config = self.on("https://surfnorte.com.br").get("/api/v1/storefront/config/").data["store"]
        self.assertEqual(config["brand"]["whatsapp"], "5511988887777")
        again = self.admin.post("/api/v1/admin/stores/", {
            "store_name": "loja de surf norte", "owner_email": "nova@dona.com", "owner_first_name": "N",
            "domain": "surfnorte.com.br",
        }, format="json")
        self.assertEqual(set(again.data), {"store_name", "owner_email", "domain"})

    def test_dominios(self):
        url = "/api/v1/admin/domains/"
        r = self.admin.post(url, {"seller": str(self.atelie.pk), "host": "www.Atelie.com.br"}, format="json")
        self.assertEqual((r.status_code, r.data["host"], r.data["is_primary"]), (201, "atelie.com.br", True))
        r = self.admin.post(url, {"seller": str(self.atelie.pk), "host": "atelie.com", "is_primary": True}, format="json")
        self.assertEqual(StoreDomain.objects.get(seller=self.atelie, is_primary=True).host, "atelie.com")
        for bad in ("surf.com.br", "sem ponto", "a..b", ""):
            self.assertEqual(self.admin.post(url, {"seller": str(self.atelie.pk), "host": bad}, format="json").status_code, 400)

    def test_so_admin_da_plataforma_entra(self):
        for path in ("stores", "domains", "audit", "logins", "health", f"stores/{self.surf.pk}/settings"):
            self.assertEqual(self.client_for(self.surf_owner).get(f"/api/v1/admin/{path}/").status_code, 403, path)
            self.assertEqual(self.admin.get(f"/api/v1/admin/{path}/").status_code, 200, path)

    def test_auditoria_diz_quem_mudou_o_que(self):
        self.client_for(self.surf_owner).patch(
            f"/api/v1/sellers/me/products/{self.prancha.product_id}/", {"base_price": "120"}, format="json",
            HTTP_X_FORWARDED_FOR="1.1.1.1, 9.9.9.9",
        )
        row = self.admin.get("/api/v1/admin/audit/?target_type=catalog.Product").data["results"][0]
        self.assertEqual(
            (row["actor_email"], row["store_name"], row["action"], row["changes"], row["ip"]),
            ("surf@test.com", "surf", "update", {"base_price": ["1E+2", "1.2E+2"]}, "9.9.9.9"),
        )
        self.assertEqual(self.admin.delete(f"/api/v1/admin/audit/{row['id']}/").status_code, 405)

    def test_plataforma_decide_exclusividade(self):
        r = self.admin.patch(f"/api/v1/admin/stores/{self.surf.pk}/settings/", {"exclusive": False}, format="json")
        self.assertFalse(r.data["exclusive"])

    def test_saude_mostra_o_que_verificou(self):
        def state(name):
            checks = self.admin.get("/api/v1/admin/health/").data["checks"]
            return next(c["state"] for c in checks if c["name"] == name)
        self.assertEqual(state("Banco de dados"), "ok")
        self.assertEqual(state("Tarefas automáticas"), "unknown")
        heartbeat_task()
        self.assertEqual(state("Tarefas automáticas"), "ok")
        SystemPulse.objects.update(at=timezone.now() - timedelta(hours=1))
        self.assertEqual(state("Tarefas automáticas"), "error")

    def test_limpeza_respeita_os_prazos(self):
        old, new = LoginEvent.objects.create(success=True, method="password"), LoginEvent.objects.create(success=True, method="password")
        LoginEvent.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=200))
        purge_old_records_task()
        self.assertEqual(list(LoginEvent.objects.all()), [new])


class LoginTest(StoreTestCase):
    def login(self, **extra):
        return APIClient().post("/api/v1/auth/login/", {"email": "ana@test.com", "password": PASSWORD, **extra}, format="json")

    def code(self, user, shift=0):
        user.refresh_from_db()
        return totp.code_at(decrypt(user.totp_secret_encrypted), int(time.time()) // totp.STEP + shift)

    def test_codigo_confere_com_o_padrao(self):
        # Vetor da RFC 6238 (SHA-1, T = 59 s).
        self.assertEqual(totp.code_at("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59 // 30), "287082")

    def test_acessos_registrados(self):
        self.user("ana")
        self.login()
        self.login(password="errada")
        self.assertEqual(
            list(LoginEvent.objects.order_by("pk").values_list("success", "reason", "email")),
            [(True, "", "ana@test.com"), (False, "invalid_credentials", "ana@test.com")],
        )

    def test_segundo_fator(self):
        ana = self.user("ana")
        client = self.client_for(ana)
        self.assertIn("qr_code", client.post("/api/v1/auth/2fa/").data)
        self.assertEqual(self.login().status_code, 200)  # ainda não confirmou o aplicativo
        self.assertEqual(client.put("/api/v1/auth/2fa/", {"code": "000000"}, format="json").status_code, 400)
        client = self.client_for(ana)
        code = self.code(ana, -1)
        self.assertEqual(client.put("/api/v1/auth/2fa/", {"code": code}, format="json").status_code, 200)

        self.assertEqual((self.login().status_code, self.login().data["code"]), (401, "otp_required"))
        self.assertEqual(self.login(otp=code).data["code"], "otp_invalid")  # já usado
        ok = self.login(otp=self.code(ana))
        self.assertEqual(ok.status_code, 200)
        self.assertIn("access", ok.data)
        # Senha errada nunca revela que existe segundo fator.
        self.assertNotIn("otp", str(self.login(password="errada").data))

    @mock.patch("apps.users.views.auth_views.id_token.verify_oauth2_token",
                return_value={"email": "ana@test.com", "email_verified": True, "given_name": "Ana"})
    def test_google_respeita_conta_desativada_e_segundo_fator(self, _):
        ana = self.user("ana", is_active=False)
        def google():
            return APIClient().post("/api/v1/auth/google/", {"token": "t"}, format="json")
        self.assertEqual(google().status_code, 403)
        ana.is_active, ana.totp_enabled, ana.totp_secret_encrypted = True, True, encrypt(totp.new_secret())
        ana.save()
        self.assertEqual(google().data["code"], "otp_required")

    @mock.patch("apps.users.views.auth_views.id_token.verify_oauth2_token",
                return_value={"email": "ana@test.com", "email_verified": True, "given_name": "Ana"})
    def test_google_anula_senha_de_cadastro_nao_confirmado(self, _):
        self.user("ana", email_verified_at=None, is_active=False)
        self.assertEqual(APIClient().post("/api/v1/auth/google/", {"token": "t"}, format="json").status_code, 200)
        self.assertEqual(self.login().status_code, 401)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class IdentityTest(TwoStores):
    def test_email_e_pix_saem_em_nome_da_loja_do_pedido(self):
        from apps.payments.services import _pix_label
        from apps.users.notifications import notify_order_confirmed_customer

        order = self.order(self.on(SURF, self.buyer), self.prancha)
        notify_order_confirmed_customer(order)
        html = mail.outbox[-1].alternatives[0][0]
        self.assertIn("Surf Shop", html)
        self.assertIn(SURF, html)
        self.assertNotIn("Macramê", html)
        self.assertNotIn("acram", html)
        self.assertEqual(_pix_label(order), "Surf Shop")
        # A loja comum continua com a marca configurada no servidor.
        mine = self.order(self.on(None, self.buyer), self.painel)
        notify_order_confirmed_customer(mine)
        self.assertNotIn("Surf Shop", mail.outbox[-1].alternatives[0][0])

    def test_assistente_de_cada_loja(self):
        from apps.assistant.context import system_prompt
        from .tenancy import use_store

        with use_store(self.surf):
            surf = system_prompt()
        self.assertIn("Surf Shop", surf)
        self.assertIn("prancha", surf)
        for alien in ("cimento", "painel", "acram", "ateliê", "fio", "Eli"):
            self.assertNotIn(alien, surf)
        with use_store(None):
            self.assertNotIn("prancha", system_prompt())


class MigrationTest(TestCase):
    def test_categorias_ficam_com_a_unica_loja(self):
        user = get_user_model().objects.create_user(email="a@test.com", password=PASSWORD)
        seller = Seller.objects.create(user=user, store_name="a", slug="a")
        module = importlib.import_module("apps.catalog.migrations.0016_category_owner")
        module.dar_dono_as_categorias(django_apps, None)
        self.assertTrue(Category.objects.exists())
        self.assertFalse(Category.objects.exclude(seller=seller).exists())
        self.assertEqual(Product.objects.count(), 0)
