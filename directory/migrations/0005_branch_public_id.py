"""Add Branch.public_id (UUID) for URLs.

Three steps so every existing branch gets its OWN random UUID: a plain AddField
with default=uuid4 would evaluate the default once and give all rows the same value.
"""
import uuid

from django.db import migrations, models


def fill_public_ids(apps, schema_editor):
    Branch = apps.get_model('directory', 'Branch')
    for branch in Branch.objects.filter(public_id__isnull=True).only('id'):
        branch.public_id = uuid.uuid4()
        branch.save(update_fields=['public_id'])


class Migration(migrations.Migration):

    dependencies = [
        ('directory', '0004_extension_level_and_order'),
    ]

    operations = [
        migrations.AddField(
            model_name='branch',
            name='public_id',
            field=models.UUIDField(null=True, editable=False),
        ),
        migrations.RunPython(fill_public_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='branch',
            name='public_id',
            field=models.UUIDField(default=uuid.uuid4, unique=True, editable=False),
        ),
    ]
