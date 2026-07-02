from django.db import models

class Project(models.Model):
    STATUS_CHOICES = [('ongoing','Ongoing'),('ended','Ended')]
    
    name = models.CharField(max_length=255)
    leader = models.CharField(max_length=255)
    drive_folder_id = models.CharField(max_length=255, null=True, blank=True)
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='ongoing')
    last_opened_at = models.DateTimeField(null=True, blank=True)

class ProjectFile(models.Model):
    CATEGORY_CHOICES = [
        ("attendance", "Attendance"),
        ("reimbursement", "Reimbursement"),
        ("other", "Other"),
    ]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="files")
    google_file_id = models.CharField(max_length=255)
    name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    web_view_link = models.URLField(blank=True)
    date_modified = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name

class ReportingPeriod(models.Model):
    name = models.CharField(max_length=255)
    beginning_date = models.DateTimeField()
    end_date = models.DateTimeField()
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="reporting_periods")

    def clean(self):
        cleaned_data = super().clean()
        bd = cleaned_data.get('beginning_date')
        ed = cleaned_data.get('end_date')
        if bd > ed:
            cleaned_data['beginning_date'] = ed
            cleaned_data['end_date'] = bd
        return cleaned_data

class Expense(models.Model):
    reporting_period = models.ForeignKey(
        ReportingPeriod,
        on_delete=models.CASCADE,
        related_name="expenses"
    )
    name = models.CharField(max_length=255)
    expense_type = models.CharField(max_length=255)

class Requirement(models.Model):
    expense = models.ForeignKey(
        Expense,
        on_delete=models.CASCADE,
        related_name="requirements"
    )
    requirement_kind = models.CharField(max_length=255) 
    filename = models.CharField(max_length=255)