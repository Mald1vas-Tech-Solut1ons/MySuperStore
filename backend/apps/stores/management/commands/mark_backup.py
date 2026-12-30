from django.core.management.base import BaseCommand

from apps.stores.models import SystemPulse


class Command(BaseCommand):
    help = "Registra que o backup terminou, para aparecer na saúde do sistema."

    def add_arguments(self, parser):
        parser.add_argument("detail", nargs="?", default="")

    def handle(self, *args, detail, **options):
        SystemPulse.beat("backup", detail)
