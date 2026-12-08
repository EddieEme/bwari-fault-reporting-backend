from django.contrib import admin

from .models import FaultReport, MaintenanceLog


class MaintenanceLogInline(admin.TabularInline):
    model = MaintenanceLog
    extra = 0
    readonly_fields = ("updated_by", "previous_status", "new_status", "official_notes", "timestamp")
    can_delete = False  # NFR-04: audit log is non-deletable


@admin.register(FaultReport)
class FaultReportAdmin(admin.ModelAdmin):
    list_display = ("ticket_id", "school", "category", "urgency", "status", "created_at")
    list_filter = ("status", "category", "urgency", "school__district")
    search_fields = ("ticket_id", "facility_location", "description")
    inlines = [MaintenanceLogInline]


@admin.register(MaintenanceLog)
class MaintenanceLogAdmin(admin.ModelAdmin):
    list_display = ("fault_report", "previous_status", "new_status", "updated_by", "timestamp")
    list_filter = ("new_status",)
