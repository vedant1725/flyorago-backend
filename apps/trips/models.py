from django.db import models
from django.conf import settings

class Trip(models.Model):
    STATUS_CHOICES = (
        ('Active', 'Active'),
        ('Completed', 'Completed'),
        ('Paused', 'Paused'),
        ('Archived', 'Archived'),
        ('Cancelled', 'Cancelled'),
    )

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='trips')
    flight_number = models.CharField(max_length=20)
    airline = models.CharField(max_length=100)
    aircraft = models.CharField(max_length=100, null=True, blank=True)
    
    from_location = models.CharField(max_length=150)
    to_location = models.CharField(max_length=150)
    from_airport = models.CharField(max_length=150, null=True, blank=True)
    to_airport = models.CharField(max_length=150, null=True, blank=True)
    
    departure_date = models.DateField()
    departure_time = models.CharField(max_length=20)
    arrival_date = models.DateField()
    arrival_time = models.CharField(max_length=20)
    duration = models.CharField(max_length=20, default='2h')
    
    terminal_from = models.CharField(max_length=20, null=True, blank=True)
    terminal_to = models.CharField(max_length=20, null=True, blank=True)
    seats = models.CharField(max_length=20, null=True, blank=True)
    
    capacity_weight = models.DecimalField(max_digits=5, decimal_places=2, default=23.00)
    available_weight = models.DecimalField(max_digits=5, decimal_places=2, default=23.00)
    price_per_kg = models.DecimalField(max_digits=10, decimal_places=2, default=10.00)
    accepted_parcel_types = models.JSONField(default=list)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Active')
    notes = models.TextField(null=True, blank=True)
    transport_type = models.CharField(max_length=50, default='Flight')
    
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.accepted_parcel_types:
            from common.media_utils import is_image_ref, persist_image_item
            if isinstance(self.accepted_parcel_types, list):
                cleaned = []
                for t in self.accepted_parcel_types:
                    if isinstance(t, str):
                        if is_image_ref(t):
                            saved_url = persist_image_item(t, subdir='parcel_images')
                            if saved_url:
                                cleaned.append(saved_url)
                        elif len(t) < 300:
                            cleaned.append(t)
                        else:
                            cleaned.append('📦 Parcel Item')
                    else:
                        cleaned.append('📦 Parcel Item')
                self.accepted_parcel_types = cleaned
            elif isinstance(self.accepted_parcel_types, str):
                if is_image_ref(self.accepted_parcel_types):
                    saved_url = persist_image_item(self.accepted_parcel_types, subdir='parcel_images')
                    self.accepted_parcel_types = [saved_url] if saved_url else ['📦 Parcel Item']
                elif len(self.accepted_parcel_types) > 300:
                    self.accepted_parcel_types = ['📦 Parcel Item']
        super().save(*args, **kwargs)

    class Meta:
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['user', '-created_at']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['airline']),
            models.Index(fields=['from_location', 'to_location']),
            models.Index(fields=['departure_date']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.flight_number}: {self.from_location} -> {self.to_location} ({self.departure_date})"
