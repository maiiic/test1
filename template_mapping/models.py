from django.db import models
from aipo_app.models import Project


class TemplateMapping(models.Model):
    TEMPLATE_TYPE_CHOICES = [
        ("reimbursement", "Reimbursement"),
        ("attendance", "Attendance"),
        ("purchase_order", "Purchase Order"),
    ]

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="template_mappings"
    )
    name = models.CharField(max_length=255)
    template_type = models.CharField(max_length=30, choices=TEMPLATE_TYPE_CHOICES)
    google_sheet_id = models.CharField(max_length=255)
    sheet_tab_name = models.CharField(max_length=255)
    # {"field_name": {"cell": "B8", "type": "text|date|currency|table"}}
    field_mappings = models.JSONField(default=dict, blank=True)
    # [{"key": "requested_by", "name": "Requested By", "type": "text", "custom": false}, ...]
    fields_schema = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.get_template_type_display()})"

    @property
    def sheet_url(self):
        return f"https://docs.google.com/spreadsheets/d/{self.google_sheet_id}/edit"
