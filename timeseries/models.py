from django.db import models
from users.models import CustomUser

# Create your models here.
class TimeSeries(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='time_series')
    date = models.DateField()
    start_time = models.TimeField(blank=True, null=True)
    end_time = models.TimeField(blank=True, null=True)
    hours_worked = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)
    tasks_accomplished = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.user} - {self.date} - {self.hours_worked} hours" 
