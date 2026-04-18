from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('tasks', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='task',
            name='status',
            field=models.CharField(
                choices=[
                    ('in_progress', 'In Progress'),
                    ('done',        'Done'),
                    ('blocked',     'Blocked'),
                    ('paused',      'Paused'),
                    ('archived',    'Archived'),
                ],
                default='in_progress',
                max_length=20,
            ),
        ),
    ]
