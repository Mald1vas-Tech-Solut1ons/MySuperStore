"""Qual loja o usuário opera no painel do lojista, e com qual papel.

Uma loja pode ter vários membros (SellerMember), cada um com login próprio:
  owner   — tudo, inclusive dados da loja, recebimento e equipe
  manager — produtos, pedidos, devoluções, banners, cupons, chats, relatórios
  editor  — produtos e banners

Todo código do painel deve resolver a loja por aqui, nunca por
`request.user.seller_profile` (que só enxerga o dono original).
"""
from __future__ import annotations

OWNER, MANAGER, EDITOR = "owner", "manager", "editor"
ALL_ROLES = (OWNER, MANAGER, EDITOR)
MANAGE_ROLES = (OWNER, MANAGER)

_CACHE_ATTR = "_store_access_cache"


def _requested_store():
    from apps.stores.tenancy import current_request, current_store

    request = current_request()
    if request is None:
        return None, None
    store = current_store()
    return request.headers.get("X-Store-Id", "").strip().lower() or None, store.pk if store else None


def _resolve(user):
    from apps.sellers.models import SellerMember, SellerStatus

    membership = (
        SellerMember.objects.filter(user=user)
        .select_related("seller__settings")
        .order_by("created_at")
    )
    # Quem cuida de mais de uma loja escolhe qual abrir (X-Store-Id); sem escolha, vale a do
    # domínio em que está. As duas só desempatam entre lojas de que a pessoa já é membro.
    chosen, here = _requested_store()
    best = None
    for m in membership:
        # Depois: loja aprovada e papel mais forte.
        key = (
            str(m.seller_id) == chosen, m.seller_id == here,
            m.seller.status == SellerStatus.APPROVED, -ALL_ROLES.index(m.role),
        )
        if best is None or key > best[0]:
            best = (key, m.seller, m.role)
    if best:
        return best[1], best[2]

    # Compatibilidade: dono sem registro de membro (antes da migração de dados).
    seller = getattr(user, "seller_profile", None)
    if seller is not None:
        return seller, OWNER
    return None, None


def get_store_access(user):
    """(seller, role) da loja que o usuário opera, ou (None, None)."""
    if not user or not getattr(user, "is_authenticated", False):
        return None, None
    cached = getattr(user, _CACHE_ATTR, None)
    if cached is None:
        try:
            cached = _resolve(user)
        except Exception:  # tabela ausente em migração parcial
            seller = getattr(user, "seller_profile", None)
            cached = (seller, OWNER if seller else None)
        setattr(user, _CACHE_ATTR, cached)
    return cached


def get_store(user):
    return get_store_access(user)[0]


def get_store_role(user):
    return get_store_access(user)[1]


def clear_store_cache(user):
    if hasattr(user, _CACHE_ATTR):
        delattr(user, _CACHE_ATTR)
