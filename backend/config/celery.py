import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("mysuperstore")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

from celery.schedules import crontab

app.conf.beat_schedule = {
    "check-pending-pix-orders-every-5-minutes": {
        "task": "apps.orders.tasks.check_pending_pix_orders_task",
        "schedule": crontab(minute="*/5"),
    },
    "heartbeat-every-5-minutes": {
        "task": "apps.stores.tasks.heartbeat_task",
        "schedule": crontab(minute="*/5"),
    },
    "purge-old-records-daily": {
        "task": "apps.stores.tasks.purge_old_records_task",
        "schedule": crontab(hour=4, minute=10),
    },
    # Reprocessa repasses pendentes (lojistas sem split nativo) via Pix Envio.
    "settle-pending-payouts-every-30-minutes": {
        "task": "apps.payments.tasks.settle_pending_payouts_task",
        "schedule": crontab(minute="*/30"),
    },
}
