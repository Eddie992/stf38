from django.contrib import admin
from .models import Communication, DepartmentExtension


@admin.register(Communication)
class CommunicationAdmin(admin.ModelAdmin):
    list_display  = ('title', 'scope', 'department', 'author', 'is_pinned', 'created_at')
    list_filter   = ('scope', 'is_pinned')
    search_fields = ('title', 'body', 'department', 'author__email')
    readonly_fields = ('created_at',)


@admin.register(DepartmentExtension)
class DepartmentExtensionAdmin(admin.ModelAdmin):
    list_display  = ('department', 'extension_code', 'notes')
    search_fields = ('department', 'extension_code')
