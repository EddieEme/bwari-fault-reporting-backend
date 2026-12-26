import secrets

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import School

User = get_user_model()


class SchoolSerializer(serializers.ModelSerializer):
    """
    Field names here match what the React admin screens (ManageSchools.jsx)
    already send and read -- `code`/`type` rather than the data dictionary's
    raw `school_code`/`school_type` column names -- so the frontend needs no
    changes when USE_MOCK is flipped to false.
    """

    code = serializers.CharField(source="school_code")
    type = serializers.CharField(source="school_type", required=False, default="Primary")
    openFaultCount = serializers.SerializerMethodField()

    # Not collected by the current (deliberately minimal) "Add school" form;
    # kept available for a fuller admin UI without blocking creation.
    address = serializers.CharField(required=False, allow_blank=True, default="")
    contact_phone = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        model = School
        fields = [
            "id",
            "name",
            "code",
            "district",
            "type",
            "enrollment",
            "address",
            "contact_phone",
            "created_at",
            "openFaultCount",
        ]
        read_only_fields = ["id", "created_at"]

    def get_openFaultCount(self, obj):
        return obj.fault_reports.exclude(status__in=["RESOLVED", "REJECTED"]).count()


class UserSerializer(serializers.ModelSerializer):
    """
    Field names match ManageUsers.jsx's create payload: {name, email, title,
    role, schoolId}, and its table reads back {name, title, role, school,
    email}. No password field is collected by that prototype form, so one is
    generated server-side (see note on `password` below) -- a real
    deployment would replace this with an invite-and-set-password email flow.
    """

    # write_only + manual to_representation below: `name` isn't a real model
    # field (the model stores first_name/last_name), so it can't be a normal
    # ModelSerializer field bound both ways -- this lets the same "name" JSON
    # key work for both the create payload and the read/list/login shape.
    name = serializers.CharField(write_only=True, required=False)
    school = SchoolSerializer(read_only=True)
    schoolId = serializers.PrimaryKeyRelatedField(
        queryset=School.objects.all(), source="school", write_only=True, required=False, allow_null=True
    )
    # Optional: lets a fuller admin form set a password explicitly. When
    # omitted, a random temporary password is generated (see create()) --
    # this prototype has no "invite" email step to deliver it, so a real
    # deployment should add one before going live.
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, allow_null=True
    )
    temporaryPassword = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "name",
            "title",
            "role",
            "phone_number",
            "school",
            "schoolId",
            "password",
            "temporaryPassword",
        ]
        read_only_fields = ["id", "username"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["name"] = instance.get_full_name() or instance.username
        return data

    def validate_password(self, value):
        if value in (None, ""):
            return None
        if len(value) < 8:
            raise serializers.ValidationError("Ensure this field has at least 8 characters.")
        return value

    def get_temporaryPassword(self, obj):
        # Only populated in the response right after create(); never stored
        # or retrievable afterwards.
        return getattr(obj, "_temporary_password", None)

    @staticmethod
    def _derive_username(email):
        base = email.split("@")[0].lower()
        candidate = base
        suffix = 1
        while User.objects.filter(username=candidate).exists():
            suffix += 1
            candidate = f"{base}{suffix}"
        return candidate

    def create(self, validated_data):
        full_name = validated_data.pop("name", "")
        first_name, _, last_name = full_name.partition(" ")
        password = validated_data.pop("password", None)
        generated = password is None
        password = password or secrets.token_urlsafe(9)

        user = User(
            username=self._derive_username(validated_data["email"]),
            first_name=first_name,
            last_name=last_name,
            **validated_data,
        )
        user.set_password(password)  # PBKDF2-SHA256, per NFR-02
        user.save()
        if generated:
            user._temporary_password = password
        return user

    def update(self, instance, validated_data):
        full_name = validated_data.pop("name", None)
        if full_name is not None:
            instance.first_name, _, instance.last_name = full_name.partition(" ")
        password = validated_data.pop("password", None)
        if password:
            instance.set_password(password)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    UC-01 / FR-01: authenticates via username+password and returns signed
    JWT access/refresh tokens. Accepts an `email` field as an alternative to
    `username` so the React client (which prompts for "email address") can
    authenticate without the backend deviating from the data dictionary's
    `username` login column.
    """

    username_field = User.USERNAME_FIELD

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"] = serializers.EmailField(required=False)
        self.fields[self.username_field].required = False

    def validate(self, attrs):
        email = attrs.pop("email", None)
        if email and not attrs.get(self.username_field):
            try:
                attrs[self.username_field] = User.objects.get(email__iexact=email).username
            except User.DoesNotExist:
                raise serializers.ValidationError({"detail": "Invalid email or password."})
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data
