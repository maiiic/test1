import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("aipo_app", "0004_projectfile"),
    ]

    operations = [
        migrations.CreateModel(
            name="TemplateMapping",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=255)),
                (
                    "template_type",
                    models.CharField(
                        choices=[
                            ("reimbursement", "Reimbursement"),
                            ("attendance", "Attendance"),
                            ("purchase_order", "Purchase Order"),
                        ],
                        max_length=30,
                    ),
                ),
                ("google_sheet_id", models.CharField(max_length=255)),
                ("sheet_tab_name", models.CharField(max_length=255)),
                ("field_mappings", models.JSONField(blank=True, default=dict)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "project",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="template_mappings",
                        to="aipo_app.project",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
    ]
