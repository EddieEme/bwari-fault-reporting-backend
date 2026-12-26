from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from rest_framework import generics, permissions, status
from rest_framework.response import Response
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

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.pk == request.user.pk:
            return Response(
                {"detail": "You cannot delete your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            self.perform_destroy(instance)
        except ProtectedError:
            return Response(
                {
                    "detail": (
                        "Cannot delete this user because they are referenced by existing "
                        "fault reports or maintenance logs."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
