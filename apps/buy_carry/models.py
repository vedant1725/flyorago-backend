import uuid
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator


class BuyCarryRequest(models.Model):
    """Buyer-initiated request: 'I am in India (or destination) and want a traveler to buy & bring this item.'"""

    CATEGORY_CHOICES = (
        ('ELECTRONICS', 'Electronics & Gadgets'),
        ('COSMETICS', 'Cosmetics & Skincare'),
        ('FASHION', 'Fashion & Footwear'),
        ('MEDICINE', 'OTC / Wellness (Non-Restricted)'),
        ('FOOD_SNACKS', 'Packaged Food & Chocolates'),
        ('LUXURY', 'Duty-Free & Luxury'),
        ('OTHER', 'Other'),
    )

    CURRENCY_CHOICES = (
        ('INR', 'INR'),
        ('USD', 'USD'),
        ('AED', 'AED'),
        ('GBP', 'GBP'),
        ('EUR', 'EUR'),
        ('CAD', 'CAD'),
        ('AUD', 'AUD'),
    )

    STATUS_CHOICES = (
        ('OPEN', 'Open for Offers'),
        ('MATCHED', 'Offer Accepted'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
        ('EXPIRED', 'Expired'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='buy_carry_requests',
    )
    product_title = models.CharField(max_length=200)
    product_url = models.URLField(max_length=600, blank=True)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default='OTHER')
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)])

    estimated_item_price = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('1.00'))]
    )
    currency = models.CharField(max_length=10, default='USD')
    estimated_item_price_inr = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('100.00'))]
    )
    delivery_reward_inr = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('200.00'))],
        help_text='Reward in INR the buyer is willing to pay the traveler.',
    )

    origin_country = models.CharField(max_length=100, db_index=True)
    origin_city = models.CharField(max_length=100, blank=True)
    destination_city = models.CharField(max_length=100, db_index=True)
    destination_country = models.CharField(max_length=100, default='India')
    needed_by_date = models.DateField(db_index=True)
    notes = models.TextField(blank=True, max_length=1500)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='OPEN', db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'origin_country', 'destination_city']),
            models.Index(fields=['buyer', 'status']),
        ]

    def __str__(self):
        return f"Request({self.product_title} | {self.origin_country} -> {self.destination_city} | ₹{self.delivery_reward_inr})"


class BuyCarryTripAvailability(models.Model):
    """Traveler-initiated listing: 'I am flying from Foreign to India and can buy & carry items.'"""

    STATUS_CHOICES = (
        ('ACTIVE', 'Active'),
        ('PAUSED', 'Paused'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    traveler = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='buy_carry_availabilities',
    )
    origin_country = models.CharField(max_length=100, db_index=True)
    origin_city = models.CharField(max_length=100)
    destination_city = models.CharField(max_length=100, db_index=True)
    destination_country = models.CharField(max_length=100, default='India')

    departure_date = models.DateField()
    arrival_date = models.DateField(db_index=True)
    flight_number = models.CharField(max_length=30, blank=True)

    max_item_budget_inr = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('500.00'))],
        help_text='Maximum item value in INR the traveler is comfortable purchasing.',
    )
    min_reward_inr = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('200.00'))],
        help_text='Minimum delivery reward in INR expected by the traveler.',
    )
    available_weight_kg = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal('5.00'),
        validators=[MinValueValidator(Decimal('0.50')), MaxValueValidator(Decimal('40.00'))],
    )
    accepted_categories = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True, max_length=1000)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE', db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['arrival_date', '-created_at']
        indexes = [
            models.Index(fields=['status', 'origin_country', 'destination_city']),
        ]

    def __str__(self):
        return f"TravelerAvail({self.origin_city}, {self.origin_country} -> {self.destination_city} on {self.arrival_date})"


