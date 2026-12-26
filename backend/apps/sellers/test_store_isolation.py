"""O que uma loja (ou cliente) não pode ver nem mexer da outra."""
import uuid
from io import BytesIO
from tempfile import mkdtemp

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient

from apps.catalog.models import Banner
from apps.sellers.consumers import ChatConsumer
from apps.sellers.models import ChatRoom, SellerReview
from core.testing import StoreTestCase


class ReviewRulesTest(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.owner, self.seller = self.shop("loja")
        self.item = self.variant(self.seller, "p", "10")
        self.c = self.client_for(self.user("cliente"))
        self.sub = self.order(self.c, self.item).sub_orders.get()

    def test_loja_so_e_avaliada_por_venda_enviada_e_nao_mexe_na_nota(self):
        url = "/api/v1/sellers/me/reviews-received/"
        body = {"sub_order": str(self.sub.id), "rating": "1", "comment": "ruim"}
        self.assertEqual(self.c.post(url, body, format="json").status_code, 400)
        type(self.sub).objects.update(status="delivered")
        created = self.c.post(url, body, format="json")
        self.assertEqual(created.status_code, 201)
        owner = self.client_for(self.owner)
        detail = f"{url}{created.data['id']}/"
        self.assertEqual(owner.patch(detail, {"rating": "5"}, format="json").status_code, 405)
        self.assertEqual(owner.delete(detail).status_code, 405)
        self.assertEqual(SellerReview.objects.get().rating, 1)

    def test_produto_so_e_avaliado_por_quem_comprou(self):
        url = f"/api/v1/catalog/products/{self.item.product.slug}/reviews/"
        body = {"rating": "5", "subject": "ok", "body": "ótimo"}
        self.assertEqual(self.client_for(self.user("curioso")).post(url, body, format="json").status_code, 403)
        type(self.sub).objects.update(status="delivered")
        self.assertEqual(self.c.post(url, body, format="json").status_code, 201)


class ChatAndLeadsTest(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.owner_a, self.a = self.shop("a")
        self.owner_b, self.b = self.shop("b")
        self.buyer = self.user("cliente")

    def create(self, user, **body):
        return self.client_for(user).post("/api/v1/sellers/me/chats/create/", body, format="json")

    def test_loja_so_chama_quem_tem_relacao_com_ela(self):
        self.assertEqual(self.create(self.owner_a, customer_id=str(self.buyer.id)).status_code, 404)
        self.assertEqual(self.create(self.owner_a, customer_id="x").status_code, 404)
        self.add(self.client_for(self.buyer), self.variant(self.a, "p", "10"))
        self.assertEqual(self.create(self.owner_a, customer_id=str(self.buyer.id)).status_code, 201)
        self.assertEqual(self.create(self.owner_b, customer_id=str(self.buyer.id)).status_code, 404)

    def test_cliente_abre_conversa_e_id_invalido_da_404(self):
        self.assertEqual(self.create(self.buyer, seller_id=str(self.a.id)).status_code, 201)
        self.assertEqual(self.create(self.buyer, seller_id=str(uuid.uuid4())).status_code, 404)
        self.assertEqual(self.create(self.buyer).status_code, 400)

    def test_leads_nao_expoem_o_email(self):
        self.add(self.client_for(self.buyer), self.variant(self.a, "p", "10"))
        leads = self.client_for(self.owner_a).get("/api/v1/sellers/me/leads/").data
        self.assertEqual(leads[0]["customer_email"], "c***@test.com")

    def test_websocket_so_para_participantes(self):
        room = ChatRoom.objects.create(customer=self.buyer, seller=self.a)
        check = ChatConsumer.__dict__["can_join"].func  # versão síncrona, na conexão do teste

        def can_join(room_id, user):
            return check(None, room_id, user)

        self.assertTrue(can_join(str(room.id), self.buyer))
        self.assertTrue(can_join(str(room.id), self.owner_a))
        self.assertFalse(can_join(str(room.id), self.owner_b))
        self.assertFalse(can_join("invalido", self.buyer))


@override_settings(MEDIA_ROOT=mkdtemp())
class HomeBannerTest(StoreTestCase):
    def titles(self, query=""):
        return {b["title"] for b in APIClient().get(f"/api/v1/catalog/banners/{query}").data["results"]}

    def test_banner_enviado_pelo_painel_ja_aparece(self):
        owner, _ = self.shop("loja", featured_rank=1)
        photo = BytesIO()
        Image.new("RGB", (40, 20)).save(photo, "PNG")
        body = {"title": "Verão", "image": SimpleUploadedFile("b.png", photo.getvalue(), "image/png")}
        created = self.client_for(owner).post("/api/v1/sellers/me/banners/", body, format="multipart")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.titles(), {"Verão"})

    def test_cada_home_mostra_so_o_que_e_dela(self):
        _, featured = self.shop("destaque", featured_rank=1)
        _, other = self.shop("outra")
        _, suspended = self.shop("suspensa", status="suspended")
        for title, seller in (("plataforma", None), ("destaque", featured), ("outra", other), ("suspensa", suspended)):
            Banner.objects.create(title=title, image="x.png", seller=seller)
        self.assertEqual(self.titles(), {"plataforma", "destaque"})
        self.assertEqual(self.titles("?seller=outra"), {"outra"})
        self.assertEqual(self.titles("?seller=suspensa"), set())
        with override_settings(STORE_MODE="single"):
            self.assertEqual(self.titles(), {"plataforma", "destaque", "outra"})
