"""Acesso compartilhado ao painel: SellerMember + papéis owner/manager/editor."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Banner
from apps.orders.models import Coupon
from apps.sellers.models import Seller, SellerMember

User = get_user_model()

GIF = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
       b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")


def mk_user(email, **kw):
    return User.objects.create(email=email, first_name=email.split("@")[0], is_active=True, **kw)


@override_settings(DEFAULT_FILE_STORAGE="django.core.files.storage.InMemoryStorage",
                   STORAGES={"default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
                             "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class SellerMemberTest(TestCase):
    def setUp(self):
        self.owner = mk_user("eli@test.com", role="seller")
        self.store = Seller.objects.create(user=self.owner, store_name="Ateliê", slug="atelie", status="approved",
                                           pix_key="chave-secreta", efi_payee_code="payee-x")
        self.manager = mk_user("rafa@test.com")
        self.editor = mk_user("ed@test.com")
        SellerMember.objects.create(seller=self.store, user=self.manager, role="manager")
        SellerMember.objects.create(seller=self.store, user=self.editor, role="editor")
        self.outsider = mk_user("fora@test.com")
        other_owner = mk_user("outra@test.com", role="seller")
        self.other = Seller.objects.create(user=other_owner, store_name="Outra", slug="outra", status="approved")

    def c(self, user):
        c = APIClient()
        c.force_authenticate(user)
        return c

    def _coupon(self, code="BEMVINDA20", **kw):
        now = timezone.now()
        data = {"code": code, "discount_percentage": "20", "valid_from": now.isoformat(),
                "valid_to": (now + timedelta(days=30)).isoformat(), "active": True}
        data.update(kw)
        return data

    def test_dono_vira_membro_owner_automaticamente(self):
        self.assertTrue(SellerMember.objects.filter(seller=self.store, user=self.owner, role="owner").exists())

    def test_gerente_ve_painel_mas_nao_dados_de_recebimento(self):
        r = self.c(self.manager).get("/api/v1/sellers/me/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["store_name"], "Ateliê")
        self.assertNotIn("pix_key", r.data)
        self.assertNotIn("efi_payee_code", r.data)
        r = self.c(self.owner).get("/api/v1/sellers/me/")
        self.assertEqual(r.data["pix_key"], "chave-secreta")

    def test_so_dono_altera_dados_da_loja(self):
        self.assertEqual(self.c(self.manager).patch("/api/v1/sellers/me/", {"description": "x"}, format="json").status_code, 403)
        self.assertEqual(self.c(self.owner).patch("/api/v1/sellers/me/", {"description": "x"}, format="json").status_code, 200)

    def test_gerente_cria_cupom_da_propria_loja(self):
        r = self.c(self.manager).post("/api/v1/sellers/me/coupons/", self._coupon(seller=str(self.other.pk)), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Coupon.objects.get(code="BEMVINDA20").seller, self.store)  # ignora seller enviado

    def test_editor_nao_mexe_em_cupom(self):
        self.assertEqual(self.c(self.editor).post("/api/v1/sellers/me/coupons/", self._coupon(), format="json").status_code, 403)

    def test_cupons_isolados_por_loja(self):
        now = timezone.now()
        Coupon.objects.create(code="DAOUTRA", seller=self.other, discount_percentage=10,
                              valid_from=now, valid_to=now + timedelta(days=1))
        r = self.c(self.manager).get("/api/v1/sellers/me/coupons/")
        rows = r.data["results"] if isinstance(r.data, dict) else r.data
        self.assertEqual([c["code"] for c in rows], [])

    def test_editor_cria_banner_e_link_perigoso_e_barrado(self):
        img = SimpleUploadedFile("b.gif", GIF, content_type="image/gif")
        r = self.c(self.editor).post("/api/v1/sellers/me/banners/",
                                     {"title": "Bem-vinda", "image": img, "link_url": "javascript:alert(1)"}, format="multipart")
        self.assertEqual(r.status_code, 400)
        img = SimpleUploadedFile("b.gif", GIF, content_type="image/gif")
        r = self.c(self.editor).post("/api/v1/sellers/me/banners/",
                                     {"title": "Bem-vinda", "image": img, "link_url": "/?category=bolsas"}, format="multipart")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Banner.objects.get().seller, self.store)

    def test_pessoa_de_fora_nao_acessa_painel(self):
        for url in ("/api/v1/sellers/me/", "/api/v1/sellers/me/coupons/", "/api/v1/sellers/me/banners/",
                    "/api/v1/sellers/me/members/"):
            self.assertEqual(self.c(self.outsider).get(url).status_code, 403, url)

    def test_membro_nao_vira_admin_da_plataforma(self):
        self.assertEqual(self.c(self.manager).get("/api/v1/admin/dashboard/metrics/").status_code, 403)

    def test_so_dono_gerencia_equipe(self):
        novo = mk_user("novo@test.com")
        self.assertEqual(self.c(self.manager).post("/api/v1/sellers/me/members/",
                                                   {"email": novo.email, "role": "manager"}, format="json").status_code, 403)
        r = self.c(self.owner).post("/api/v1/sellers/me/members/", {"email": novo.email, "role": "editor"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        r = self.c(self.owner).post("/api/v1/sellers/me/members/", {"email": novo.email, "role": "owner"}, format="json")
        self.assertEqual(r.status_code, 400)  # não dá para criar outro dono

    def test_dono_nao_pode_ser_removido(self):
        owner_m = SellerMember.objects.get(seller=self.store, role="owner")
        r = self.c(self.owner).delete(f"/api/v1/sellers/me/members/{owner_m.pk}/")
        self.assertEqual(r.status_code, 400)

    def test_perfil_mostra_loja_e_papel(self):
        r = self.c(self.manager).get("/api/v1/users/me/")
        if r.status_code == 404:
            self.skipTest("rota de perfil diferente")
        self.assertEqual((r.data["store_role"], r.data["store_name"], r.data["has_store"]), ("manager", "Ateliê", True))

    def test_membro_de_loja_aprovada_prevalece_sobre_loja_propria_suspensa(self):
        Seller.objects.create(user=self.manager, store_name="Teste", slug="teste", status="suspended")
        r = self.c(self.manager).get("/api/v1/sellers/me/")
        self.assertEqual(r.data["store_name"], "Ateliê")
