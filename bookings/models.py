import uuid
from django.db import models
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.db.models import Q


# ============================================================
# TENANTS
# ============================================================

class Business(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    timezone = models.CharField(max_length=100, default='America/New_York')
    logo_url = models.URLField(blank=True, null=True)
    brand_color = models.CharField(max_length=20, blank=True, null=True)
    sms_sender_id = models.CharField(max_length=100, blank=True, null=True)
    stripe_account_id = models.CharField(max_length=100, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class User(models.Model):
    ROLE_CHOICES = [('owner', 'Owner'), ('admin', 'Admin'), ('staff', 'Staff')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='users')
    external_auth_id = models.CharField(max_length=255)  # Clerk/Auth0 id
    email = models.EmailField()
    full_name = models.CharField(max_length=255, blank=True, null=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='staff')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['business', 'email'], name='unique_email_per_business')
        ]

    def __str__(self):
        return self.email


# ============================================================
# SERVICES
# ============================================================

class Service(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='services')
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    duration_minutes = models.PositiveIntegerField()
    buffer_before_minutes = models.PositiveIntegerField(default=0)
    buffer_after_minutes = models.PositiveIntegerField(default=0)
    price_cents = models.PositiveIntegerField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['business'])]

    def __str__(self):
        return f"{self.name} ({self.business.name})"


# ============================================================
# STAFF / RESOURCES
# ============================================================

class Staff(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='staff_members')
    full_name = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['business'])]
        verbose_name_plural = 'staff'

    def __str__(self):
        return self.full_name


class StaffService(models.Model):
    """Join table: which staff can perform which services."""
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE)
    service = models.ForeignKey(Service, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['staff', 'service'], name='unique_staff_service')
        ]


# ============================================================
# AVAILABILITY
# ============================================================

class AvailabilityRule(models.Model):
    """Recurring weekly hours per staff member."""
    DAY_CHOICES = [
        (0, 'Sunday'), (1, 'Monday'), (2, 'Tuesday'), (3, 'Wednesday'),
        (4, 'Thursday'), (5, 'Friday'), (6, 'Saturday'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='availability_rules')
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='availability_rules')
    day_of_week = models.SmallIntegerField(choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['staff'])]


class AvailabilityException(models.Model):
    """One-off overrides: vacation days, holidays, extra hours."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='availability_exceptions')
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name='availability_exceptions')
    date = models.DateField()
    is_available = models.BooleanField()  # False = blocked all day
    start_time = models.TimeField(blank=True, null=True)
    end_time = models.TimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['staff', 'date'])]


# ============================================================
# CUSTOMERS
# ============================================================

class Customer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='customers')
    full_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['business', 'phone'], name='unique_phone_per_business')
        ]
        indexes = [models.Index(fields=['business'])]

    def __str__(self):
        return self.full_name


# ============================================================
# APPOINTMENTS
# ============================================================

class Appointment(models.Model):
    STATUS_CHOICES = [
        ('held', 'Held'),
        ('confirmed', 'Confirmed'),
        ('cancelled', 'Cancelled'),
        ('completed', 'Completed'),
        ('no_show', 'No Show'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='appointments')
    service = models.ForeignKey(Service, on_delete=models.PROTECT)
    staff = models.ForeignKey(Staff, on_delete=models.PROTECT)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT)
    start_at = models.DateTimeField()  # stored UTC by Django when USE_TZ=True
    end_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='confirmed')
    hold_expires_at = models.DateTimeField(blank=True, null=True)
    cancellation_reason = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['staff', 'start_at', 'end_at']),
            models.Index(fields=['business', 'start_at']),
        ]
        constraints = [
            # Mirrors the Postgres EXCLUDE USING gist constraint from the raw SQL:
            # prevents two held/confirmed appointments for the same staff member
            # from overlapping in time, enforced at the DB level.
            ExclusionConstraint(
                name='no_overlapping_appointments',
                expressions=[
                    ('staff', RangeOperators.EQUAL),
                    (models.Func('start_at', 'end_at', function='tstzrange'), RangeOperators.OVERLAPS),
                ],
                condition=Q(status__in=['held', 'confirmed']),
            ),
        ]

    def __str__(self):
        return f"{self.customer.full_name} - {self.service.name} @ {self.start_at}"


# ============================================================
# NOTIFICATIONS
# ============================================================

class Notification(models.Model):
    TYPE_CHOICES = [
        ('confirmation', 'Confirmation'),
        ('reminder_24h', 'Reminder (24h)'),
        ('cancellation', 'Cancellation'),
    ]
    CHANNEL_CHOICES = [('sms', 'SMS'), ('email', 'Email')]
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('sent', 'Sent'),
        ('failed', 'Failed'),
        ('delivered', 'Delivered'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name='notifications')
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='notifications')
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    channel = models.CharField(max_length=10, choices=CHANNEL_CHOICES, default='sms')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    scheduled_for = models.DateTimeField()
    sent_at = models.DateTimeField(blank=True, null=True)
    provider_message_id = models.CharField(max_length=100, blank=True, null=True)  # Twilio SID
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['scheduled_for'], name='idx_notif_scheduled',
                         condition=Q(status='pending'), opclasses=[]),
        ]


# ============================================================
# AUDIT
# ============================================================

class AppointmentEvent(models.Model):
    EVENT_CHOICES = [
        ('created', 'Created'),
        ('rescheduled', 'Rescheduled'),
        ('cancelled', 'Cancelled'),
        ('reminder_sent', 'Reminder Sent'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name='events')
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES)
    metadata = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)