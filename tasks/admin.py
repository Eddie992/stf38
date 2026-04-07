from django.contrib import admin
from .models import Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display  = ('title', 'status', 'created_by', 'assigned_to', 'due_date', 'created_date')
    list_filter   = ('status',)
    search_fields = ('title', 'description', 'created_by__email', 'assigned_to__email')
    date_hierarchy = 'created_date'
    readonly_fields = ('created_date', 'completed_date')
