from django.urls import path
from . import views

app_name = "bookings"

urlpatterns = [
    path(
        "businesses/<slug:business_slug>/",
        views.BusinessDetailView.as_view(),
        name="business-detail",
    ),
    path(
        "businesses/<slug:business_slug>/services/",
        views.ServiceListView.as_view(),
        name="service-list",
    ),
    path(
        "businesses/<slug:business_slug>/services/<uuid:service_id>/staff/",
        views.StaffListView.as_view(),
        name="staff-list",
    ),
    path(
        "businesses/<slug:business_slug>/availability/",
        views.AvailableSlotsView.as_view(),
        name="availability",
    ),
    path(
        "businesses/<slug:business_slug>/appointments/",
        views.CreateAppointmentView.as_view(),
        name="create-appointment",
    ),
]