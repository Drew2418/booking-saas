from datetime import datetime, timedelta

from django.db import transaction, IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import timezone as dj_timezone
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.generics import ListAPIView

from .models import Business, Service, Staff, Customer, Appointment
from .serializers import (
    BusinessPublicSerializer,
    ServiceSerializer,
    StaffSerializer,
    AvailableSlotSerializer,
    CreateAppointmentSerializer,
    AppointmentSerializer,
)
from .services.availability import get_available_slots
from .services.notifications import send_appointment_confirmation, schedule_appointment_reminder


def _get_business(business_slug):
    return get_object_or_404(Business, slug=business_slug, is_active=True)


class BusinessDetailView(APIView):
    """GET /api/businesses/<slug>/  — public info for the booking widget."""

    def get(self, request, business_slug):
        business = _get_business(business_slug)
        return Response(BusinessPublicSerializer(business).data)


class ServiceListView(ListAPIView):
    """GET /api/businesses/<slug>/services/"""
    serializer_class = ServiceSerializer

    def get_queryset(self):
        business = _get_business(self.kwargs["business_slug"])
        return Service.objects.filter(business=business, is_active=True)


class StaffListView(ListAPIView):
    """
    GET /api/businesses/<slug>/services/<service_id>/staff/
    Returns staff members who can perform the given service.
    """
    serializer_class = StaffSerializer

    def get_queryset(self):
        business = _get_business(self.kwargs["business_slug"])
        service = get_object_or_404(
            Service, id=self.kwargs["service_id"], business=business
        )
        return Staff.objects.filter(
            staffservice__service=service, is_active=True
        )


class AvailableSlotsView(APIView):
    """
    GET /api/businesses/<slug>/availability/
        ?service_id=<uuid>&staff_id=<uuid>&date=YYYY-MM-DD

    Returns bookable start times for that staff member / service / date.
    """

    def get(self, request, business_slug):
        business = _get_business(business_slug)

        service_id = request.query_params.get("service_id")
        staff_id = request.query_params.get("staff_id")
        date_str = request.query_params.get("date")

        if not all([service_id, staff_id, date_str]):
            return Response(
                {"detail": "service_id, staff_id, and date are all required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        service = get_object_or_404(Service, id=service_id, business=business)
        staff = get_object_or_404(Staff, id=staff_id, business=business)

        try:
            date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return Response(
                {"detail": "date must be in YYYY-MM-DD format."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        slots = get_available_slots(business, service, staff, date)

        slot_length = timedelta(
            minutes=service.duration_minutes
            + service.buffer_before_minutes
            + service.buffer_after_minutes
        )
        data = [{"start_at": s, "end_at": s + slot_length} for s in slots]

        return Response(AvailableSlotSerializer(data, many=True).data)


class CreateAppointmentView(APIView):
    """
    POST /api/businesses/<slug>/appointments/

    Books an appointment. Re-validates the slot is still open at write
    time (someone else may have grabbed it between the customer loading
    slots and submitting), and relies on the DB-level exclusion
    constraint as the final safety net against race conditions.
    """

    def post(self, request, business_slug):
        business = _get_business(business_slug)
        serializer = CreateAppointmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        service = get_object_or_404(
            Service, id=payload["service_id"], business=business
        )
        staff = get_object_or_404(
            Staff, id=payload["staff_id"], business=business
        )

        start_at = payload["start_at"]
        if dj_timezone.is_naive(start_at):
            start_at = dj_timezone.make_aware(start_at, dj_timezone.utc)

        duration = service.duration_minutes + service.buffer_before_minutes + service.buffer_after_minutes
        end_at = start_at + dj_timezone.timedelta(minutes=duration)

        # Re-check the slot hasn't been taken since the customer loaded it
        conflict_exists = Appointment.objects.filter(
            staff=staff,
            status__in=["held", "confirmed"],
            start_at__lt=end_at,
            end_at__gt=start_at,
        ).exists()

        if conflict_exists:
            return Response(
                {"detail": "This time slot is no longer available. Please choose another."},
                status=status.HTTP_409_CONFLICT,
            )

        try:
            with transaction.atomic():
                customer, _ = Customer.objects.get_or_create(
                    business=business,
                    phone=payload["customer_phone"],
                    defaults={
                        "full_name": payload["customer_full_name"],
                        "email": payload.get("customer_email", ""),
                    },
                )

                appointment = Appointment.objects.create(
                    business=business,
                    service=service,
                    staff=staff,
                    customer=customer,
                    start_at=start_at,
                    end_at=end_at,
                    status="confirmed",
                )
        except IntegrityError:
            # DB-level exclusion constraint caught a race condition
            # the pre-check above missed.
            return Response(
                {"detail": "This time slot is no longer available. Please choose another."},
                status=status.HTTP_409_CONFLICT,
            )

        # Send the confirmation SMS right away, and queue a 24h-before
        # reminder for the Celery periodic task to pick up later.
        send_appointment_confirmation(appointment)
        schedule_appointment_reminder(appointment)

        return Response(
            AppointmentSerializer(appointment).data,
            status=status.HTTP_201_CREATED,
        )