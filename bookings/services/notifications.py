"""
SMS notification service.

Wraps the Twilio API so the rest of the app never touches Twilio
directly. Every send is logged as a Notification record first (status
'pending'), then updated to 'sent' or 'failed' based on the API result
— this gives us an audit trail and something for the Celery reminder
task to poll against.
"""

import logging
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone as dj_timezone
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

from bookings.models import Notification

logger = logging.getLogger(__name__)

_client = None


def _get_client():
    global _client
    if _client is None:
        _client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
    return _client


def send_appointment_confirmation(appointment):
    """Creates a Notification record and sends the confirmation SMS immediately."""
    message_body = _build_confirmation_message(appointment)
    notification = Notification.objects.create(
        business=appointment.business,
        appointment=appointment,
        type="confirmation",
        channel="sms",
        status="pending",
        scheduled_for=dj_timezone.now(),
    )
    _send_sms(notification, appointment.customer.phone, message_body)
    return notification


def schedule_appointment_reminder(appointment):
    """
    Creates a Notification record for a 24h-before reminder, but does NOT
    send it yet — this just queues it. A Celery periodic task picks up
    due reminders and actually sends them (see tasks.py).
    """
    remind_at = appointment.start_at - dj_timezone.timedelta(hours=24)

    # Don't bother scheduling a reminder for something already less than
    # 24h out — there's nothing to remind ahead of.
    if remind_at <= dj_timezone.now():
        return None

    return Notification.objects.create(
        business=appointment.business,
        appointment=appointment,
        type="reminder_24h",
        channel="sms",
        status="pending",
        scheduled_for=remind_at,
    )


def send_pending_notification(notification):
    """Used by the Celery task to actually send a queued/due notification."""
    appointment = notification.appointment
    if notification.type == "confirmation":
        body = _build_confirmation_message(appointment)
    elif notification.type == "reminder_24h":
        body = _build_reminder_message(appointment)
    elif notification.type == "cancellation":
        body = _build_cancellation_message(appointment)
    else:
        body = f"Update regarding your appointment on {appointment.start_at:%b %d at %I:%M %p}."

    _send_sms(notification, appointment.customer.phone, body)


def _send_sms(notification, to_phone, body):
    try:
        message = _get_client().messages.create(
            messaging_service_sid=settings.TWILIO_MESSAGING_SERVICE_SID,
            to=to_phone,
            body=body,
        )
        notification.status = "sent"
        notification.sent_at = dj_timezone.now()
        notification.provider_message_id = message.sid
        notification.save(update_fields=["status", "sent_at", "provider_message_id"])
    except TwilioRestException as e:
        logger.error("Twilio send failed for notification %s: %s", notification.id, e)
        notification.status = "failed"
        notification.error_message = str(e)
        notification.save(update_fields=["status", "error_message"])


def _local_start(appointment):
    """appointment.start_at is stored in UTC; convert to the business's
    local timezone so customers see the right time in their texts."""
    tz = ZoneInfo(appointment.business.timezone)
    return appointment.start_at.astimezone(tz)


def _build_confirmation_message(appointment):
    local_time = _local_start(appointment)
    return (
        f"{appointment.business.name}: You're confirmed for {appointment.service.name} "
        f"on {local_time:%b %d at %I:%M %p}. "
        f"Reply CANCEL to cancel."
    )


def _build_reminder_message(appointment):
    local_time = _local_start(appointment)
    return (
        f"{appointment.business.name}: Reminder \u2014 you have "
        f"{appointment.service.name} tomorrow at {local_time:%I:%M %p}. "
        f"Reply CANCEL to cancel."
    )


def _build_cancellation_message(appointment):
    local_time = _local_start(appointment)
    return (
        f"{appointment.business.name}: Your appointment for "
        f"{appointment.service.name} on {local_time:%b %d at %I:%M %p} "
        f"has been cancelled."
    )