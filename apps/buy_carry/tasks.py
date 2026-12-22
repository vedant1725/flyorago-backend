from celery import shared_task
from django.utils import timezone


@shared_task(name='buy_carry.expire_stale_requests')
def expire_stale_requests():
    """Mark open Buy & Carry requests past their needed_by_date as EXPIRED."""
    from .models import BuyCarryRequest, BuyCarryTripAvailability

    today = timezone.localdate()
    expired_reqs = BuyCarryRequest.objects.filter(status='OPEN', needed_by_date__lt=today).update(status='EXPIRED')
    expired_avail = BuyCarryTripAvailability.objects.filter(status='ACTIVE', arrival_date__lt=today).update(status='COMPLETED')
    return {'expired_requests': expired_reqs, 'completed_availabilities': expired_avail}
