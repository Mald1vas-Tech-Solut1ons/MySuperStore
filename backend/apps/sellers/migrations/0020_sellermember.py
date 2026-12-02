import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def create_owner_memberships(apps, schema_editor):
    Seller = apps.get_model("sellers", "Seller")
    SellerMember = apps.get_model("sellers", "SellerMember")
    for seller in Seller.objects.all().only("id", "user_id"):
        SellerMember.objects.get_or_create(seller_id=seller.id, user_id=seller.user_id, defaults={"role": "owner"})


class Migration(migrations.Migration):

    dependencies = [
        ("sellers", "0019_seller_receives_in_master_featured_rank"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SellerMember",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("role", models.CharField(choices=[("owner", "Dona(o)"), ("manager", "Gerente"), ("editor", "Editor(a)")], default="manager", max_length=20)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("invited_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("seller", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="members", to="sellers.seller")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="store_memberships", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "membro da loja",
                "verbose_name_plural": "membros da loja",
                "ordering": ["created_at"],
                "constraints": [models.UniqueConstraint(fields=("seller", "user"), name="uniq_seller_member")],
            },
        ),
        migrations.RunPython(create_owner_memberships, migrations.RunPython.noop),
    ]
