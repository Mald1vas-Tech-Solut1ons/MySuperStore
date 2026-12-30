from datetime import timedelta

from celery import shared_task
from django.utils import timezone
from django.utils.html import escape

from apps.stores.tenancy import identity, use_store
from .models import Cart


@shared_task
def send_abandoned_cart_emails_task():
    """Lembra quem deixou peças na sacola entre 30 minutos e 24 horas atrás."""
    from apps.users.notifications import send_transactional_email

    now = timezone.now()
    carts = Cart.objects.filter(
        user__isnull=False,
        updated_at__lte=now - timedelta(minutes=30),
        updated_at__gte=now - timedelta(hours=24),
        items__isnull=False,
    ).distinct()

    sent = 0
    for cart in carts:
        with use_store(cart.store):
            items = "".join(
                f"<li>{i.quantity}x {escape(i.variant.product.name)} - R$ {i.variant.effective_price}</li>"
                for i in cart.items.select_related("variant__product")
            )
            title = "Você deixou peças na sacola"
            send_transactional_email(cart.user.email, f"{title} — {identity().name}", title, f"""
                <p>Olá, {escape(cart.user.first_name or "cliente")}!</p>
                <p>Suas escolhas continuam guardadas:</p>
                <ul>{items}</ul>
                <a href="{identity().url}/checkout" class="cta-button">Finalizar a compra</a>
            """)
        sent += 1
    return f"E-mails de carrinho abandonado enviados: {sent}"
