from django.db import migrations


def dar_dono_as_categorias(apps, schema_editor):
    """As categorias eram de todos. Com várias lojas, cada uma fica com quem a usa."""
    Category = apps.get_model("catalog", "Category")
    Product = apps.get_model("catalog", "Product")
    sellers = list(apps.get_model("sellers", "Seller").objects.values_list("pk", flat=True)[:2])
    if len(sellers) == 1:
        Category.objects.filter(seller__isnull=True).update(seller=sellers[0])
        return
    for category in Category.objects.filter(seller__isnull=True, children__isnull=True, parent__isnull=True):
        owners = set(Product.objects.filter(category=category).values_list("seller_id", flat=True))
        if len(owners) == 1:
            category.seller_id = owners.pop()
            category.save(update_fields=["seller"])


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0015_platform"),
        ("sellers", "0020_sellermember"),
    ]

    operations = [
        # Voltar atrás não precisa desfazer: a coluna some na migração anterior.
        migrations.RunPython(dar_dono_as_categorias, migrations.RunPython.noop),
    ]
