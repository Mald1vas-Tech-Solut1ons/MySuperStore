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
    """Usuário é membro (qualquer papel) de alguma loja."""
    def has_permission(self, request, view):
        from core.store_access import get_store
        return get_store(request.user) is not None


class IsApprovedSeller(BasePermission):
    """Usuário é membro (qualquer papel) de uma loja aprovada."""
    def has_permission(self, request, view):
        from core.store_access import get_store
        seller = get_store(request.user)
        return bool(seller and seller.is_approved)


def StoreRole(*roles):
    """Permissão: membro de loja aprovada com um dos papéis dados.

    Uso: permission_classes = [StoreRole("owner", "manager")]
    """
    class _StoreRole(BasePermission):
        message = "Seu papel nesta loja não permite esta ação."

        def has_permission(self, request, view):
            from core.store_access import get_store_access
            seller, role = get_store_access(request.user)
            return bool(seller and seller.is_approved and role in roles)

    _StoreRole.__name__ = "StoreRole_" + "_".join(roles)
    return _StoreRole


class StoreOwnerForWrites(BasePermission):
    """Leitura para qualquer membro; alteração só para o dono."""
    message = "Só a dona/dono da loja pode alterar estes dados."

    def has_permission(self, request, view):
        from core.store_access import get_store_access
        seller, role = get_store_access(request.user)
        if seller is None:
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return role == "owner"


class IsPlatformAdmin(BasePermission):
    """Usuário é admin da plataforma (role=admin + is_staff)."""
    def has_permission(self, request, view):
        return is_platform_admin(request.user)


class IsProductOwner(BasePermission):
    """Vendedor pode acessar somente seus próprios produtos."""
    def has_object_permission(self, request, view, obj):
        from core.store_access import get_store
        seller = get_store(request.user)
        return seller is not None and obj.seller_id == seller.pk


class IsOrderOwner(BasePermission):
    """Usuário pode acessar somente seus próprios pedidos."""
    def has_object_permission(self, request, view, obj):
        return obj.user == request.user
