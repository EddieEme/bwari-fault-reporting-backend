from django.contrib.auth import get_user_model
from django.core.validators import FileExtensionValidator
from rest_framework import serializers

from core.models import School
from .models import FaultReport, MaintenanceLog, validate_photo_size
from .utils import ALLOWED_TRANSITIONS

User = get_user_model()


# -----------------------------------------------------------------------------
# Field names below are deliberately camelCase (ticketId, schoolId, createdAt,
# ...) rather than DRF's usual snake_case. This lets the React frontend's
# faultsApi.js call these endpoints directly and receive exactly the shape it
# already expects from its mock data layer -- flipping USE_MOCK to false is
# the only change required on the client.
# -----------------------------------------------------------------------------


class SchoolSummarySerializer(serializers.ModelSerializer):
    code = serializers.CharField(source="school_code")
    type = serializers.CharField(source="school_type")

    class Meta:
        model = School
        fields = ["id", "name", "code", "district", "type", "enrollment"]


class ReporterSummarySerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    schoolId = serializers.IntegerField(source="school_id")

    class Meta:
        model = User
        fields = ["id", "name", "role", "schoolId", "title", "email"]

    def get_name(self, obj):
        return obj.get_full_name() or obj.username


class MaintenanceLogSerializer(serializers.ModelSerializer):
    faultReportId = serializers.IntegerField(source="fault_report_id")
    updatedBy = serializers.IntegerField(source="updated_by_id")
    status = serializers.CharField(source="new_status")
    note = serializers.CharField(source="official_notes")
    proofPhotoUrl = serializers.SerializerMethodField()
    photoUrl = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source="timestamp")
    officer = ReporterSummarySerializer(source="updated_by", read_only=True)

    class Meta:
        model = MaintenanceLog
        fields = [
            "id",
            "faultReportId",
            "updatedBy",
            "status",
            "note",
            "proofPhotoUrl",
            "photoUrl",
            "createdAt",
            "officer",
        ]

    def get_proofPhotoUrl(self, obj):
        request = self.context.get("request")
        if obj.proof_photo:
            return request.build_absolute_uri(obj.proof_photo.url) if request else obj.proof_photo.url
        return None

    def get_photoUrl(self, obj):
        return self.get_proofPhotoUrl(obj)


class FaultReportSerializer(serializers.ModelSerializer):
    """GET /api/v1/faults/ and /api/v1/faults/:id/ -- read shape."""

    ticketId = serializers.CharField(source="ticket_id", read_only=True)
    schoolId = serializers.IntegerField(source="school_id")
    reportedBy = serializers.IntegerField(source="reported_by_id")
    severity = serializers.CharField(source="urgency")
    location = serializers.CharField(source="facility_location")
    photoUrl = serializers.SerializerMethodField()
    resolutionPhotoUrl = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)
    school = SchoolSummarySerializer(read_only=True)
    reporter = ReporterSummarySerializer(source="reported_by", read_only=True)
    logs = MaintenanceLogSerializer(many=True, read_only=True)

    class Meta:
        model = FaultReport
        fields = [
            "id",
            "ticketId",
            "schoolId",
            "reportedBy",
            "category",
            "severity",
            "location",
            "description",
            "title",
            "photoUrl",
            "resolutionPhotoUrl",
            "status",
            "createdAt",
            "updatedAt",
            "school",
            "reporter",
            "logs",
        ]

    def get_photoUrl(self, obj):
        request = self.context.get("request")
        if obj.damage_photo:
            return request.build_absolute_uri(obj.damage_photo.url) if request else obj.damage_photo.url
        return None

    def get_resolutionPhotoUrl(self, obj):
        request = self.context.get("request")
        if obj.resolution_photo:
            return (
                request.build_absolute_uri(obj.resolution_photo.url)
                if request
                else obj.resolution_photo.url
            )
        # Fallback to any RESOLVED log's proof_photo without triggering extra queries
        for log in reversed(list(obj.logs.all())):
            if log.new_status == FaultReport.Status.RESOLVED and log.proof_photo:
                return request.build_absolute_uri(log.proof_photo.url) if request else log.proof_photo.url
        return None


class FlexibleChoiceField(serializers.ChoiceField):
    """
    Case-insensitive ChoiceField that matches against either choice keys (e.g. 'ROOFING')
    or choice display labels (e.g. 'Roofing').
    """

    def to_internal_value(self, data):
        if data == "" and self.allow_blank:
            return ""
        data_str = str(data).strip()
        for key, label in self.choices.items():
            if (
                data == key
                or data_str.upper() == str(key).upper()
                or data_str.lower() == str(label).lower()
            ):
                return key
        self.fail("invalid_choice", input=data)


