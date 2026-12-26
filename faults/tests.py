from io import BytesIO
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from core.models import School
from faults.models import FaultReport
from faults.serializers import FaultReportCreateSerializer

User = get_user_model()


def generate_test_image():
    file_io = BytesIO()
    image = Image.new("RGB", (100, 100), color="blue")
    image.save(file_io, format="JPEG")
    file_io.seek(0)
    return SimpleUploadedFile("test.jpg", file_io.read(), content_type="image/jpeg")


class FaultReportCreateSerializerTests(TestCase):
    def test_accepts_titlecase_category_and_severity_with_photo(self):
        photo = generate_test_image()
        data = {
            "category": "Roofing",
            "severity": "Medium",
            "location": "Block A, Room 2",
            "description": "Leaking roof during heavy rain.",
            "photo": photo,
        }
        serializer = FaultReportCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["category"], "ROOFING")
        self.assertEqual(serializer.validated_data["urgency"], "MEDIUM")
        self.assertIn("damage_photo", serializer.validated_data)

    def test_accepts_uppercase_category_and_photofile(self):
        photo = generate_test_image()
        data = {
            "category": "ROOFING",
            "severity": "CRITICAL",
            "location": "Block B, Room 1",
            "description": "Severe crack on the wall.",
            "photoFile": photo,
        }
        serializer = FaultReportCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["category"], "ROOFING")
        self.assertEqual(serializer.validated_data["urgency"], "CRITICAL")
        self.assertIn("damage_photo", serializer.validated_data)

    def test_rejects_missing_photo(self):
        data = {
            "category": "Roofing",
            "severity": "Medium",
            "location": "Block A, Room 2",
            "description": "Leaking roof during heavy rain.",
        }
        serializer = FaultReportCreateSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("photoFile", serializer.errors)

    def test_rejects_invalid_category_and_severity(self):
        photo = generate_test_image()
        data = {
            "category": "InvalidCategory",
            "severity": "SuperHigh",
            "location": "Block A, Room 2",
            "description": "Leaking roof.",
            "photo": photo,
        }
        serializer = FaultReportCreateSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("category", serializer.errors)
        self.assertIn("severity", serializer.errors)


class FaultStatusUpdateApiTests(APITestCase):
    def setUp(self):
        self.school = School.objects.create(
            name="LEA Primary Kubwa",
            school_code="BWR-SCH-201",
            district="Kubwa",
            school_type="Primary",
            enrollment=500,
        )
        self.school_admin = User.objects.create_user(
            username="schooladmin",
            email="school@bwarilea.edu.ng",
            password="pass1234",
            role=User.Role.SCHOOL_ADMIN,
            school=self.school,
        )
        self.lea_officer = User.objects.create_user(
            username="leaofficer",
            email="lea@bwarilea.gov.ng",
            password="pass1234",
            role=User.Role.LEA_OFFICER,
        )

    def test_resolve_fault_with_multipart_proof_photo(self):
        with tempfile.TemporaryDirectory() as tmp_media, override_settings(MEDIA_ROOT=tmp_media):
            fault = FaultReport.objects.create(
                school=self.school,
                reported_by=self.school_admin,
                category=FaultReport.Category.ROOFING,
                urgency=FaultReport.Urgency.CRITICAL,
                status=FaultReport.Status.WORK_IN_PROGRESS,
                description="Damaged classroom roof",
                facility_location="Block A",
                damage_photo=generate_test_image(),
            )
            url = reverse("fault-status-update", args=[fault.pk])
            self.client.force_authenticate(user=self.lea_officer)

            repair_photo = generate_test_image()
            res = self.client.patch(
                url,
                {
                    "status": "RESOLVED",
                    "note": "New roofing sheets installed and verified.",
                    "proofPhoto": repair_photo,
                },
                format="multipart",
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
            self.assertEqual(res.data["status"], "RESOLVED")
            self.assertIn("/media/resolutions/", res.data["resolutionPhotoUrl"])
            self.assertEqual(len(res.data["logs"]), 1)
            self.assertIsNotNone(res.data["logs"][0]["proofPhotoUrl"])
            self.assertEqual(res.data["logs"][0]["photoUrl"], res.data["logs"][0]["proofPhotoUrl"])
            self.assertIn("/media/repair_photos/", res.data["logs"][0]["proofPhotoUrl"])

            # Verify both files are non-empty on disk and visible to School Admin on reload
            fault.refresh_from_db()
            self.assertGreater(fault.resolution_photo.size, 0)
            self.assertGreater(fault.logs.first().proof_photo.size, 0)

            self.client.force_authenticate(user=self.school_admin)
            list_res = self.client.get(reverse("fault-list"))
            self.assertEqual(list_res.status_code, status.HTTP_200_OK)
            self.assertIn("/media/resolutions/", list_res.data[0]["resolutionPhotoUrl"])

            detail_res = self.client.get(reverse("fault-detail", args=[fault.pk]))
            self.assertEqual(detail_res.status_code, status.HTTP_200_OK)
            self.assertIn("/media/resolutions/", detail_res.data["resolutionPhotoUrl"])
            self.assertIn("/media/repair_photos/", detail_res.data["logs"][0]["photoUrl"])

    def test_status_update_accepts_empty_proof_photo_string_in_multipart(self):
        with tempfile.TemporaryDirectory() as tmp_media, override_settings(MEDIA_ROOT=tmp_media):
            fault = FaultReport.objects.create(
                school=self.school,
                reported_by=self.school_admin,
                category=FaultReport.Category.WASH,
                urgency=FaultReport.Urgency.MEDIUM,
                status=FaultReport.Status.REPORTED,
                description="Broken tap",
                facility_location="Block B",
                damage_photo=generate_test_image(),
            )
            url = reverse("fault-status-update", args=[fault.pk])
            self.client.force_authenticate(user=self.lea_officer)

            res = self.client.patch(
                url,
                {
                    "status": "UNDER_REVIEW",
                    "note": "Queued for inspection.",
                    "proofPhoto": "",
                },
                format="multipart",
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
            self.assertEqual(res.data["status"], "UNDER_REVIEW")
            self.assertIsNone(res.data["logs"][0]["proofPhotoUrl"])

    def test_status_update_accepts_photo_alias_field_in_multipart(self):
        with tempfile.TemporaryDirectory() as tmp_media, override_settings(MEDIA_ROOT=tmp_media):
            fault = FaultReport.objects.create(
                school=self.school,
                reported_by=self.school_admin,
                category=FaultReport.Category.SECURITY,
                urgency=FaultReport.Urgency.CRITICAL,
                status=FaultReport.Status.WORK_IN_PROGRESS,
                description="Broken perimeter gate",
                facility_location="Main Gate",
                damage_photo=generate_test_image(),
            )
            url = reverse("fault-status-update", args=[fault.pk])
            self.client.force_authenticate(user=self.lea_officer)

            res = self.client.patch(
                url,
                {
                    "status": "RESOLVED",
                    "note": "Gate welded and repainted.",
                    "photo": generate_test_image(),
                    "resolution_photo": generate_test_image(),
                },
                format="multipart",
            )
            self.assertEqual(res.status_code, status.HTTP_200_OK, res.data)
            self.assertEqual(res.data["status"], "RESOLVED")
            self.assertIn("/media/resolutions/", res.data["resolutionPhotoUrl"])
            self.assertIsNotNone(res.data["logs"][0]["proofPhotoUrl"])
            self.assertIsNotNone(res.data["logs"][0]["photoUrl"])


