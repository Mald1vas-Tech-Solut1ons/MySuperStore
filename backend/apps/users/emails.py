"""
Verificação de e-mail de conta.

Usa tokens assinados (django.core.signing) — sem campo extra no banco. O token
carrega o id do usuário e expira em VERIFY_MAX_AGE. A confirmação marca
`email_verified_at`, que é o gate para o usuário abrir uma loja.
"""
import logging

from django.conf import settings

from django.utils.html import escape

from apps.stores.tenancy import identity
from django.core import signing
from django.core.mail import EmailMultiAlternatives

logger = logging.getLogger(__name__)

VERIFY_SALT = "mss-email-verify"
VERIFY_MAX_AGE = 60 * 60 * 48  # 48 horas


def generate_verification_token(user) -> str:
    return signing.dumps({"uid": str(user.pk)}, salt=VERIFY_SALT)


def verify_token(token: str) -> str:
    """
    Retorna o uid do usuário se o token for válido.
    Levanta signing.SignatureExpired ou signing.BadSignature caso contrário.
    """
    data = signing.loads(token, salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)
    return data["uid"]


def send_verification_email(user) -> bool:
    """Envia o e-mail com o link de confirmação. Retorna True se enviou."""
    token = generate_verification_token(user)
    link = f"{identity().url}/verificar-email?token={token}"
    first_name = (getattr(user, "first_name", "") or "").strip() or "cliente"
    name = identity().name

    subject = f"Confirme seu e-mail — {name}"
    text_body = (
        f"Olá, {first_name}!\n\n"
        f"Confirme seu e-mail pelo link abaixo (válido por 48 horas):\n\n{link}\n\n"
        "Se você não criou esta conta, ignore esta mensagem.\n\n"
        f"{name}"
    )
    from .notifications import get_base_html_template
    html_body = get_base_html_template("Confirme seu e-mail", f"""
        <p>Olá, {escape(first_name)}!</p>
        <p>Falta só confirmar que este e-mail é seu. O link vale por 48 horas.</p>
        <p style="margin:24px 0;"><a href="{link}" class="cta-button">Confirmar e-mail</a></p>
        <p style="font-size:13px; color:#6B625A;">Se o botão não funcionar, copie este link:<br>{link}</p>
        <p style="font-size:13px; color:#6B625A;">Se você não criou esta conta, ignore esta mensagem.</p>
    """)

    try:
        from_email = settings.DEFAULT_FROM_EMAIL or None
        msg = EmailMultiAlternatives(subject, text_body, from_email, [user.email])
        msg.attach_alternative(html_body, "text/html")
        msg.send(fail_silently=False)
        return True
    except Exception as exc:  # noqa: BLE001
        logger.error("Falha ao enviar e-mail de verificação para %s: %s", user.email, exc)
        return False
