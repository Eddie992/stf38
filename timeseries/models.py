from django.db import models
from users.models import CustomUser

# Create your models here.
class TimeSeries(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='time_series')
    date = models.DateField()
    start_time = models.TimeField(blank=True, null=True)
    end_time = models.TimeField(blank=True, null=True)
    break_start_time = models.TimeField(blank=True, null=True)
    break_end_time = models.TimeField(blank=True, null=True)
    hours_worked = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)

    def __str__(self):
        return f"{self.user} - {self.date} - {self.hours_worked} hours worked" 
    
class TasksAccomplished(models.Model):
    time_series = models.OneToOneField(TimeSeries, on_delete=models.CASCADE, related_name='tasks')
    task_description = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"Task for {self.time_series.user} on {self.time_series.date}: {self.task_description}"
