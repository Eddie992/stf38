from django.contrib import admin

from .models import Branch, BranchExtension, ExtensionImport


class BranchExtensionInline(admin.TabularInline):
    model = BranchExtension
    extra = 0
    fields = ('position', 'extension', 'notes', 'updated_by', 'updated_at')
    readonly_fields = ('updated_by', 'updated_at')


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('name', 'kind', 'town', 'region', 'main_phone', 'is_active')
    list_filter = ('region', 'kind', 'is_active')
    search_fields = ('name', 'town')
    filter_horizontal = ('officers',)
    inlines = [BranchExtensionInline]


@admin.register(BranchExtension)
class BranchExtensionAdmin(admin.ModelAdmin):
    list_display = ('branch', 'position', 'extension', 'updated_by', 'updated_at')
    list_filter = ('branch',)
    search_fields = ('position', 'extension', 'branch__name')


@admin.register(ExtensionImport)
class ExtensionImportAdmin(admin.ModelAdmin):
    list_display = ('branch', 'filename', 'mode', 'created', 'updated', 'removed', 'skipped', 'uploaded_by', 'created_at')
    list_filter = ('branch', 'mode')
    readonly_fields = [f.name for f in ExtensionImport._meta.fields]
