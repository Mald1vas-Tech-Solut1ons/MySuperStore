import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0013_macrame_categories"),
        ("sellers", "0020_sellermember"),
    ]

    operations = [
        migrations.AddField(
            model_name="banner",
            name="seller",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.CASCADE,
                related_name="home_banners", to="sellers.seller",
                help_text="Loja dona do banner. Vazio = banner da plataforma.",
            ),
        ),
    ]
