from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from .models import AuditLog, LoginEvent, StoreEvent, SystemPulse


@shared_task
def heartbeat_task():
    """Prova que o Celery está de pé: o painel de saúde olha a hora deste sinal."""
    SystemPulse.beat("celery")


@shared_task
def purge_old_records_task():
    now = timezone.now()
    removed = {
        model.__name__: model.objects.filter(created_at__lt=now - timedelta(days=days)).delete()[0]
        for model, days in (
            (LoginEvent, settings.LOGIN_LOG_RETENTION_DAYS),
            (AuditLog, settings.AUDIT_LOG_RETENTION_DAYS),
            (StoreEvent, settings.STORE_EVENT_RETENTION_DAYS),
        )
    }
    SystemPulse.beat("purge", str(removed))
    return removed
