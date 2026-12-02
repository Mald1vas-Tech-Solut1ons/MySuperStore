from rest_framework.permissions import BasePermission


def is_platform_admin(user) -> bool:
    """Admin da plataforma = role "admin" E is_staff.

    role sozinho não basta: ele já foi gravável pelo cadastro público
    (escalonamento de privilégio). is_staff só é ligado por createsuperuser,
    seed_data ou bootstrap_store --admin — nunca por endpoint público.
    """
    return bool(
        user
        and getattr(user, "is_authenticated", False)
        and getattr(user, "role", None) == "admin"
        and getattr(user, "is_staff", False)
    )


class IsSeller(BasePermission):
    """Usuário tem role=seller OU admin com loja cadastrada."""
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.role == "seller" or is_platform_admin(request.user):
            return hasattr(request.user, "seller_profile")
        return False


class IsApprovedSeller(BasePermission):
    """Usuário é vendedor com status=approved no Mercado Pago."""
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        try:
            return request.user.seller_profile.is_approved
        except AttributeError:
            return False


class IsPlatformAdmin(BasePermission):
    """Usuário é admin da plataforma (role=admin + is_staff)."""
    def has_permission(self, request, view):
        return is_platform_admin(request.user)


class IsProductOwner(BasePermission):
    """Vendedor pode acessar somente seus próprios produtos."""
    def has_object_permission(self, request, view, obj):
        try:
            return obj.seller == request.user.seller_profile
        except AttributeError:
            return False


class IsOrderOwner(BasePermission):
    """Usuário pode acessar somente seus próprios pedidos."""
    def has_object_permission(self, request, view, obj):
        return obj.user == request.user
