import uuid
from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from .ranking import LEVEL_CHOICES, LEVEL_STAFF


class Branch(models.Model):
    """A National Bank of Malawi service centre or agency."""

    KIND_SERVICE_CENTRE = 'service_centre'
    KIND_AGENCY = 'agency'
    KIND_CHOICES = [
        (KIND_SERVICE_CENTRE, 'Service Centre'),
        (KIND_AGENCY, 'Agency'),
    ]

    REGION_CHOICES = [
        ('Northern', 'Northern'),
        ('Central', 'Central'),
        ('Southern', 'Southern'),
    ]

    # Random, permanent public identifier used in URLs and the API, so centres can't
    # be enumerated by counting (/branches/1, /2, ...). The integer pk stays internal.
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=200, unique=True)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=KIND_SERVICE_CENTRE)
    town = models.CharField(max_length=120, blank=True, default='')
    region = models.CharField(max_length=20, choices=REGION_CHOICES, blank=True, default='')
    main_phone = models.CharField(max_length=60, blank=True, default='')
    is_active = models.BooleanField(default=True)

    # Branch admins / Service Centre officers: may edit this branch's extensions.
    officers = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name='officer_branches',
    )

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Branches'

    def __str__(self):
        return self.name


class BranchExtension(models.Model):
    """One position at a branch and its ground (desk) phone extension."""

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='extensions')
    position = models.CharField(max_length=255)
    extension = models.CharField(max_length=40)
    notes = models.CharField(max_length=255, blank=True, default='')
    # Display order: level first (manager, leadership, staff), then sort_order
    # (file order / officer's arrangement) within the level.
    level = models.PositiveSmallIntegerField(choices=LEVEL_CHOICES, default=LEVEL_STAFF)
    sort_order = models.PositiveIntegerField(default=0)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['level', 'sort_order', 'id']
        constraints = [
            models.UniqueConstraint(Lower('position'), 'branch', name='uniq_branch_position_ci'),
        ]

    def __str__(self):
        return f'{self.branch.name}: {self.position} ext. {self.extension}'


class ExtensionImport(models.Model):
    """Audit trail for every committed file upload."""

    MODE_MERGE = 'merge'
    MODE_REPLACE = 'replace'
    MODE_CHOICES = [(MODE_MERGE, 'Add and update'), (MODE_REPLACE, 'Replace all')]

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='imports')
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+',
    )
    filename = models.CharField(max_length=255)
    mode = models.CharField(max_length=10, choices=MODE_CHOICES)
    created = models.PositiveIntegerField(default=0)
    updated = models.PositiveIntegerField(default=0)
    unchanged = models.PositiveIntegerField(default=0)
    removed = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.branch.name} <- {self.filename} ({self.created_at:%Y-%m-%d})'
