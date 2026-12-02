"""Proteções para comandos de seed/demonstração.

Seeds nunca devem ter senha fixa no código (o repositório já foi público e
senhas de seed foram usadas para invadir contas em produção). Use:

    ensure_not_production()          # aborta fora de DEBUG
    pw = seed_password()             # SEED_PASSWORD do ambiente ou aleatória
"""
import os
import secrets

from django.conf import settings
from django.core.management.base import CommandError


def ensure_not_production():
    """Seeds só rodam em desenvolvimento (DEBUG=True), salvo ALLOW_SEED=1 explícito."""
    if settings.DEBUG or os.environ.get("ALLOW_SEED") == "1":
        return
    raise CommandError(
        "Seed bloqueado: este ambiente não está em DEBUG. "
        "Seeds criam contas de demonstração e não devem rodar em produção."
    )


def seed_password() -> str:
    """Senha das contas de demonstração: SEED_PASSWORD do ambiente ou uma aleatória."""
    return os.environ.get("SEED_PASSWORD") or secrets.token_urlsafe(12)
