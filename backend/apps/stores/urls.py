from django.urls import path

from .storefront_views import StorefrontConfigView, StorefrontEventView, StorefrontSitemapView

urlpatterns = [
    path("config/", StorefrontConfigView.as_view(), name="storefront-config"),
    path("event/", StorefrontEventView.as_view(), name="storefront-event"),
    path("sitemap/", StorefrontSitemapView.as_view(), name="storefront-sitemap"),
]
