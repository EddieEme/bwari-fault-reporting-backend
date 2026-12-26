import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from faults.models import FaultReport
from .models import School

User = get_user_model()


class AdminSchoolAndUserApiTests(APITestCase):
    def setUp(self):
        self.school = School.objects.create(
            name="Bwari Model Primary",
            school_code="BWR-SCH-100",
            district="Bwari Central",
            school_type="Primary",
            enrollment=450,
        )
        self.admin = User.objects.create_user(
            username="sysadmin",
            email="sysadmin@bwarilea.gov.ng",
            password="adminpass123",
            role=User.Role.SYSTEM_ADMIN,
        )
        self.school_admin = User.objects.create_user(
            username="headteacher",
            email="head@bwarilea.edu.ng",
            password="schoolpass123",
            role=User.Role.SCHOOL_ADMIN,
            school=self.school,
        )

    def test_school_patch_and_delete(self):
        self.client.force_authenticate(user=self.school_admin)
        url = reverse("school-detail", args=[self.school.pk])
        res = self.client.patch(url, {"name": "Blocked Edit"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.admin)
        res = self.client.patch(
            url,
            {"name": "Bwari Central Primary Updated", "enrollment": 520},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.school.refresh_from_db()
        self.assertEqual(self.school.name, "Bwari Central Primary Updated")
        self.assertEqual(self.school.enrollment, 520)

        res = self.client.delete(url)
        self.assertEqual(res.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(School.objects.filter(pk=self.school.pk).exists())

    def test_user_post_and_patch_hashes_password_and_allows_blank_password(self):
        self.client.force_authenticate(user=self.admin)

        create_res = self.client.post(
            reverse("user-list"),
            {
                "name": "Musa Bello",
                "email": "m.bello@bwarilea.gov.ng",
                "title": "Works Officer",
                "role": User.Role.LEA_OFFICER,
                "password": "initialpass123",
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        created_user = User.objects.get(pk=create_res.data["id"])
        self.assertTrue(created_user.check_password("initialpass123"))
        self.assertIsNone(create_res.data["temporaryPassword"])

        detail_url = reverse("user-detail", args=[created_user.pk])

        # Blank password on PATCH should keep the existing password intact.
        blank_res = self.client.patch(
            detail_url,
            {"name": "Musa A. Bello", "password": ""},
            format="json",
        )
        self.assertEqual(blank_res.status_code, status.HTTP_200_OK)
        created_user.refresh_from_db()
        self.assertEqual(created_user.get_full_name(), "Musa A. Bello")
        self.assertTrue(created_user.check_password("initialpass123"))

        # Too-short non-empty password should fail validation.
        short_res = self.client.patch(detail_url, {"password": "short"}, format="json")
        self.assertEqual(short_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid new password on PATCH should be hashed via set_password().
        patch_res = self.client.patch(
            detail_url,
            {"password": "updatedpass123"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        created_user.refresh_from_db()
        self.assertTrue(created_user.check_password("updatedpass123"))

        # Confirm login works with the updated password.
        self.client.force_authenticate(user=None)
        login_res = self.client.post(
            reverse("token_obtain_pair"),
            {"email": "m.bello@bwarilea.gov.ng", "password": "updatedpass123"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        self.assertIn("access", login_res.data)

    def test_user_delete_and_protected_error_handling(self):
        self.client.force_authenticate(user=self.admin)

        # Cannot delete own account.
        self_del = self.client.delete(reverse("user-detail", args=[self.admin.pk]))
        self.assertEqual(self_del.status_code, status.HTTP_400_BAD_REQUEST)

        # Unreferenced user deletes cleanly.
        deletable = User.objects.create_user(
            username="tempuser",
            email="temp@bwarilea.gov.ng",
            password="temppass123",
            role=User.Role.LEA_OFFICER,
        )
        ok_del = self.client.delete(reverse("user-detail", args=[deletable.pk]))
        self.assertEqual(ok_del.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=deletable.pk).exists())

        # User with a FaultReport returns 400 with a clear message instead of 500 ProtectedError.
        with tempfile.TemporaryDirectory() as tmp_media, override_settings(MEDIA_ROOT=tmp_media):
            FaultReport.objects.create(
                school=self.school,
                reported_by=self.school_admin,
                category=FaultReport.Category.ROOFING,
                urgency=FaultReport.Urgency.CRITICAL,
                description="Roof leak",
                facility_location="Block A",
                damage_photo=SimpleUploadedFile("photo.png", b"pngbytes", content_type="image/png"),
            )
            protected_del = self.client.delete(reverse("user-detail", args=[self.school_admin.pk]))
            self.assertEqual(protected_del.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("detail", protected_del.data)
