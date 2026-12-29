from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from . import totp
from .crypto import encrypt


class CodeThrottle(UserRateThrottle):
    scope = "two_factor"
    rate = "10/min"


class TwoFactorView(APIView):
    """/api/v1/auth/2fa/ — GET situação, POST gera a chave, PUT {code} ativa, DELETE {code} desliga."""
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [CodeThrottle]

    def get(self, request):
        return Response({"enabled": request.user.totp_enabled})

    def post(self, request):
        user = request.user
        if user.totp_enabled:
            return Response({"detail": "A verificação em duas etapas já está ligada."}, status=400)
        secret = totp.new_secret()
        user.totp_secret_encrypted = encrypt(secret)
        user.save(update_fields=["totp_secret_encrypted"])
        url = totp.otpauth_url(secret, user.email)
        return Response({"secret": secret, "qr_code": _qr(url)})

    def put(self, request):
        return self._switch(request, True, "Verificação em duas etapas ligada.")

    def delete(self, request):
        return self._switch(request, False, "Verificação em duas etapas desligada.")

    def _switch(self, request, enabled, message):
        user = request.user
        if user.totp_enabled == enabled:
            return Response({"enabled": enabled, "detail": message})
        if not totp.verify(user, request.data.get("code")):
            return Response({"detail": "Código incorreto. Confira o aplicativo e tente de novo."}, status=400)
        user.totp_enabled = enabled
        if not enabled:
            user.totp_secret_encrypted = ""
        user.save(update_fields=["totp_enabled", "totp_secret_encrypted"])
        return Response({"enabled": enabled, "detail": message})


def _qr(text):
    import base64
    import io

    import qrcode

    buffer = io.BytesIO()
    qrcode.make(text, box_size=6, border=2).save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
