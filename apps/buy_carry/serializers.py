from decimal import Decimal
from django.utils import timezone
from rest_framework import serializers

from .models import (
    BuyCarryRequest,
    BuyCarryTripAvailability,
    BuyCarryOffer,
    BuyCarryOrder,
    BuyCarryProof,
    BuyCarryAuditLog,
)
from .fx import convert_to_inr

PROHIBITED_KEYWORDS = {
    'weapon', 'gun', 'ammo', 'ammunition', 'explosive', 'firearm', 'knife',
    'narcotic', 'cocaine', 'heroin', 'marijuana', 'weed', 'cannabis', 'lsd',
    'steroid', 'prescription', 'tramadol', 'alprazolam', 'drone', 'gold bar',
    'currency notes', 'counterfeit', 'lithium battery bulk', 'vape', 'e-cigarette',
}


def validate_no_prohibited_items(text: str) -> None:
    lowered = (text or '').lower()
    for kw in PROHIBITED_KEYWORDS:
        if kw in lowered:
            raise serializers.ValidationError(
                f"Item contains restricted/prohibited keyword ('{kw}') not permitted under aviation/customs policy."
            )


class UserSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.SerializerMethodField()
    kyc_verified = serializers.SerializerMethodField()

    def get_full_name(self, obj):
        name = f"{getattr(obj, 'first_name', '')} {getattr(obj, 'last_name', '')}".strip()
        return name or obj.email.split('@')[0]

    def get_kyc_verified(self, obj):
        profile = getattr(obj, 'profile', None)
        return bool(profile and getattr(profile, 'kyc_status', '') == 'APPROVED')


class BuyCarryRequestSerializer(serializers.ModelSerializer):
    buyer_info = UserSummarySerializer(source='buyer', read_only=True)
    offers_count = serializers.IntegerField(source='offers.count', read_only=True)

    class Meta:
        model = BuyCarryRequest
        fields = [
            'id', 'buyer', 'buyer_info', 'product_title', 'product_url',
            'category', 'quantity', 'estimated_item_price', 'currency',
            'estimated_item_price_inr', 'delivery_reward_inr',
            'origin_country', 'origin_city', 'destination_city', 'destination_country',
            'needed_by_date', 'notes', 'status', 'offers_count',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'buyer', 'estimated_item_price_inr', 'status', 'created_at', 'updated_at']
        extra_kwargs = {
            'estimated_item_price_inr': {'required': False},
        }

    def validate(self, attrs):
        validate_no_prohibited_items(
            f"{attrs.get('product_title', '')} {attrs.get('notes', '')}"
        )
        needed_by = attrs.get('needed_by_date')
        if needed_by and needed_by < timezone.localdate():
            raise serializers.ValidationError({'needed_by_date': 'Needed-by date cannot be in the past.'})
        # Always compute live INR value from foreign price & currency
        if 'estimated_item_price' in attrs and 'currency' in attrs:
            attrs['estimated_item_price_inr'] = convert_to_inr(
                attrs['estimated_item_price'], attrs['currency']
            )
        return attrs


class BuyCarryTripAvailabilitySerializer(serializers.ModelSerializer):
    traveler_info = UserSummarySerializer(source='traveler', read_only=True)
    requests_count = serializers.IntegerField(source='direct_requests.count', read_only=True)

    class Meta:
        model = BuyCarryTripAvailability
        fields = [
            'id', 'traveler', 'traveler_info', 'origin_country', 'origin_city',
            'destination_city', 'destination_country', 'departure_date', 'arrival_date',
            'flight_number', 'max_item_budget_inr', 'min_reward_inr',
            'available_weight_kg', 'accepted_categories', 'notes', 'status',
            'requests_count', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'traveler', 'status', 'created_at', 'updated_at']

    def validate(self, attrs):
        dep = attrs.get('departure_date')
        arr = attrs.get('arrival_date')
        if dep and dep < timezone.localdate():
            raise serializers.ValidationError({'departure_date': 'Departure date cannot be in the past.'})
        if dep and arr and arr < dep:
            raise serializers.ValidationError({'arrival_date': 'Arrival date cannot be earlier than departure date.'})
        return attrs


