from django.contrib import admin
from .models import (
    Business,
    User,
    Service,
    Staff,
    StaffService,
    AvailabilityRule,
    AvailabilityException,
    Customer,
    Appointment,
    Notification,
    AppointmentEvent,
)


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'timezone', 'is_active', 'created_at')
    search_fields = ('name', 'slug')
    list_filter = ('is_active',)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'business', 'role', 'created_at')
    list_filter = ('role', 'business')
    search_fields = ('email', 'full_name')


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ('name', 'business', 'duration_minutes', 'price_cents', 'is_active')
    list_filter = ('business', 'is_active')
    search_fields = ('name',)


@admin.register(Staff)
class StaffAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'business', 'is_active')
    list_filter = ('business', 'is_active')
    search_fields = ('full_name',)


@admin.register(StaffService)
class StaffServiceAdmin(admin.ModelAdmin):
    list_display = ('staff', 'service')
    list_filter = ('staff', 'service')


@admin.register(AvailabilityRule)
class AvailabilityRuleAdmin(admin.ModelAdmin):
    list_display = ('staff', 'day_of_week', 'start_time', 'end_time')
    list_filter = ('staff', 'day_of_week')


@admin.register(AvailabilityException)
class AvailabilityExceptionAdmin(admin.ModelAdmin):
    list_display = ('staff', 'date', 'is_available', 'start_time', 'end_time')
    list_filter = ('staff', 'is_available')


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone', 'email', 'business')
    list_filter = ('business',)
    search_fields = ('full_name', 'phone', 'email')


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('customer', 'service', 'staff', 'start_at', 'end_at', 'status', 'business')
    list_filter = ('business', 'status', 'staff')
    search_fields = ('customer__full_name', 'customer__phone')
    date_hierarchy = 'start_at'


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('appointment', 'type', 'channel', 'status', 'scheduled_for', 'sent_at')
    list_filter = ('type', 'channel', 'status')


@admin.register(AppointmentEvent)
class AppointmentEventAdmin(admin.ModelAdmin):
    list_display = ('appointment', 'event_type', 'created_at')
    list_filter = ('event_type',)