from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import School, User


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("name", "school_code", "district", "school_type", "enrollment", "created_at")
    list_filter = ("district", "school_type")
    search_fields = ("name", "school_code")


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "email", "get_full_name", "role", "school", "is_active")
    list_filter = ("role",)
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Bwari LEA profile", {"fields": ("role", "title", "phone_number", "school")}),
    )
