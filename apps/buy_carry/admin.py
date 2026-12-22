from django.contrib import admin
from .models import (
    BuyCarryRequest,
    BuyCarryTripAvailability,
    BuyCarryOffer,
    BuyCarryOrder,
    BuyCarryProof,
    BuyCarryAuditLog,
)


@admin.register(BuyCarryRequest)
class BuyCarryRequestAdmin(admin.ModelAdmin):
    list_display = ('product_title', 'buyer', 'origin_country', 'destination_city', 'delivery_reward_inr', 'status', 'created_at')
    list_filter = ('status', 'category', 'origin_country')
    search_fields = ('product_title', 'buyer__email', 'destination_city')


@admin.register(BuyCarryTripAvailability)
class BuyCarryTripAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('traveler', 'origin_city', 'origin_country', 'destination_city', 'arrival_date', 'min_reward_inr', 'status')
    list_filter = ('status', 'origin_country')


@admin.register(BuyCarryOffer)
class BuyCarryOfferAdmin(admin.ModelAdmin):
    list_display = ('offer_type', 'product_title', 'buyer', 'traveler', 'total_escrow_inr', 'status', 'created_at')
    list_filter = ('offer_type', 'status')


@admin.register(BuyCarryOrder)
class BuyCarryOrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'product_title', 'buyer', 'traveler', 'total_escrow_inr', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('order_number', 'product_title', 'buyer__email', 'traveler__email')


admin.site.register(BuyCarryProof)
admin.site.register(BuyCarryAuditLog)
