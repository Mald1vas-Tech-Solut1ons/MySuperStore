"""Regressão: cadastro público / login Google não podem criar admin da plataforma."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

User = get_user_model()

ADMIN_URL = "/api/v1/admin/dashboard/metrics/"


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class RegisterRoleEscalationTest(TestCase):
    def setUp(self):
        cache.clear()
        self.c = APIClient()

    def _payload(self, **extra):
        data = {
            "email": "atacante@test.com", "person_type": "PF", "cpf_cnpj": "52998224725",
            "first_name": "X", "last_name": "Y", "phone": "11988887777",
            "password": "SenhaForte!2026x", "password_confirm": "SenhaForte!2026x",
        }
        data.update(extra)
        return data

    def test_role_admin_no_cadastro_e_ignorado(self):
        r = self.c.post("/api/v1/auth/register/",
                        self._payload(role="admin", is_staff=True, is_superuser=True), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["user"]["role"], "customer")
        u = User.objects.get(email="atacante@test.com")
        self.assertEqual((u.role, u.is_staff, u.is_superuser), ("customer", False, False))

        self.c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.assertEqual(self.c.get(ADMIN_URL).status_code, 403)

    def test_role_seller_no_cadastro_tambem_vira_customer(self):
        r = self.c.post("/api/v1/auth/register/", self._payload(role="seller"), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(User.objects.get(email="atacante@test.com").role, "customer")


class PlatformAdminPermissionTest(TestCase):
    """role=admin sem is_staff (contas criadas pelo furo) não acessa o painel admin."""

    def _get(self, user):
        c = APIClient()
        c.force_authenticate(user)
        return c.get(ADMIN_URL).status_code

    def test_role_admin_sem_staff_e_barrado(self):
        u = User.objects.create(email="falso@test.com", role="admin", is_active=True)
        self.assertEqual(self._get(u), 403)

    def test_admin_legitimo_passa(self):
        u = User.objects.create(email="dono@test.com", role="admin", is_staff=True, is_active=True)
        self.assertEqual(self._get(u), 200)


@override_settings(GOOGLE_CLIENT_ID="cid")
class GoogleLoginRoleTest(TestCase):
    @mock.patch("apps.users.views.auth_views.id_token.verify_oauth2_token",
                return_value={"email": "g@test.com", "email_verified": True, "given_name": "G", "family_name": "H"})
    def test_google_ignora_role_admin(self, _verify):
        r = APIClient().post("/api/v1/auth/google/", {"token": "t", "role": "admin"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        u = User.objects.get(email="g@test.com")
        self.assertEqual((u.role, u.is_staff), ("customer", False))
