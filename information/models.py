from django.db import models
from django.conf import settings


class Communication(models.Model):
    SCOPE_COMPANY        = 'company'
    SCOPE_SERVICE_CENTRE = 'service_centre'
    # Legacy: posts made before announcements became service-centre based.
    # Still shown to the same department; new ones can't be created.
    SCOPE_DEPARTMENT     = 'department'

    SCOPE_CHOICES = [
        (SCOPE_COMPANY,        'Company-Wide'),
        (SCOPE_SERVICE_CENTRE, 'Service Centre'),
        (SCOPE_DEPARTMENT,     'Department'),
    ]

    title      = models.CharField(max_length=200)
    body       = models.TextField()
    scope      = models.CharField(max_length=20, choices=SCOPE_CHOICES, default=SCOPE_SERVICE_CENTRE)
    # Set for service-centre announcements; blank for company-wide
    service_centre = models.ForeignKey(
        'directory.Branch', null=True, blank=True, on_delete=models.CASCADE, related_name='announcements',
    )
    # Populated automatically for department-scoped comms; blank for company-wide
    department = models.CharField(max_length=255, null=True, blank=True)
    is_pinned  = models.BooleanField(default=False)

    author     = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='communications',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_pinned', '-created_at']
        verbose_name = 'Communication'
        verbose_name_plural = 'Communications'

    def __str__(self):
        return f"[{self.get_scope_display()}] {self.title}"


class DepartmentExtension(models.Model):
    department     = models.CharField(max_length=200)
    extension_code = models.CharField(max_length=20)
    notes          = models.CharField(max_length=255, blank=True, default='')

    class Meta:
        ordering = ['department']
        verbose_name = 'Department Extension'
        verbose_name_plural = 'Department Extensions'

    def __str__(self):
        return f"{self.department} — ext. {self.extension_code}"