class FaultReportCreateSerializer(serializers.ModelSerializer):
    """
    POST /api/v1/faults/ -- UC-02 Submit Fault Report.
    Accepts multipart/form-data with category, severity, location, description, photoFile (or photo).
    """

    category = FlexibleChoiceField(choices=FaultReport.Category.choices)
    severity = FlexibleChoiceField(choices=FaultReport.Urgency.choices, source="urgency")
    location = serializers.CharField(source="facility_location", max_length=150)
    photoFile = serializers.ImageField(source="damage_photo", required=False)
    photo = serializers.ImageField(source="damage_photo", required=False)

    class Meta:
        model = FaultReport
        fields = ["category", "severity", "location", "description", "photoFile", "photo"]

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        elif isinstance(data, dict):
            data = dict(data)

        # Allow photo to be supplied via photoFile or photo
        if hasattr(data, "__setitem__"):
            if "photoFile" not in data and "photo" in data:
                if hasattr(data, "setlist") and hasattr(data, "getlist"):
                    data.setlist("photoFile", data.getlist("photo"))
                else:
                    data["photoFile"] = data["photo"]

        return super().to_internal_value(data)

    def validate(self, attrs):
        if "damage_photo" not in attrs:
            raise serializers.ValidationError({"photoFile": "No file was submitted."})
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        user = request.user
        school = getattr(user, "school", None)
        if not school:
            school_id = (
                request.data.get("school")
                or request.data.get("schoolId")
                or getattr(user, "school_id", None)
            )
            if school_id:
                school = School.objects.filter(id=school_id).first()
        if not school:
            raise serializers.ValidationError(
                "Your account is not linked to a registered Bwari LEA school."
            )
        return FaultReport.objects.create(
            school=school, reported_by=user, status=FaultReport.Status.REPORTED, **validated_data
        )

    def to_representation(self, instance):
        return FaultReportSerializer(instance, context=self.context).data


class FaultStatusUpdateSerializer(serializers.Serializer):
    """
    PATCH /api/v1/faults/:id/status/ -- UC-06 Update Ticket Status & Log
    Action Notes. Enforces the state machine in Figure 3.5/3.7 and creates a
    non-deletable MaintenanceLog row (NFR-04).
    """

    status = FlexibleChoiceField(choices=FaultReport.Status.choices)
    note = serializers.CharField(source="official_notes", allow_blank=False)
    proofPhoto = serializers.ImageField(required=False, allow_null=True)

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        elif isinstance(data, dict):
            data = dict(data)

        if hasattr(data, "__setitem__"):
            if "proofPhoto" not in data:
                for alias in ("resolution_photo", "resolutionPhoto", "proof_photo", "photo", "photoFile"):
                    if alias in data and data.get(alias) not in ("", None, "null", "undefined"):
                        if hasattr(data, "setlist") and hasattr(data, "getlist"):
                            data.setlist("proofPhoto", data.getlist(alias))
                        else:
                            data["proofPhoto"] = data[alias]
                        break

            raw_photo = data.get("proofPhoto")
            if raw_photo in ("", None, "null", "undefined"):
                data.pop("proofPhoto", None)

        return super().to_internal_value(data)

    def validate_proofPhoto(self, value):
        if value is None:
            return None
        FileExtensionValidator(allowed_extensions=["jpg", "jpeg", "png", "webp"])(value)
        validate_photo_size(value)
        return value

    def validate(self, attrs):
        fault = self.context["fault"]
        new_status = attrs["status"]
        allowed = ALLOWED_TRANSITIONS.get(fault.status, set())
        if new_status not in allowed:
            raise serializers.ValidationError(
                {"status": f"Cannot move a '{fault.status}' ticket to '{new_status}'."}
            )
        return attrs

    def save(self):
        fault = self.context["fault"]
        officer = self.context["request"].user
        previous_status = fault.status
        new_status = self.validated_data["status"]

        proof_photo = self.validated_data.get("proofPhoto")

        MaintenanceLog.objects.create(
            fault_report=fault,
            updated_by=officer,
            previous_status=previous_status,
            new_status=new_status,
            official_notes=self.validated_data["official_notes"],
            proof_photo=proof_photo,
        )
        fault.status = new_status
        update_fields = ["status", "updated_at"]
        if proof_photo and new_status == FaultReport.Status.RESOLVED:
            if hasattr(proof_photo, "seek"):
                proof_photo.seek(0)
            fault.resolution_photo = proof_photo
            update_fields.append("resolution_photo")
        fault.save(update_fields=update_fields)
        return fault
