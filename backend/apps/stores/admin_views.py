"""Super admin: abre e configura lojas, vê auditoria, acessos e saúde do sistema."""
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.orders.models import OrderStatus, SubOrder
from apps.payments.models import Payment, PaymentStatus, Payout, PayoutStatus
from apps.sellers.models import Seller, SellerStatus, StoreCategory
from core.permissions import IsPlatformAdmin

from .models import AuditLog, LoginEvent, StoreDomain, StoreSettings, SystemPulse, normalize_host, validate_host
from .panel_views import StoreSettingsSerializer
from .reports import PAID, _since
from .tenancy import use_store

User = get_user_model()


def _host(value):
    from django.core.exceptions import ValidationError
    host = normalize_host(value)
    try:
        validate_host(host)
    except ValidationError as exc:
        raise serializers.ValidationError(exc.messages)
    return host


# -- Lojas ---------------------------------------------------------------------

class AdminStoreSerializer(serializers.ModelSerializer):
    owner_email = serializers.EmailField(source="user.email", read_only=True)
    exclusive = serializers.SerializerMethodField()
    domains = serializers.SerializerMethodField()
    products_count = serializers.IntegerField(read_only=True)
    sales_30d = serializers.SerializerMethodField()

    class Meta:
        model = Seller
        fields = [
            "id", "store_name", "slug", "status", "main_category", "owner_email", "commission_rate",
            "receives_in_master", "exclusive", "domains", "products_count", "sales_30d", "created_at",
        ]
        read_only_fields = ["id", "slug", "created_at"]

    def get_exclusive(self, obj):
        conf = getattr(obj, "settings", None)
        return bool(conf and conf.exclusive)

    def get_domains(self, obj):
        return [{"id": d.pk, "host": d.host, "is_primary": d.is_primary} for d in obj.domains.all()]

    def get_sales_30d(self, obj):
        return self.context.get("sales", {}).get(obj.pk) or 0

    def validate_commission_rate(self, value):
        if not 0 <= value < 1:
            raise serializers.ValidationError("Use uma fração: 0.12 para 12%.")
        return value


class NewStoreSerializer(serializers.Serializer):
    store_name = serializers.CharField(max_length=150)
    owner_email = serializers.EmailField()
    owner_first_name = serializers.CharField(max_length=100)
    owner_last_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    main_category = serializers.ChoiceField(choices=StoreCategory.choices, default=StoreCategory.OUTROS)
    domain = serializers.CharField(required=False, allow_blank=True)
    whatsapp = serializers.CharField(required=False, allow_blank=True)
    commission_rate = serializers.DecimalField(
        max_digits=5, decimal_places=4, min_value=0, max_value=1, required=False
    )
    catalog_only = serializers.BooleanField(default=False)

    def validate_store_name(self, value):
        if Seller.objects.filter(store_name__iexact=value).exists():
            raise serializers.ValidationError("Já existe uma loja com este nome.")
        return value

    def validate_owner_email(self, value):
        if Seller.objects.filter(user__email__iexact=value).exists():
            raise serializers.ValidationError("Esta pessoa já é dona de uma loja. Use outro e-mail.")
        return value

    def validate_domain(self, value):
        if not value:
            return ""
        host = _host(value)
        if StoreDomain.objects.filter(host=host).exists():
            raise serializers.ValidationError("Este domínio já é de outra loja.")
        return host

    def validate(self, data):
        from .branding import clean_brand
        brand = {"name": data["store_name"], "fullName": data["store_name"]}
        if data.get("whatsapp"):
            brand["whatsapp"] = data["whatsapp"]
        data["brand"] = clean_brand(brand)
        return data

    @transaction.atomic
    def create(self, data):
        owner = User.objects.filter(email__iexact=data["owner_email"]).first()
        self.owner_is_new = owner is None
        if owner is None:
            owner = User.objects.create_user(
                email=data["owner_email"].lower(), password=None, first_name=data["owner_first_name"],
                last_name=data.get("owner_last_name", ""), role="seller",
            )
            # Quem cadastrou foi o admin; a senha é criada pelo link que vai para o e-mail.
            owner.is_active = True
            owner.email_verified_at = timezone.now()
            owner.save(update_fields=["is_active", "email_verified_at"])
        elif owner.role == "customer":
            owner.role = "seller"
            owner.save(update_fields=["role"])

        base = slugify(data["store_name"])[:150] or "loja"
        slug, n = base, 2
        while Seller.objects.filter(slug=slug).exists():
            slug, n = f"{base}-{n}", n + 1
        extra = {"commission_rate": data["commission_rate"]} if "commission_rate" in data else {}
        store = Seller.objects.create(
            user=owner, store_name=data["store_name"], slug=slug, main_category=data["main_category"],
            status=SellerStatus.APPROVED, **extra,
        )
        StoreSettings.objects.create(
            seller=store, exclusive=True, catalog_only=data["catalog_only"], brand=data["brand"],
        )
        if data.get("domain"):
            StoreDomain.objects.create(seller=store, host=data["domain"], is_primary=True)
        return store


class AdminStoreViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    """/api/v1/admin/stores/ — todas as lojas; POST abre uma loja exclusiva pronta para configurar."""
    permission_classes = [IsPlatformAdmin]
    serializer_class = AdminStoreSerializer
    search_fields = ["store_name", "user__email", "domains__host"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return (
            Seller.objects.select_related("user", "settings").prefetch_related("domains")
            .annotate(products_count=Count("products", distinct=True)).order_by("store_name")
        )

    def get_serializer_context(self):
        rows = SubOrder.objects.filter(status__in=PAID, created_at__gte=_since(30)).values("seller").annotate(v=Sum("subtotal"))
        return {**super().get_serializer_context(), "sales": {r["seller"]: r["v"] for r in rows}}

    def create(self, request):
        serializer = NewStoreSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        store = serializer.save()
        sent = None
        if serializer.owner_is_new:
            from apps.users.password_reset import send_password_reset_email
            with use_store(None):  # o domínio novo pode ainda não estar no ar
                sent = send_password_reset_email(store.user)
        body = self.get_serializer(self.get_queryset().get(pk=store.pk)).data
        return Response({**body, "invite_sent": sent}, status=status.HTTP_201_CREATED)


class AdminStoreSettingsView(APIView):
    """/api/v1/admin/stores/<id>/settings/ — mesma tela da loja, mais o que só a plataforma decide."""
    permission_classes = [IsPlatformAdmin]

    def _get(self, pk):
        from django.shortcuts import get_object_or_404
        return StoreSettings.objects.get_or_create(seller=get_object_or_404(Seller, pk=pk))[0]

    def get(self, request, pk):
        return Response(StoreSettingsSerializer(self._get(pk)).data)

    def patch(self, request, pk):
        serializer = StoreSettingsSerializer(self._get(pk), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        exclusive = request.data.get("exclusive")
        serializer.save(**({"exclusive": exclusive} if isinstance(exclusive, bool) else {}))
        return Response(serializer.data)


class AdminDomainSerializer(serializers.ModelSerializer):
    host = serializers.CharField(max_length=300)
    store_name = serializers.CharField(source="seller.store_name", read_only=True)

    class Meta:
        model = StoreDomain
        fields = ["id", "seller", "store_name", "host", "is_primary", "created_at"]
        read_only_fields = ["id", "created_at"]
        validators = []  # marcar um domínio como principal desmarca o anterior (ver save)

    def validate_host(self, value):
        host = _host(value)
        same = StoreDomain.objects.filter(host=host)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError("Este domínio já está cadastrado.")
        return host

    @transaction.atomic
    def save(self, **kwargs):
        seller = self.validated_data.get("seller") or self.instance.seller
        others = StoreDomain.objects.filter(seller=seller)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if self.validated_data.get("is_primary"):
            others.update(is_primary=False)
        elif self.instance is None and not others.exists():
            kwargs["is_primary"] = True  # o primeiro domínio já nasce principal
        return super().save(**kwargs)


class AdminDomainViewSet(viewsets.ModelViewSet):
    """/api/v1/admin/domains/"""
    permission_classes = [IsPlatformAdmin]
    serializer_class = AdminDomainSerializer
    queryset = StoreDomain.objects.select_related("seller")
    filterset_fields = ["seller"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]


# -- Auditoria e acessos -------------------------------------------------------

class AuditLogSerializer(serializers.ModelSerializer):
    store_name = serializers.CharField(source="seller.store_name", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = ["id", "created_at", "actor_email", "store_name", "action", "target_type", "target_label", "changes", "ip"]


class AdminAuditViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/v1/admin/audit/?seller=&action=&target_type=&search= — só leitura, sempre."""
    permission_classes = [IsPlatformAdmin]
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.select_related("seller")
    filterset_fields = ["seller", "action", "target_type"]
    search_fields = ["actor_email", "target_label"]


class LoginEventSerializer(serializers.ModelSerializer):
    store_name = serializers.CharField(source="seller.store_name", read_only=True, default=None)

    class Meta:
        model = LoginEvent
        fields = ["id", "created_at", "email", "method", "success", "reason", "ip", "user_agent", "store_name"]


class AdminLoginViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/v1/admin/logins/?success=false&search="""
    permission_classes = [IsPlatformAdmin]
    serializer_class = LoginEventSerializer
    queryset = LoginEvent.objects.select_related("seller")
    filterset_fields = ["success", "method"]
    search_fields = ["email", "ip"]


# -- Saúde ---------------------------------------------------------------------

def _check(name, state, detail):
    return {"name": name, "state": state, "detail": detail}


def _pulse(name, label, limit, missing):
    pulse = SystemPulse.objects.filter(name=name).first()
    if pulse is None:
        return _check(label, "unknown", missing)
    late = timezone.now() - pulse.at > limit
    when = timezone.localtime(pulse.at).strftime("%d/%m às %H:%M")
    return _check(label, "error" if late else "ok", f"Último sinal em {when}." + (f" {pulse.detail}" if pulse.detail else ""))


class AdminHealthView(APIView):
    """GET /api/v1/admin/health/ — cada linha é uma verificação feita agora, nunca um valor fixo."""
    permission_classes = [IsPlatformAdmin]

    def get(self, request):
        return Response({"checked_at": timezone.now(), "checks": [
            self._database(), self._redis(),
            _pulse("celery", "Tarefas automáticas", timedelta(minutes=15), "O Celery ainda não deu sinal neste servidor."),
            _pulse("backup", "Backup do banco", timedelta(hours=36), "Nenhum backup registrado ainda."),
            self._payments(), self._payouts(), self._logins(), *self._integrations(),
        ]})

    def _database(self):
        start = time.perf_counter()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        ms = (time.perf_counter() - start) * 1000
        return _check("Banco de dados", "ok" if ms < 500 else "warning", f"Respondeu em {ms:.0f} ms.")

    def _redis(self):
        import redis
        try:
            redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=2, socket_timeout=2).ping()
        except Exception:  # noqa: BLE001 — qualquer falha aqui é o que a tela precisa mostrar
            return _check("Fila de tarefas (Redis)", "error", "Não respondeu.")
        return _check("Fila de tarefas (Redis)", "ok", "Respondeu.")

    def _payments(self):
        old = Payment.objects.filter(
            status=PaymentStatus.PENDING, created_at__lt=timezone.now() - timedelta(hours=24),
            order__status=OrderStatus.PENDING,
        ).count()
        return _check(
            "Pagamentos parados", "warning" if old else "ok",
            f"{old} aguardando há mais de 24 horas." if old else "Nenhum pagamento esperando há mais de 24 horas.",
        )

    def _payouts(self):
        failed = Payout.objects.filter(status=PayoutStatus.FAILED).count()
        return _check("Repasses às lojas", "error" if failed else "ok", f"{failed} com falha." if failed else "Nenhum com falha.")

    def _logins(self):
        day = LoginEvent.objects.filter(created_at__gte=timezone.now() - timedelta(hours=24)).aggregate(
            bad=Count("id", filter=Q(success=False)), good=Count("id", filter=Q(success=True))
        )
        many = day["bad"] >= 50 and day["bad"] > day["good"]
        return _check("Acessos nas últimas 24 horas", "warning" if many else "ok", f"{day['good']} entradas e {day['bad']} tentativas recusadas.")

    def _integrations(self):
        """Só diz se está configurada: testar de verdade geraria cobrança ou envio."""
        rows = [
            ("Pix (Efí)", settings.EFI_PIX_CLIENT_ID and settings.EFI_PIX_CERT_PATH and settings.EFI_PIX_KEY),
            ("Cartão (Efí)", settings.EFI_COBRANCAS_CLIENT_ID and settings.EFI_ACCOUNT_IDENTIFIER),
            ("Melhor Envio da plataforma", settings.MELHOR_ENVIO_TOKEN or settings.SHIPPING_MODE == "flat"),
            ("Envio de e-mails", settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD),
        ]
        return [
            _check(name, "ok" if on else "warning", "Configurado." if on else "Falta configurar no servidor.")
            for name, on in rows
        ]
