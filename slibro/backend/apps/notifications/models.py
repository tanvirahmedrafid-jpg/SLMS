from django.db import models
from django.conf import settings


class Notification(models.Model):
    class Type(models.TextChoices):
        DUE_REMINDER = 'DUE_REMINDER', 'Due Reminder'
        OVERDUE = 'OVERDUE', 'Overdue Alert'
        RESERVATION_READY = 'RESERVATION_READY', 'Reservation Ready'
        RETURN_CONFIRM = 'RETURN_CONFIRM', 'Return Confirmation'
        BORROW_CONFIRM = 'BORROW_CONFIRM', 'Borrow Confirmation'
        FINE = 'FINE', 'Fine Notice'
        ANNOUNCEMENT = 'ANNOUNCEMENT', 'Announcement'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    notif_type = models.CharField(max_length=30, choices=Type.choices, default=Type.ANNOUNCEMENT, db_index=True)
    title = models.CharField(max_length=200)
    message = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    dedup_key = models.CharField(max_length=150, null=True, blank=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.notif_type}] {self.title} -> {self.user.email}"


class Announcement(models.Model):
    title = models.CharField(max_length=200)
    body = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title
