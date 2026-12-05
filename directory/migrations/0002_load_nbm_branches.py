from django.db import migrations


def load(apps, schema_editor):
    from directory.branch_data import sync_branches
    sync_branches(apps.get_model('directory', 'Branch'))


class Migration(migrations.Migration):
    dependencies = [('directory', '0001_initial')]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
