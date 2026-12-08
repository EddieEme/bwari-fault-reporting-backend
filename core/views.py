from django.contrib.auth import get_user_model
from rest_framework import generics, permissions
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import School
from .permissions import IsSuperAdmin
from .serializers import CustomTokenObtainPairSerializer, SchoolSerializer, UserSerializer

User = get_user_model()


class CustomTokenObtainPairView(TokenObtainPairView):
    """POST /api/v1/auth/token/ -- UC-01: Authenticate via JWT."""

    serializer_class = CustomTokenObtainPairSerializer


class MeView(generics.RetrieveAPIView):
    """GET /api/v1/auth/me/ -- returns the authenticated user's own profile."""

    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class SchoolListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/schools/  -- any authenticated user (needed for dashboards & dropdowns)
    POST /api/v1/schools/  -- UC-08, System Administrator only
    """

    queryset = School.objects.all()
    serializer_class = SchoolSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSuperAdmin()]
        return [permissions.IsAuthenticated()]


class SchoolDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PATCH/DELETE /api/v1/schools/:id/ -- UC-08, System Administrator manages profiles."""

    queryset = School.objects.all()
    serializer_class = SchoolSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_permissions(self):
        if self.request.method in ("PATCH", "PUT", "DELETE"):
            return [IsSuperAdmin()]
        return [permissions.IsAuthenticated()]


class UserListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/users/  -- System Administrator only
    POST /api/v1/users/  -- UC-08, System Administrator provisions role-based accounts
    """

    queryset = User.objects.select_related("school").all()
    serializer_class = UserSerializer
    permission_classes = [IsSuperAdmin]


class UserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """GET/PATCH/DELETE /api/v1/users/:id/ -- System Administrator only."""

    queryset = User.objects.select_related("school").all()
    serializer_class = UserSerializer
    permission_classes = [IsSuperAdmin]
