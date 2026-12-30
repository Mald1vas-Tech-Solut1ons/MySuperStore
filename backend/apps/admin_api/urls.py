from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import AdminDashboardView, AdminSellerViewSet, AdminCouponViewSet, AdminBannerViewSet, AdminBroadcastNotificationView

from apps.stores.admin_views import (
    AdminAuditViewSet, AdminDomainViewSet, AdminHealthView, AdminLoginViewSet, AdminStoreSettingsView, AdminStoreViewSet,
)

router = DefaultRouter()
router.register("stores", AdminStoreViewSet, basename="admin_stores")
router.register("domains", AdminDomainViewSet, basename="admin_domains")
router.register("audit", AdminAuditViewSet, basename="admin_audit")
router.register("logins", AdminLoginViewSet, basename="admin_logins")
router.register("dashboard", AdminDashboardView, basename="admin_dashboard")
router.register("sellers", AdminSellerViewSet, basename="admin_sellers")
router.register("coupons", AdminCouponViewSet, basename="admin_coupons")
router.register("banners", AdminBannerViewSet, basename="admin_banners")

urlpatterns = [
    path("health/", AdminHealthView.as_view(), name="admin_health"),
    path("stores/<uuid:pk>/settings/", AdminStoreSettingsView.as_view(), name="admin_store_settings"),
    path("", include(router.urls)),
    path("broadcast/", AdminBroadcastNotificationView.as_view(), name="admin_broadcast"),
]
