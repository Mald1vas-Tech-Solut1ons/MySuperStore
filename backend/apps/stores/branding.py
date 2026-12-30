"""Confere a marca e as cores que a loja grava. O formato é o de frontend/src/config/brand.ts."""
import json
import re

from rest_framework import serializers

TEXT, LIST, BOOL = "text", "list", "bool"
FIELDS = {
    "name": TEXT, "fullName": TEXT, "tagline": TEXT, "segment": TEXT, "shopNoun": TEXT, "location": TEXT,
    "shipping": TEXT, "announcement": TEXT, "whatsapp": TEXT, "instagram": TEXT, "collectionSubtitle": TEXT,
    "meta": {"title": TEXT, "description": TEXT, "shortDescription": TEXT},
    "hero": {"eyebrow": TEXT, "title": TEXT, "titleEmphasis": TEXT, "subtitle": TEXT},
    "marquee": LIST,
    "search": {"placeholder": TEXT, "suggestions": LIST},
    "chat": {"greeting": TEXT, "chips": LIST, "knowledge": TEXT},
    "customOrder": {"enabled": BOOL, "text": TEXT},
    "images": {"hero": TEXT, "heroAlt": TEXT, "detail": TEXT, "detailAlt": TEXT,
               "ogAlt": TEXT, "logo": TEXT, "favicon": TEXT},
    "legal": {"name": TEXT, "document": TEXT, "address": TEXT, "email": TEXT},
}
IMAGE_KEYS = {"hero", "detail", "logo", "favicon"}
PALETTE_TOKENS = {"cream", "wall", "sand", "clay", "terracotta", "olive", "espresso", "ink"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_BYTES = 20_000


def _clean(value, spec, path):
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            raise serializers.ValidationError(f"{path}: formato inválido.")
        unknown = set(value) - set(spec)
        if unknown:
            raise serializers.ValidationError(f"Campo desconhecido: {path}{sorted(unknown)[0]}.")
        return {k: _clean(v, spec[k], f"{path}{k}.") for k, v in value.items() if v is not None}
    name = path.rstrip(".")
    if spec == BOOL:
        if not isinstance(value, bool):
            raise serializers.ValidationError(f"{name}: use verdadeiro ou falso.")
        return value
    if spec == LIST:
        if not isinstance(value, list) or len(value) > 20 or not all(isinstance(i, str) for i in value):
            raise serializers.ValidationError(f"{name}: envie uma lista de até 20 textos.")
        return [i.strip()[:120] for i in value if i.strip()]
    if not isinstance(value, str):
        raise serializers.ValidationError(f"{name}: envie um texto.")
    value = value.strip()
    if name.startswith("images.") and name.split(".")[1] in IMAGE_KEYS and value:
        if not (value.startswith("https://") or (value.startswith("/") and not value.startswith("//"))):
            raise serializers.ValidationError(f"{name}: a imagem precisa começar com https://.")
    if name == "whatsapp":
        value = "".join(c for c in value if c.isdigit())
        if value and not 10 <= len(value) <= 15:
            raise serializers.ValidationError("WhatsApp: use código do país, DDD e número, como 5511999998888.")
    if name == "instagram":
        value = value.rstrip("/").split("/")[-1].lstrip("@")
        if value and not re.fullmatch(r"[\w.]{1,30}", value):
            raise serializers.ValidationError("Instagram: informe só o nome do perfil.")
    return value


def clean_brand(value):
    if len(json.dumps(value, ensure_ascii=False)) > MAX_BYTES:
        raise serializers.ValidationError("Textos longos demais.")
    return _clean(value, FIELDS, "")


def clean_palette(value):
    if not isinstance(value, dict):
        raise serializers.ValidationError("Formato inválido.")
    for token, color in value.items():
        if token not in PALETTE_TOKENS:
            raise serializers.ValidationError(f"Cor desconhecida: {token}.")
        if not isinstance(color, str) or not HEX.match(color):
            raise serializers.ValidationError(f"{token}: use uma cor no formato #A1B2C3.")
    return value


def merge(old, new):
    """Edição parcial: troca só o que veio, inclusive dentro dos grupos."""
    out = dict(old or {})
    for key, value in new.items():
        out[key] = merge(out.get(key) or {}, value) if isinstance(value, dict) else value
    return out
