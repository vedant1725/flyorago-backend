from django.db import models
from django.conf import settings

class Notification(models.Model):
    TYPE_CHOICES = (
        ('booking', 'Booking Update'),
        ('shipment', 'Shipment Log'),
        ('wallet', 'Wallet Transaction'),
        ('system', 'System Notice'),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='system')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['user', 'is_read']),
        ]

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new:
            try:
                from channels.layers import get_channel_layer
                from asgiref.sync import async_to_sync
                channel_layer = get_channel_layer()
                if channel_layer:
                    async_to_sync(channel_layer.group_send)(
                        f"user_{self.user_id}_notifications",
                        {
                            "type": "send_notification",
                            "notification_id": self.id,
                            "title": self.title,
                            "message": self.message,
                            "category": self.type,
                            "is_read": self.is_read,
                        }
                    )
            except Exception as e:
                pass
            try:
                from .push import send_expo_push_async
                send_expo_push_async(
                    user_id=self.user_id,
                    title=self.title,
                    body=self.message,
                    data={
                        "notification_id": self.id,
                        "type": self.type,
                    },
                )
            except Exception:
                pass

    def __str__(self):
        return f"Notif for {self.user.email}: {self.title} (Read: {self.is_read})"


class EmailLog(models.Model):
    STATUS_CHOICES = (
        ('QUEUED', 'Queued'),
        ('SENDING', 'Sending'),
        ('SENT', 'Sent'),
        ('FAILED', 'Failed'),
        ('RETRYING', 'Retrying'),
        ('PREVIEW', 'Preview'),
    )

    recipient = models.EmailField(max_length=255)
    template = models.CharField(max_length=100)
    subject = models.CharField(max_length=255)
    event = models.CharField(max_length=100, default='general')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='QUEUED')
    provider = models.CharField(max_length=50, default='Resend')
    message_id = models.CharField(max_length=255, blank=True, null=True)
    idempotency_key = models.CharField(max_length=255, db_index=True, blank=True, null=True)
    error = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['recipient']),
        ]


class DevicePushToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='push_tokens',
    )
    token = models.CharField(max_length=255, unique=True)
    platform = models.CharField(max_length=20, default='android')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['user', 'is_active']),
        ]

    def __str__(self):
        return f"{self.user_id} ({self.platform}): {self.token[:24]}..."

    def __str__(self):
        return f"EmailLog ({self.status}) -> {self.recipient} [{self.template}]"

