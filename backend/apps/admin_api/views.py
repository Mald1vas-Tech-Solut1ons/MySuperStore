from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db.models import Count, F, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from datetime import timedelta
from django.core.mail import send_mail
from django.conf import settings

from core.permissions import IsPlatformAdmin
from apps.orders.models import Coupon, OrderStatus
from apps.payments.models import Payment, PaymentStatus
from apps.sellers.models import Seller
from apps.users.models import User
from apps.catalog.models import Banner
from .serializers import AdminCouponSerializer, AdminSellerListSerializer, AdminBannerSerializer

class AdminDashboardView(viewsets.ViewSet):
    permission_classes = [IsPlatformAdmin]

    @action(detail=False, methods=["get"], url_path="metrics")
    def metrics(self, request):
        now = timezone.now()
        thirty_days_ago = now - timedelta(days=30)
        sixty_days_ago = now - timedelta(days=60)

        # Venda confirmada = pagamento aprovado e pedido não estornado, líquida de estorno parcial.
        paid = Payment.objects.filter(status=PaymentStatus.APPROVED, paid_at__isnull=False).exclude(
            order__status__in=[OrderStatus.CANCELLED, OrderStatus.REFUNDED]
        )

        def net(qs):
            total = qs.aggregate(v=Sum(F("amount") - F("refunded_amount")))["v"]
            return total or 0

        current = net(paid.filter(paid_at__gte=thirty_days_ago))
        past = net(paid.filter(paid_at__gte=sixty_days_ago, paid_at__lt=thirty_days_ago))
        change = float((current - past) / past * 100) if past else None

        customers = User.objects.filter(role="customer")
        new_customers = customers.filter(date_joined__gte=thirty_days_ago).count()
        pending_approvals = Seller.objects.filter(status="pending").count()

        return Response({
            "revenue": {
                "value": float(current),
                "change": f"{change:+.1f}%" if change is not None else None,
                "is_positive": change is None or change >= 0,
            },
            "active_sellers": {"value": Seller.objects.filter(status="approved").count()},
            "pending_approvals": {"value": pending_approvals, "is_positive": pending_approvals == 0},
            "customers": {"value": customers.count(), "new_30d": new_customers},
            "monthly": self._monthly(paid, customers, now),
        })

    @staticmethod
    def _monthly(paid, customers, now):
        """Últimos 6 meses com o que aconteceu de verdade (mês sem venda aparece como zero)."""
        first = timezone.localtime(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        months = []
        for back in range(5, -1, -1):
            year, month = divmod(first.year * 12 + first.month - 1 - back, 12)
            months.append((year, month + 1))
        start = first.replace(year=months[0][0], month=months[0][1])

        def by_month(qs, field, value):
            rows = qs.filter(**{f"{field}__gte": start}).annotate(m=TruncMonth(field)).values("m").annotate(v=value)
            return {(r["m"].year, r["m"].month): r["v"] or 0 for r in rows.order_by()}

        revenue = by_month(paid, "paid_at", Sum(F("amount") - F("refunded_amount")))
        signups = by_month(customers, "date_joined", Count("id"))
        return [
            {"month": f"{y}-{m:02d}", "revenue": float(revenue.get((y, m), 0)), "new_customers": signups.get((y, m), 0)}
            for y, m in months
        ]

class AdminSellerViewSet(viewsets.ModelViewSet):
    permission_classes = [IsPlatformAdmin]
    queryset = Seller.objects.all().select_related("user").order_by("-created_at")
    serializer_class = AdminSellerListSerializer

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        seller = self.get_object()
        seller.status = "approved"
        seller.save()
        
        send_mail(
            subject="Parabéns! Sua loja foi aprovada no MySuperStore",
            message=f"Olá {seller.user.email},\n\nSua loja '{seller.store_name}' foi aprovada! Você já pode acessar seu painel e configurar seus dados bancários para começar a vender.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[seller.user.email],
            fail_silently=True,
        )
        
        return Response({"detail": "Lojista aprovado com sucesso.", "status": seller.status})

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        seller = self.get_object()
        reason = request.data.get("reason", "Sua solicitação não atende aos nossos critérios de qualidade no momento.")
        seller.status = "rejected"
        seller.save()
        
        send_mail(
            subject="Atualização sobre sua solicitação no MySuperStore",
            message=f"Olá {seller.user.email},\n\nInfelizmente sua loja '{seller.store_name}' não foi aprovada.\n\nMotivo:\n{reason}",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[seller.user.email],
            fail_silently=True,
        )
        
        return Response({"detail": "Lojista rejeitado.", "status": seller.status})

    @action(detail=True, methods=["post"], url_path="suspend")
    def suspend(self, request, pk=None):
        seller = self.get_object()
        reason = request.data.get("reason", "Violação dos Termos de Serviço.")
        seller.status = "suspended"
        seller.save()
        
        send_mail(
            subject="Aviso: Sua loja foi suspensa no MySuperStore",
            message=f"Olá {seller.user.email},\n\nSua loja '{seller.store_name}' foi suspensa pela nossa equipe.\n\nMotivo:\n{reason}\n\nEntre em contato com o suporte para mais informações.",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[seller.user.email],
            fail_silently=True,
        )
        
        return Response({"detail": "Lojista suspenso.", "status": seller.status})

class AdminCouponViewSet(viewsets.ModelViewSet):
    permission_classes = [IsPlatformAdmin]
    queryset = Coupon.objects.all().select_related("seller").order_by("-valid_from")
    serializer_class = AdminCouponSerializer

    def perform_create(self, serializer):
        serializer.save()

class AdminBannerViewSet(viewsets.ModelViewSet):
    permission_classes = [IsPlatformAdmin]
    queryset = Banner.objects.all().order_by("order", "-created_at")
    serializer_class = AdminBannerSerializer

    def perform_create(self, serializer):
        serializer.save()

class AdminBroadcastNotificationView(APIView):
    """
    POST /api/v1/admin-api/broadcast/
    Dispara notificações Web Push e in-app para todos os usuários ativos.
    """
    permission_classes = [IsPlatformAdmin]

    def post(self, request):
        title = request.data.get("title")
        message = request.data.get("message")
        url = request.data.get("url", "/")

        if not title or not message:
            return Response(
                {"detail": "Os campos 'title' e 'message' são obrigatórios."},
                status=status.HTTP_400_BAD_REQUEST
            )

        from .tasks import broadcast_notification_task
        broadcast_notification_task.delay(title, message, url)

        return Response({
            "detail": "Broadcast de notificações enfileirado com sucesso. Elas serão entregues em background."
        }, status=status.HTTP_202_ACCEPTED)
