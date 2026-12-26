from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

from core.models import School
from .utils import generate_ticket_id

MAX_PHOTO_SIZE_BYTES = 5 * 1024 * 1024  # 5MB, per UC-02 step 8 / Table 3.2


def validate_photo_size(file):
    if file.size > MAX_PHOTO_SIZE_BYTES:
        raise ValidationError("Photo must be smaller than 5MB.")


class FaultReport(models.Model):
    """
    fault_reports table -- Table 3.5 of the project's Data Dictionary.
    """

    class Category(models.TextChoices):
        ROOFING = "ROOFING", "Roofing"
        FURNITURE = "FURNITURE", "Furniture"
        WASH = "WASH", "WASH"
        ELECTRICAL = "ELECTRICAL", "Electrical"
        STRUCTURAL = "STRUCTURAL", "Structural"
        SECURITY = "SECURITY", "Security"

    class Urgency(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        CRITICAL = "CRITICAL", "Critical"

    class Status(models.TextChoices):
        REPORTED = "REPORTED", "Reported"
        UNDER_REVIEW = "UNDER_REVIEW", "Under review"
        INSPECTED = "INSPECTED", "Inspected"
        WORK_IN_PROGRESS = "WORK_IN_PROGRESS", "Work in progress"
        RESOLVED = "RESOLVED", "Resolved"
        REJECTED = "REJECTED", "Rejected"

    ticket_id = models.CharField(max_length=20, unique=True, editable=False, default=generate_ticket_id)
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name="fault_reports")
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="fault_reports_filed"
    )
    category = models.CharField(max_length=30, choices=Category.choices)
    urgency = models.CharField(max_length=20, choices=Urgency.choices)
    status = models.CharField(max_length=25, choices=Status.choices, default=Status.REPORTED)
    title = models.CharField(max_length=200, blank=True)
    description = models.TextField()
    facility_location = models.CharField(max_length=150)
    damage_photo = models.ImageField(
        upload_to="fault_photos/",
        validators=[
            FileExtensionValidator(allowed_extensions=["jpg", "jpeg", "png", "webp"]),
            validate_photo_size,
        ],
    )
    resolution_photo = models.ImageField(
        upload_to="resolutions/",
        null=True,
        blank=True,
        validators=[
            FileExtensionValidator(allowed_extensions=["jpg", "jpeg", "png", "webp"]),
            validate_photo_size,
        ],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # Implementation addition beyond the printed dictionary: needed to compute
    # average-resolution-time analytics (UC-07) without scanning the log table.
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "fault_reports"
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.title:
            self.title = f"{self.get_category_display()} defect -- {self.facility_location}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.ticket_id} ({self.status})"


class MaintenanceLog(models.Model):
    """
    maintenance_logs table -- Table 3.6 of the project's Data Dictionary.
    One immutable audit row is created every time a Bwari LEA Officer
    transitions a ticket's status (UC-06 / NFR-04: non-deletable audit log).
    """

    fault_report = models.ForeignKey(FaultReport, on_delete=models.CASCADE, related_name="logs")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="maintenance_logs_actioned"
    )
    previous_status = models.CharField(max_length=25, choices=FaultReport.Status.choices)
    new_status = models.CharField(max_length=25, choices=FaultReport.Status.choices)
    official_notes = models.TextField()
    proof_photo = models.ImageField(upload_to="repair_photos/", null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "maintenance_logs"
        ordering = ["timestamp"]

    def __str__(self):
        return f"{self.fault_report.ticket_id}: {self.previous_status} -> {self.new_status}"
