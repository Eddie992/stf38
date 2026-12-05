from django.core.management.base import BaseCommand

from directory.branch_data import sync_branches
from directory.models import Branch


class Command(BaseCommand):
    help = 'Create or refresh NBM service centres from directory/data/nbm_service_centres.json.'

    def handle(self, *args, **opts):
        created, updated = sync_branches(Branch)
        self.stdout.write(self.style.SUCCESS(
            f'Branches: {created} created, {updated} updated, {Branch.objects.count()} total.'
        ))
