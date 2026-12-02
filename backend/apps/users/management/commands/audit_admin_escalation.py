"""Resposta a incidente: contas "admin" criadas pelo cadastro público.

Admin legítimo sempre tem is_staff=True (createsuperuser, seed_data,
bootstrap_store --admin). Conta com role="admin" e is_staff=False só nasce
pelo furo do /auth/register/ ou /auth/google/.

  python manage.py audit_admin_escalation            # só relatório
  python manage.py audit_admin_escalation --fix      # rebaixa, desativa e revoga tokens
  python manage.py audit_admin_escalation --since 2026-11-01
"""
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone


class Command(BaseCommand):
    help = "Lista/neutraliza contas admin indevidas e mostra cupons/lojas alterados no período."

    def add_arguments(self, parser):
        parser.add_argument("--fix", action="store_true", help="Rebaixa para customer, desativa e revoga tokens.")
        parser.add_argument("--since", help="Data ISO (AAAA-MM-DD) para o relatório de cupons/lojas. Padrão: 60 dias.")

    def handle(self, *args, **opts):
        User = get_user_model()
        since = (
            timezone.make_aware(datetime.fromisoformat(opts["since"]))
            if opts.get("since") else timezone.now() - timedelta(days=60)
        )

        admins = User.objects.filter(role="admin").order_by("date_joined")
        self.stdout.write(self.style.MIGRATE_HEADING("== Contas com role=admin =="))
        for u in admins:
            tag = "LEGÍTIMA (is_staff)" if u.is_staff else "SUSPEITA"
            self.stdout.write(
                f"  [{tag}] id={u.pk} {u.email} criada={u.date_joined:%Y-%m-%d %H:%M} "
                f"ativa={u.is_active} último_login={u.last_login}"
            )

        suspects = list(admins.filter(is_staff=False))
        self.stdout.write(f"\n  {len(suspects)} conta(s) suspeita(s).")

        self._report_coupons(since)
        self._report_sellers(since)

        if not opts["fix"]:
            if suspects:
                self.stdout.write(self.style.WARNING("\nRode de novo com --fix para neutralizar as suspeitas."))
            return

        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

        with transaction.atomic():
            for u in suspects:
                u.role = "customer"
                u.is_active = False
                u.save(update_fields=["role", "is_active"])
                n = 0
                for tok in OutstandingToken.objects.filter(user=u):
                    _, created = BlacklistedToken.objects.get_or_create(token=tok)
                    n += int(created)
                self.stdout.write(self.style.SUCCESS(f"  neutralizada: {u.email} ({n} refresh token(s) revogados)"))

    def _report_coupons(self, since):
        from apps.orders.models import Coupon

        self.stdout.write(self.style.MIGRATE_HEADING("\n== Cupons da plataforma (sem loja) válidos desde o período =="))
        qs = Coupon.objects.filter(seller__isnull=True, valid_to__gte=since).order_by("-valid_from")
        for c in qs:
            self.stdout.write(
                f"  {c.code} pct={c.discount_percentage} valor={c.discount_amount} ativo={c.active} "
                f"usos={c.current_uses}/{c.max_uses} de={c.valid_from:%Y-%m-%d} até={c.valid_to:%Y-%m-%d} id={c.pk}"
            )
        if not qs.exists():
            self.stdout.write("  (nenhum)")

    def _report_sellers(self, since):
        from apps.sellers.models import Seller

        self.stdout.write(self.style.MIGRATE_HEADING("\n== Lojas alteradas no período (status) =="))
        qs = Seller.objects.filter(updated_at__gte=since).select_related("user").order_by("-updated_at")
        for s in qs:
            self.stdout.write(
                f"  {s.store_name} status={s.status} dono={s.user.email} "
                f"criada={s.created_at:%Y-%m-%d} alterada={s.updated_at:%Y-%m-%d %H:%M}"
            )
        if not qs.exists():
            self.stdout.write("  (nenhuma)")
