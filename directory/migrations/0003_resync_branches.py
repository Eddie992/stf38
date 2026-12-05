from django.db import migrations


def resync(apps, schema_editor):
    # South End location confirmed as Lilongwe (Central) on 2026-12-05.
    from directory.branch_data import sync_branches
    sync_branches(apps.get_model('directory', 'Branch'))


class Migration(migrations.Migration):
    dependencies = [('directory', '0002_load_nbm_branches')]
    operations = [migrations.RunPython(resync, migrations.RunPython.noop)]
