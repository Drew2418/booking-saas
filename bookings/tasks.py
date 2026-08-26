from celery import shared_task
from django.utils import timezone as dj_timezone

from bookings.models import Notification
from bookings.services.notifications import send_pending_notification


@shared_task
def send_due_notifications():
    """
    Runs every minute (see celery.py beat_schedule). Finds any pending
    notification whose scheduled_for time has arrived and sends it.
    """
    due = Notification.objects.filter(
        status="pending",
        scheduled_for__lte=dj_timezone.now(),
    )
    for notification in due:
        send_pending_notification(notification)