"""Histórico de acessos e segundo fator, iguais para senha e Google."""
from rest_framework import status
from rest_framework.response import Response

from . import totp
from .models import LoginEvent
from .tenancy import client_ip, current_store


def record_login(request, *, email, user=None, method, success, reason=""):
    LoginEvent.objects.create(
        user=user, email=(email or "").strip().lower()[:255], method=method, success=success, reason=reason,
        ip=client_ip(request), user_agent=request.META.get("HTTP_USER_AGENT", "")[:255], seller=current_store(),
    )


def second_factor_problem(request, user, method):
    """Resposta de recusa enquanto o código não vier certo; None quando pode entrar."""
    if not user.totp_enabled:
        return None
    code = request.data.get("otp")
    if not code:
        return Response(
            {"code": "otp_required", "detail": "Digite o código do seu aplicativo autenticador."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    if totp.verify(user, code):
        return None
    record_login(request, email=user.email, user=user, method=method, success=False, reason="otp_invalid")
    return Response(
        {"code": "otp_invalid", "detail": "Código incorreto ou já usado. Espere o próximo e tente de novo."},
        status=status.HTTP_401_UNAUTHORIZED,
    )
