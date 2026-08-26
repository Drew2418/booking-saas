import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "booking_saas.settings")

app = Celery("booking_saas")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Poll for due notifications every minute — cheap query (indexed on
# scheduled_for, filtered to status='pending') and keeps reminder
# timing accurate to within a minute.
app.conf.beat_schedule = {
    "send-due-notifications": {
        "task": "bookings.tasks.send_due_notifications",
        "schedule": crontab(minute="*"),
    },
}