class BuyCarryOffer(models.Model):
    """
    Proposal linking a Buyer & Traveler:
    - Either Traveler responds to a BuyCarryRequest (offer_type='TRAVELER_OFFER')
    - Or Buyer sends a direct request to a BuyCarryTripAvailability (offer_type='BUYER_DIRECT_REQUEST')
    """

    OFFER_TYPE_CHOICES = (
        ('TRAVELER_OFFER', 'Traveler Offer on Buyer Request'),
        ('BUYER_DIRECT_REQUEST', 'Buyer Request on Traveler Availability'),
    )

    STATUS_CHOICES = (
        ('PENDING', 'Pending'),
        ('ACCEPTED', 'Accepted'),
        ('REJECTED', 'Rejected'),
        ('WITHDRAWN', 'Withdrawn'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    offer_type = models.CharField(max_length=30, choices=OFFER_TYPE_CHOICES, default='TRAVELER_OFFER')

    request = models.ForeignKey(
        BuyCarryRequest,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='offers',
    )
    availability = models.ForeignKey(
        BuyCarryTripAvailability,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='direct_requests',
    )

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='buy_carry_buyer_offers',
    )
    traveler = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='buy_carry_traveler_offers',
    )

    # Item details (copied or specified for direct requests)
    product_title = models.CharField(max_length=200)
    product_url = models.URLField(max_length=600, blank=True)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(20)])

    quoted_item_price_inr = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('100.00'))]
    )
    delivery_reward_inr = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('200.00'))]
    )
    platform_fee_inr = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_escrow_inr = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))

    estimated_delivery_date = models.DateField()
    flight_number = models.CharField(max_length=30, blank=True)
    message = models.TextField(blank=True, max_length=1000)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING', db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['buyer', 'status']),
            models.Index(fields=['traveler', 'status']),
        ]

    def __str__(self):
        return f"Offer({self.offer_type} | {self.product_title} | ₹{self.total_escrow_inr} | {self.status})"


class BuyCarryOrder(models.Model):
    """Escrow-protected active Buy & Carry order."""

    STATUS_CHOICES = (
        ('AWAITING_PAYMENT', 'Awaiting Escrow Payment'),
        ('ESCROW_LOCKED', 'Escrow Locked'),
        ('PURCHASED', 'Item Purchased & Receipt Uploaded'),
        ('IN_TRANSIT', 'In Transit'),
        ('COMPLETED', 'Delivered & Paid Out'),
        ('DISPUTED', 'Disputed'),
        ('REFUNDED', 'Refunded to Buyer'),
        ('CANCELLED', 'Cancelled'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_number = models.CharField(max_length=24, unique=True, db_index=True)
    offer = models.OneToOneField(BuyCarryOffer, on_delete=models.PROTECT, related_name='order')
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='buy_carry_orders_as_buyer')
    traveler = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='buy_carry_orders_as_traveler')

    product_title = models.CharField(max_length=200)
    product_url = models.URLField(max_length=600, blank=True)
    origin_country = models.CharField(max_length=100)
    destination_city = models.CharField(max_length=100)
    flight_number = models.CharField(max_length=30, blank=True)
    estimated_delivery_date = models.DateField()

    item_amount_inr = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_reward_inr = models.DecimalField(max_digits=12, decimal_places=2)
    platform_fee_inr = models.DecimalField(max_digits=12, decimal_places=2)
    total_escrow_inr = models.DecimalField(max_digits=12, decimal_places=2)

    payment_reference = models.CharField(max_length=120, blank=True, db_index=True)
    razorpay_order_id = models.CharField(max_length=120, blank=True, db_index=True)
    idempotency_key = models.CharField(max_length=120, unique=True, null=True, blank=True)

    otp_hash = models.CharField(max_length=128, blank=True)
    buyer_otp_code = models.CharField(max_length=6, blank=True)
    otp_attempts = models.PositiveSmallIntegerField(default=0)
    otp_generated_at = models.DateTimeField(null=True, blank=True)

    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default='AWAITING_PAYMENT', db_index=True)
    dispute_reason = models.TextField(blank=True)
    resolution_notes = models.TextField(blank=True)

    escrow_locked_at = models.DateTimeField(null=True, blank=True)
    purchased_at = models.DateTimeField(null=True, blank=True)
    in_transit_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['buyer', 'status']),
            models.Index(fields=['traveler', 'status']),
        ]

    def __str__(self):
        return f"{self.order_number} ({self.status})"


class BuyCarryProof(models.Model):
    """Receipt, item photo, packed luggage, or handover proof."""

    PROOF_TYPE_CHOICES = (
        ('PURCHASE_RECEIPT', 'Store Purchase Receipt'),
        ('ITEM_PHOTO', 'Unboxed Item Photo'),
        ('PACKED_LUGGAGE', 'Packed Luggage Photo'),
        ('HANDOVER_PROOF', 'Delivery Handover Proof'),
        ('DISPUTE_EVIDENCE', 'Dispute Evidence'),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(BuyCarryOrder, on_delete=models.CASCADE, related_name='proofs')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    proof_type = models.CharField(max_length=30, choices=PROOF_TYPE_CHOICES)
    image = models.ImageField(upload_to='buy_carry_proofs/%Y/%m/', blank=True, null=True)
    external_url = models.URLField(max_length=600, blank=True)
    caption = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class BuyCarryAuditLog(models.Model):
    """Immutable compliance & state-transition log."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(BuyCarryOrder, on_delete=models.CASCADE, related_name='audit_logs')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(max_length=24)
    action = models.CharField(max_length=60)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
