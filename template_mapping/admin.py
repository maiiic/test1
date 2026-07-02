from django.contrib import admin
from .models import TemplateMapping


@admin.register(TemplateMapping)
class TemplateMappingAdmin(admin.ModelAdmin):
    list_display = ("name", "template_type", "project", "sheet_tab_name", "is_active", "updated_at")
    list_filter = ("template_type", "is_active", "project")
    search_fields = ("name", "google_sheet_id")
    readonly_fields = ("created_at", "updated_at")
