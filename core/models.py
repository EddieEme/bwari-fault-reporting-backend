from django.contrib.auth.models import AbstractUser
from django.db import models


class School(models.Model):
    """
    schools table -- Table 3.3 of the project's Data Dictionary.
    """

    DISTRICT_CHOICES = [
        ("Bwari Central", "Bwari Central"),
        ("Kubwa", "Kubwa"),
        ("Dutse Alhaji", "Dutse Alhaji"),
        ("Ushafa", "Ushafa"),
        ("Kawu", "Kawu"),
        ("Igu", "Igu"),
        ("Mpape", "Mpape"),
        ("Piko", "Piko"),
    ]

    name = models.CharField(max_length=255)
    school_code = models.CharField(max_length=20, unique=True)
    district = models.CharField(max_length=50, choices=DISTRICT_CHOICES)
    # blank=True/default=""  -- the React "Add school" form (a deliberately
    # minimal prototype form) doesn't collect these yet, so they default to
    # empty rather than blocking creation; a fuller admin UI would populate
    # them properly, matching the Not Null constraint in Table 3.3.
    address = models.TextField(blank=True, default="")
    contact_phone = models.CharField(max_length=15, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    # Implementation addition beyond the printed data dictionary: lets the
    # LEA officer dashboard group schools by level without a separate table.
    SCHOOL_TYPE_CHOICES = [
        ("Primary", "Primary"),
        ("Junior Secondary", "Junior Secondary"),
    ]
    school_type = models.CharField(max_length=30, choices=SCHOOL_TYPE_CHOICES, default="Primary")
    enrollment = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "schools"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.school_code})"


class User(AbstractUser):
    """
    auth_user table -- Table 3.4 of the project's Data Dictionary.

    Extends Django's AbstractUser so `username` and `password` (PBKDF2-SHA256
    hashed, per NFR-02) are inherited as-is. `role`, `phone_number` and
    `school` are the columns the study's schema adds on top of the base
    Django user table.
    """

    class Role(models.TextChoices):
        SCHOOL_ADMIN = "SCHOOL_ADMIN", "School Administrator"
        LEA_OFFICER = "LEA_OFFICER", "Bwari LEA Works Officer"
        SYSTEM_ADMIN = "SYSTEM_ADMIN", "System Administrator"

    role = models.CharField(max_length=20, choices=Role.choices)
    phone_number = models.CharField(max_length=15, null=True, blank=True)
    school = models.ForeignKey(
        School,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff",
        help_text="Null for LEA officers and system administrators.",
    )

    # Implementation addition: the data dictionary's `auth_user` table only
    # lists login/authorization columns; a display title and email are added
    # here since the React client's UI and JWT login flow need them.
    title = models.CharField(max_length=100, blank=True, help_text="e.g. Headteacher, Works Officer")
    email = models.EmailField(unique=True)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        db_table = "auth_user"

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.role})"
