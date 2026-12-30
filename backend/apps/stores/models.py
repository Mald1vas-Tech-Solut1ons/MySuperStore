"""O que faz do MySuperStore uma plataforma: domínio e marca de cada loja, trilha de
auditoria, histórico de acessos e visitas da vitrine."""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


def normalize_host(value: str) -> str:
    """"https://WWW.Loja.com.br:443/x" -> "loja.com.br". O www vale como o domínio sem www."""
    host = (value or "").strip().lower()
    host = host.split("://", 1)[-1].split("/", 1)[0].split("@")[-1]
    host = host.split(":", 1)[0].rstrip(".")
    return host[4:] if host.startswith("www.") else host


def validate_host(value: str):
    labels = value.split(".")
    valid = len(value) <= 253 and all(
        0 < len(label) <= 63 and label.replace("-", "").isalnum() and label.isascii()
        and not label.startswith("-") and not label.endswith("-")
        for label in labels
    )
    if not valid or (len(labels) < 2 and value != "localhost"):
        raise ValidationError("Domínio inválido. Use o formato minhaloja.com.br.")


class StoreDomain(models.Model):
    seller = models.ForeignKey("sellers.Seller", on_delete=models.CASCADE, related_name="domains")
    host = models.CharField(max_length=253, unique=True, validators=[validate_host])
    # O principal é o que vai nos e-mails, no Google e no redirecionamento.
    is_primary = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "domínio da loja"
        verbose_name_plural = "domínios das lojas"
        ordering = ["-is_primary", "host"]
        constraints = [
            models.UniqueConstraint(fields=["seller"], condition=Q(is_primary=True), name="uniq_primary_domain"),
        ]

    def __str__(self):
        return self.host

    def save(self, *args, **kwargs):
        self.host = normalize_host(self.host)
        super().save(*args, **kwargs)


class ShippingMode(models.TextChoices):
    PLATFORM = "platform", "Padrão da plataforma"
    FLAT = "flat", "Preço fixo"
    MELHOR_ENVIO = "melhor_envio", "Melhor Envio (conta da loja)"


class StoreSettings(models.Model):
    """Tudo que muda de uma loja para outra sem mexer em código nem em variável de ambiente."""
    seller = models.OneToOneField("sellers.Seller", on_delete=models.CASCADE, related_name="settings")
    # Loja exclusiva: só aparece no próprio domínio, nunca na vitrine da plataforma.
    exclusive = models.BooleanField(default=False)
    # Só divulga os produtos: sem sacola e sem pagamento, o cliente fala com a loja.
    catalog_only = models.BooleanField(default=False)
    # Mesmo formato de frontend/src/config/brand.ts; o que faltar usa um texto neutro.
    brand = models.JSONField(default=dict, blank=True)
    # {"clay": "#A65A3A", ...}: tokens de frontend/src/config/palette.ts.
    palette = models.JSONField(default=dict, blank=True)

    shipping_mode = models.CharField(max_length=20, choices=ShippingMode.choices, default=ShippingMode.PLATFORM)
    flat_shipping_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    # Vazio = regra da plataforma.
    free_shipping_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    melhor_envio_token_encrypted = models.TextField(blank=True, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração da loja"
        verbose_name_plural = "configurações das lojas"

    def __str__(self):
        return f"Configuração de {self.seller}"


class AuditLog(models.Model):
    """Quem mudou o quê e quando. Só se acrescenta: ninguém edita nem apaga pela API."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    actor_email = models.CharField(max_length=255, blank=True)
    seller = models.ForeignKey("sellers.Seller", on_delete=models.SET_NULL, null=True, related_name="+")
    action = models.CharField(max_length=20)  # create | update | delete
    target_type = models.CharField(max_length=60)
    target_id = models.CharField(max_length=64)
    target_label = models.CharField(max_length=255, blank=True)
    changes = models.JSONField(default=dict)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "registro de auditoria"
        verbose_name_plural = "trilha de auditoria"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["seller", "-created_at"]), models.Index(fields=["target_type", "target_id"])]


class LoginEvent(models.Model):
    """Tentativa de entrar na conta. Apagada depois de LOGIN_LOG_RETENTION_DAYS."""
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    email = models.CharField(max_length=255, blank=True, db_index=True)
    method = models.CharField(max_length=20)  # password | google
    success = models.BooleanField()
    reason = models.CharField(max_length=40, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    seller = models.ForeignKey("sellers.Seller", on_delete=models.SET_NULL, null=True, related_name="+")

    class Meta:
        verbose_name = "acesso à conta"
        verbose_name_plural = "histórico de acessos"
        ordering = ["-created_at"]


class StoreEvent(models.Model):
    """Passo de um visitante na vitrine. Sem IP, nome ou e-mail: a visita é um código sorteado
    pelo navegador que morre quando a aba fecha."""
    VISIT, PRODUCT, CART, CHECKOUT = "visit", "product_view", "add_to_cart", "checkout"
    KINDS = [(VISIT, "Visita"), (PRODUCT, "Viu produto"), (CART, "Pôs na sacola"), (CHECKOUT, "Foi pagar")]

    created_at = models.DateTimeField(auto_now_add=True)
    seller = models.ForeignKey("sellers.Seller", on_delete=models.CASCADE, related_name="events")
    product = models.ForeignKey("catalog.Product", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    kind = models.CharField(max_length=20, choices=KINDS)
    visit = models.CharField(max_length=36)
    source = models.CharField(max_length=60)
    campaign = models.CharField(max_length=80, blank=True)
    device = models.CharField(max_length=10, blank=True)

    class Meta:
        verbose_name = "evento da vitrine"
        verbose_name_plural = "eventos da vitrine"
        indexes = [models.Index(fields=["seller", "kind", "created_at"])]


class SystemPulse(models.Model):
    """Último sinal de vida de uma rotina que roda fora do site (Celery, backup)."""
    name = models.CharField(max_length=40, primary_key=True)
    at = models.DateTimeField()
    detail = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "sinal de rotina"
        verbose_name_plural = "sinais das rotinas"

    @classmethod
    def beat(cls, name, detail=""):
        from django.utils import timezone
        cls.objects.update_or_create(name=name, defaults={"at": timezone.now(), "detail": detail[:200]})
