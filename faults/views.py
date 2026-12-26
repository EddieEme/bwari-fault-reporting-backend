from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import User
from core.permissions import IsLEAOfficer, IsLEAOfficerOrSuperAdmin, IsSchoolAdmin
from .models import FaultReport
from .serializers import FaultReportCreateSerializer, FaultReportSerializer, FaultStatusUpdateSerializer


class FaultListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/faults/  -- UC-03 (School Admin, own school) / UC-04 & UC-05
                              (LEA Officer & System Admin, district-wide + filters)
    POST /api/v1/faults/  -- UC-02, School Administrator only
    """

    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        return FaultReportCreateSerializer if self.request.method == "POST" else FaultReportSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated(), IsSchoolAdmin()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = FaultReport.objects.select_related("school", "reported_by").prefetch_related("logs__updated_by")

        if user.role == User.Role.SCHOOL_ADMIN:
            qs = qs.filter(school_id=user.school_id)
        # LEA officers and System Admins see every school (UC-04/UC-05).

        params = self.request.query_params
        if district := params.get("district"):
            qs = qs.filter(school__district=district)
        if category := params.get("category"):
            qs = qs.filter(category=category.upper())
        if severity := params.get("severity"):
            qs = qs.filter(urgency=severity.upper())
        if status_param := params.get("status"):
            qs = qs.filter(status=status_param.upper())
        if search := params.get("search"):
            qs = qs.filter(
                Q(ticket_id__icontains=search)
                | Q(facility_location__icontains=search)
                | Q(description__icontains=search)
                | Q(school__name__icontains=search)
            )
        return qs


class FaultDetailView(generics.RetrieveAPIView):
    """GET /api/v1/faults/:id/"""

    serializer_class = FaultReportSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = FaultReport.objects.select_related("school", "reported_by").prefetch_related("logs__updated_by")
        if user.role == User.Role.SCHOOL_ADMIN:
            qs = qs.filter(school_id=user.school_id)
        return qs


class FaultStatusUpdateView(APIView):
    """PATCH /api/v1/faults/:id/status/ -- UC-06, Bwari LEA Officer only."""

    permission_classes = [permissions.IsAuthenticated, IsLEAOfficer]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def patch(self, request, pk):
        fault = get_object_or_404(FaultReport, pk=pk)
        serializer = FaultStatusUpdateSerializer(
            data=request.data, context={"request": request, "fault": fault}
        )
        serializer.is_valid(raise_exception=True)
        updated_fault = serializer.save()
        return Response(FaultReportSerializer(updated_fault, context={"request": request}).data)


class AnalyticsSummaryView(APIView):
    """
    GET /api/v1/analytics/summary/ -- UC-07 Generate Visual Infrastructure
    Analytics. Restricted to Bwari LEA Officers / System Administrators, since
    it aggregates data across every school in the council.
    """

    permission_classes = [permissions.IsAuthenticated, IsLEAOfficerOrSuperAdmin]

    def get(self, request):
        qs = FaultReport.objects.all()
        total = qs.count()
        open_qs = qs.exclude(status__in=["RESOLVED", "REJECTED"])
        resolved_qs = qs.filter(status="RESOLVED")

        by_category = dict(qs.values_list("category").annotate(c=Count("id")).values_list("category", "c"))
        by_status = dict(qs.values_list("status").annotate(c=Count("id")).values_list("status", "c"))
        by_district = dict(
            qs.values_list("school__district")
            .annotate(c=Count("id"))
            .values_list("school__district", "c")
        )

        # Computed in Python rather than as a SQL aggregate: SQLite has no
        # native DurationField EXTRACT support, and this dataset (one LEA's
        # ticket volume) is small enough that this is negligible overhead.
        resolution_days = [
            (f.updated_at - f.created_at).total_seconds() / 86400 for f in resolved_qs.only("created_at", "updated_at")
        ]
        avg_days = sum(resolution_days) / len(resolution_days) if resolution_days else None

        return Response(
            {
                "totalTickets": total,
                "openTickets": open_qs.count(),
                "criticalOpen": open_qs.filter(urgency="CRITICAL").count(),
                "resolvedTickets": resolved_qs.count(),
                "avgResolutionDays": round(avg_days) if avg_days else 0,
                "byCategory": by_category,
                "byDistrict": by_district,
                "byStatus": by_status,
            }
        )
