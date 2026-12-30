"""Domínio cadastrado para uma loja já pode chamar a API, sem editar o servidor."""
from corsheaders.signals import check_request_enabled
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import StoreDomain
from .tenancy import forget_host, store_id_for_host


@receiver(check_request_enabled, dispatch_uid="store-domain-cors")
def allow_store_domains(sender, request, **kwargs):
    origin = request.headers.get("Origin", "")
    return origin.startswith("https://") and store_id_for_host(origin) is not None


@receiver(pre_save, sender=StoreDomain, dispatch_uid="store-domain-renamed")
def forget_old_host(sender, instance, **kwargs):
    old = StoreDomain.objects.filter(pk=instance.pk).values_list("host", flat=True).first() if instance.pk else None
    if old:
        forget_host(old)


@receiver([post_save, post_delete], sender=StoreDomain, dispatch_uid="store-domain-changed")
def forget_host_cache(sender, instance, **kwargs):
    forget_host(instance.host)
