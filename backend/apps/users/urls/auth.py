from django.urls import path

from apps.users.views.auth_views import (
    PasswordResetConfirmView,
    PasswordResetRequestView,
    ChangePasswordView,
    LoginView,
    LogoutView,
    RefreshView,
    RegisterView,
    GoogleLoginView,
    VerifyEmailView,
    ResendVerificationView,
)
from apps.stores.two_factor_views import TwoFactorView

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("2fa/", TwoFactorView.as_view(), name="auth-2fa"),
    path("google/", GoogleLoginView.as_view(), name="auth-google"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("token/refresh/", RefreshView.as_view(), name="auth-token-refresh"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("password-reset/", PasswordResetRequestView.as_view(), name="auth-password-reset"),
    path("password-reset/confirm/", PasswordResetConfirmView.as_view(), name="auth-password-reset-confirm"),
    path("verify-email/", VerifyEmailView.as_view(), name="auth-verify-email"),
    path("resend-verification/", ResendVerificationView.as_view(), name="auth-resend-verification"),
]
