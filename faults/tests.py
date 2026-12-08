from io import BytesIO
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from faults.models import FaultReport
from faults.serializers import FaultReportCreateSerializer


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

