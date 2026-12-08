from django.urls import path

from . import views

urlpatterns = [
    path("faults/", views.FaultListCreateView.as_view(), name="fault-list"),
    path("faults/<int:pk>/", views.FaultDetailView.as_view(), name="fault-detail"),
    path("faults/<int:pk>/status/", views.FaultStatusUpdateView.as_view(), name="fault-status-update"),
    path("analytics/summary/", views.AnalyticsSummaryView.as_view(), name="analytics-summary"),
]
