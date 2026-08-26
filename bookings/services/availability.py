"""
Availability / slot calculation logic.

Given a business, a service, a staff member, and a date, this module
figures out which time slots are actually bookable — combining:

1. The staff member's recurring weekly hours (AvailabilityRule)
2. Any one-off overrides for that date (AvailabilityException)
3. Existing appointments that are already held/confirmed (to avoid overlap)
4. The service's duration + buffer time (so back-to-back bookings
   leave the right gap)

Everything is computed in the BUSINESS's timezone, then converted to
UTC for storage/comparison against the DB (which stores UTC via
Django's USE_TZ=True).
"""

from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo

from django.utils import timezone as dj_timezone

from bookings.models import AvailabilityRule, AvailabilityException, Appointment


def get_available_slots(business, service, staff, date):
    """
    Returns a list of bookable start-time datetimes (timezone-aware, UTC)
    for the given staff member, service, and calendar date.

    `date` should be a plain datetime.date in the business's local calendar
    (i.e. "August 25th" as the business understands it, not UTC-shifted).
    """
    tz = ZoneInfo(business.timezone)

    working_windows = _get_working_windows(staff, date, tz)
    if not working_windows:
        return []

    slot_length = timedelta(
        minutes=service.duration_minutes
        + service.buffer_before_minutes
        + service.buffer_after_minutes
    )

    existing_appointments = _get_existing_appointments(staff, date, tz)

    candidate_slots = []
    for window_start, window_end in working_windows:
        candidate_slots.extend(
            _generate_candidates(window_start, window_end, slot_length)
        )

    available = [
        slot for slot in candidate_slots
        if not _overlaps_any(slot, slot + slot_length, existing_appointments)
    ]

    # Don't offer slots that have already passed (relevant for "today")
    now = dj_timezone.now()
    available = [slot for slot in available if slot > now]

    return available


def _get_working_windows(staff, date, tz):
    """
    Returns a list of (start, end) tuples in UTC representing the staff
    member's working hours for this specific date, after applying any
    exceptions on top of the recurring weekly rules.
    """
    # Check for a full-day or partial-day exception first — exceptions
    # always take precedence over the recurring weekly rule.
    exception = AvailabilityException.objects.filter(
        staff=staff, date=date
    ).first()

    if exception:
        if not exception.is_available:
            return []  # blocked all day (e.g. vacation, holiday)
        if exception.start_time and exception.end_time:
            return [_to_utc_window(date, exception.start_time, exception.end_time, tz)]
        # is_available=True with no times set means "use normal hours"
        # falls through to the recurring rule lookup below

    day_of_week = date.weekday()
    # Python's date.weekday(): Monday=0 ... Sunday=6
    # Our model's day_of_week: Sunday=0 ... Saturday=6 (matches SQL convention)
    django_day_of_week = (day_of_week + 1) % 7

    rules = AvailabilityRule.objects.filter(
        staff=staff, day_of_week=django_day_of_week
    )

    return [
        _to_utc_window(date, rule.start_time, rule.end_time, tz)
        for rule in rules
    ]


def _to_utc_window(date, start_time, end_time, tz):
    """Combine a date + local time-of-day into a UTC-aware datetime pair."""
    local_start = datetime.combine(date, start_time, tzinfo=tz)
    local_end = datetime.combine(date, end_time, tzinfo=tz)
    return local_start.astimezone(ZoneInfo("UTC")), local_end.astimezone(ZoneInfo("UTC"))


def _generate_candidates(window_start, window_end, slot_length, step_minutes=15):
    """
    Generate candidate start times within a window, stepped by
    `step_minutes` (e.g. offer a slot every 15 min), as long as the
    full slot (including buffers) fits before window_end.
    """
    slots = []
    cursor = window_start
    step = timedelta(minutes=step_minutes)

    while cursor + slot_length <= window_end:
        slots.append(cursor)
        cursor += step

    return slots


def _get_existing_appointments(staff, date, tz):
    """
    Pulls held/confirmed appointments for this staff member that could
    possibly overlap with the given local date (widened by a day on
    each side to safely catch timezone-boundary edge cases).
    """
    local_midnight = datetime.combine(date, time.min, tzinfo=tz)
    range_start = (local_midnight - timedelta(days=1)).astimezone(ZoneInfo("UTC"))
    range_end = (local_midnight + timedelta(days=2)).astimezone(ZoneInfo("UTC"))

    appointments = Appointment.objects.filter(
        staff=staff,
        status__in=["held", "confirmed"],
        start_at__lt=range_end,
        end_at__gt=range_start,
    )
    return [(a.start_at, a.end_at) for a in appointments]


def _overlaps_any(slot_start, slot_end, existing_appointments):
    for existing_start, existing_end in existing_appointments:
        if slot_start < existing_end and slot_end > existing_start:
            return True
    return False