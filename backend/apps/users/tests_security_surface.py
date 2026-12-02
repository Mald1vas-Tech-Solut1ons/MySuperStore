"""Superfícies sensíveis: painel Django, docs da API e seeds fora de produção."""
import importlib
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import Resolver404, clear_url_caches, resolve


def _resolve_with(**flags):
    import config.urls

    with override_settings(**flags):
        urls = importlib.reload(config.urls)
        clear_url_caches()
        return {
            p: _can_resolve(p, urls)
            for p in ("/admin/", "/painel-x/", "/api/docs/", "/api/schema/", "/api/health/")
        }


def _can_resolve(path, urlconf):
    try:
        resolve(path, urlconf=urlconf)
        return True
    except Resolver404:
        return False


class SecuritySurfaceTest(SimpleTestCase):
    def tearDown(self):
        import config.urls
        importlib.reload(config.urls)
        clear_url_caches()

    def test_producao_sem_admin_django_e_sem_docs(self):
        r = _resolve_with(DJANGO_ADMIN_ENABLED=False, API_DOCS_ENABLED=False, DEBUG=False)
        self.assertEqual(
            (r["/admin/"], r["/api/docs/"], r["/api/schema/"], r["/api/health/"]),
            (False, False, False, True),
        )

    def test_admin_em_caminho_customizado_quando_ligado(self):
        r = _resolve_with(DJANGO_ADMIN_ENABLED=True, DJANGO_ADMIN_PATH="painel-x/", API_DOCS_ENABLED=False, DEBUG=False)
        self.assertEqual((r["/admin/"], r["/painel-x/"]), (False, True))


class SeedGuardTest(TestCase):
    @override_settings(DEBUG=False)
    def test_seed_recusa_rodar_fora_de_debug(self):
        with mock.patch.dict("os.environ", {"ALLOW_SEED": ""}):
            with self.assertRaises(CommandError):
                call_command("seed_data")

    @override_settings(DEBUG=True)
    def test_seed_usa_senha_aleatoria(self):
        from django.contrib.auth import get_user_model

        with mock.patch.dict("os.environ", {"SEED_PASSWORD": ""}):
            call_command("seed_data", stdout=mock.MagicMock())
        admin = get_user_model().objects.get(email="admin@mysuperstore.com")
        self.assertFalse(admin.check_password("admin123"))
