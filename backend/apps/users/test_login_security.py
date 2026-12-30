from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from core.testing import PASSWORD, StoreTestCase


class LoginSecurityTest(StoreTestCase):
    def login(self, email, password, ip="10.0.0.1"):
        return APIClient(REMOTE_ADDR=ip).post(
            "/api/v1/auth/login/", {"email": email, "password": password}, format="json"
        ).status_code

    def test_senhas_em_sequencia_sao_bloqueadas_sem_trancar_a_dona(self):
        self.user("dona")
        codes = [self.login("dona@test.com", f"errada{i}") for i in range(12)]
        self.assertEqual((codes[0], codes[-1]), (401, 429))
        self.assertEqual(self.login("dona@test.com", PASSWORD, ip="10.0.0.2"), 200)

    def refresh(self, token):
        return APIClient().post("/api/v1/auth/token/refresh/", {"refresh": token}, format="json").status_code

    def test_trocar_a_senha_encerra_as_outras_sessoes(self):
        user = self.user("ana")
        old = RefreshToken.for_user(user)
        old.set_iat(at_time=timezone.now() - timedelta(minutes=5))
        response = self.client_for(user).post(
            "/api/v1/auth/change-password/",
            {"old_password": PASSWORD, "new_password": "Outra!Forte9", "new_password_confirm": "Outra!Forte9"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.refresh(str(old)), 401)
        self.assertEqual(self.refresh(response.data["refresh"]), 200)

    def test_conta_antiga_sem_data_de_troca_continua_logada(self):
        user = self.user("antiga")
        type(user).objects.update(password_changed_at=None)
        self.assertEqual(self.refresh(str(RefreshToken.for_user(user))), 200)

    def test_conta_desativada_nao_renova(self):
        user = self.user("bloqueada")
        token = str(RefreshToken.for_user(user))
        type(user).objects.update(is_active=False)
        self.assertEqual(self.refresh(token), 401)
