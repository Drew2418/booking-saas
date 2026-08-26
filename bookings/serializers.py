from rest_framework import serializers
from .models import Business, Service, Staff, Customer, Appointment


class BusinessPublicSerializer(serializers.ModelSerializer):
    """Public-facing business info for the booking widget (branding, etc)."""

    class Meta:
        model = Business
        fields = ["id", "name", "slug", "timezone", "logo_url", "brand_color"]


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = [
            "id", "name", "description", "duration_minutes",
            "price_cents", "is_active",
        ]


class StaffSerializer(serializers.ModelSerializer):
    class Meta:
        model = Staff
        fields = ["id", "full_name"]


class AvailableSlotSerializer(serializers.Serializer):
    """Not model-backed — just shapes a single bookable slot for the response."""
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "full_name", "phone", "email"]


class CreateAppointmentSerializer(serializers.Serializer):
    """
    Input shape for booking an appointment. Not a ModelSerializer because
    we need custom logic (find-or-create customer, re-validate slot is
    still open, wrap in a transaction) that doesn't map 1:1 to Appointment
    fields.
    """
    service_id = serializers.UUIDField()
    staff_id = serializers.UUIDField()
    start_at = serializers.DateTimeField()

    customer_full_name = serializers.CharField(max_length=255)
    customer_phone = serializers.CharField(max_length=30)
    customer_email = serializers.EmailField(required=False, allow_blank=True)


class AppointmentSerializer(serializers.ModelSerializer):
    service = ServiceSerializer(read_only=True)
    staff = StaffSerializer(read_only=True)
    customer = CustomerSerializer(read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id", "service", "staff", "customer",
            "start_at", "end_at", "status", "created_at",
        ]