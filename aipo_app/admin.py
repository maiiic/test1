from django.contrib import admin
from .models import Project, ReportingPeriod, Expense, Requirement

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ['name','leader','date_created','date_updated']
    search_fields = ['name']

@admin.register(ReportingPeriod)
class ReportingPeriodAdmin(admin.ModelAdmin):
    list_display = ['project__name','name','beginning_date','end_date']
    search_fields = ['project__name']

@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ['name','reporting_period__project__name']
    search_fields = ['reporting_period__project__name']

@admin.register(Requirement)
class RequirementAdmin(admin.ModelAdmin):
    list_display = ['expense__reporting_period__project__name','requirement_kind']
    search_fields = ['filename','requirement_kind']