class BuyCarryOfferSerializer(serializers.ModelSerializer):
    buyer_info = UserSummarySerializer(source='buyer', read_only=True)
    traveler_info = UserSummarySerializer(source='traveler', read_only=True)

    class Meta:
        model = BuyCarryOffer
        fields = [
            'id', 'offer_type', 'request', 'availability', 'buyer', 'buyer_info',
            'traveler', 'traveler_info', 'product_title', 'product_url', 'quantity',
            'quoted_item_price_inr', 'delivery_reward_inr', 'platform_fee_inr',
            'total_escrow_inr', 'estimated_delivery_date', 'flight_number',
            'message', 'status', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'offer_type', 'buyer', 'traveler', 'platform_fee_inr',
            'total_escrow_inr', 'status', 'created_at', 'updated_at',
        ]


class CreateTravelerOfferSerializer(serializers.Serializer):
    quoted_item_price_inr = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('100.00'))
    delivery_reward_inr = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('200.00'))
    estimated_delivery_date = serializers.DateField()
    flight_number = serializers.CharField(max_length=30, required=False, allow_blank=True, default='')
    message = serializers.CharField(max_length=1000, required=False, allow_blank=True, default='')


class CreateDirectRequestSerializer(serializers.Serializer):
    product_title = serializers.CharField(max_length=200)
    product_url = serializers.URLField(max_length=600, required=False, allow_blank=True, default='')
    quantity = serializers.IntegerField(min_value=1, max_value=20, default=1)
    quoted_item_price_inr = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('100.00'))
    delivery_reward_inr = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('200.00'))
    message = serializers.CharField(max_length=1000, required=False, allow_blank=True, default='')

    def validate(self, attrs):
        validate_no_prohibited_items(f"{attrs.get('product_title', '')} {attrs.get('message', '')}")
        return attrs


class BuyCarryProofSerializer(serializers.ModelSerializer):
    class Meta:
        model = BuyCarryProof
        fields = ['id', 'order', 'uploaded_by', 'proof_type', 'image', 'external_url', 'caption', 'created_at']
        read_only_fields = ['id', 'order', 'uploaded_by', 'created_at']


class BuyCarryAuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = BuyCarryAuditLog
        fields = ['id', 'from_status', 'to_status', 'action', 'metadata', 'created_at']


class BuyCarryOrderSerializer(serializers.ModelSerializer):
    buyer_info = UserSummarySerializer(source='buyer', read_only=True)
    traveler_info = UserSummarySerializer(source='traveler', read_only=True)
    proofs = BuyCarryProofSerializer(many=True, read_only=True)
    audit_logs = BuyCarryAuditLogSerializer(many=True, read_only=True)
    buyer_handover_otp = serializers.SerializerMethodField()

    class Meta:
        model = BuyCarryOrder
        fields = [
            'id', 'order_number', 'offer', 'buyer', 'buyer_info',
            'traveler', 'traveler_info', 'product_title', 'product_url',
            'origin_country', 'destination_city', 'flight_number',
            'estimated_delivery_date', 'item_amount_inr', 'delivery_reward_inr',
            'platform_fee_inr', 'total_escrow_inr', 'payment_reference',
            'razorpay_order_id', 'status', 'buyer_handover_otp',
            'dispute_reason', 'resolution_notes',
            'escrow_locked_at', 'purchased_at', 'in_transit_at', 'completed_at',
            'proofs', 'audit_logs', 'created_at', 'updated_at',
        ]
        read_only_fields = fields

    def get_buyer_handover_otp(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user and user.is_authenticated and user.id == obj.buyer_id and obj.status == 'IN_TRANSIT':
            return obj.buyer_otp_code or None
        return None


class VerifyPaymentSerializer(serializers.Serializer):
    payment_reference = serializers.CharField(max_length=120)
    razorpay_order_id = serializers.CharField(max_length=120, required=False, allow_blank=True, default='')
    razorpay_signature = serializers.CharField(max_length=256, required=False, allow_blank=True, default='')
    use_wallet = serializers.BooleanField(default=False)


class CompleteOrderOTPSerializer(serializers.Serializer):
    otp = serializers.RegexField(regex=r'^\d{6}$', error_messages={'invalid': 'OTP must be a 6-digit code.'})


class DisputeOrderSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=1500, min_length=10)


class AdminResolveDisputeSerializer(serializers.Serializer):
    resolution = serializers.ChoiceField(choices=['REFUND_BUYER', 'RELEASE_TRAVELER'])
    notes = serializers.CharField(max_length=1500, required=False, allow_blank=True, default='')
