from django.db import models
from django.conf import settings


class Task(models.Model):
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_DONE        = 'done'
    STATUS_BLOCKED     = 'blocked'
    STATUS_PAUSED      = 'paused'
    STATUS_ARCHIVED    = 'archived'

    STATUS_CHOICES = [
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_DONE,        'Done'),
        (STATUS_BLOCKED,     'Blocked'),
        (STATUS_PAUSED,      'Paused'),
        (STATUS_ARCHIVED,    'Archived'),
    ]

    title       = models.CharField(max_length=255)
    description = models.TextField(blank=True, default='')
    status      = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_IN_PROGRESS,
    )
    created_date   = models.DateTimeField(auto_now_add=True)
    due_date       = models.DateField(null=True, blank=True)
    completed_date = models.DateTimeField(null=True, blank=True)

    created_by  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='created_tasks',
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assigned_tasks',
        null=True,
        blank=True,
        help_text='Leave blank for a personal/self-created task.',
    )

    class Meta:
        ordering = ['-created_date']
        verbose_name = 'Task'
        verbose_name_plural = 'Tasks'

    def __str__(self):
        return f"[{self.get_status_display()}] {self.title}"

    # Automatically stamp completed_date when status flips to "done".
    # Archiving preserves the existing completed_date.
    def save(self, *args, **kwargs):
        from django.utils import timezone
        if self.status == self.STATUS_DONE and self.completed_date is None:
            self.completed_date = timezone.now()
        elif self.status == self.STATUS_ARCHIVED:
            pass  # keep completed_date intact
        elif self.status != self.STATUS_DONE:
            self.completed_date = None
        super().save(*args, **kwargs)
