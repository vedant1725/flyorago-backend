from rest_framework import serializers
from .models import Trip

class TripSerializer(serializers.ModelSerializer):
    bookings_count = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()
    traveler_name = serializers.SerializerMethodField()
    traveler_email = serializers.CharField(source='user.email', read_only=True)
    traveler_id = serializers.IntegerField(source='user.id', read_only=True)
    traveler_avatar = serializers.SerializerMethodField()
    parcel_images = serializers.SerializerMethodField()
    receiver_name = serializers.SerializerMethodField()
    receiver_phone = serializers.SerializerMethodField()
    receiver_address = serializers.SerializerMethodField()

    class Meta:
        model = Trip
        fields = (
            'id', 'user', 'flight_number', 'airline', 'aircraft',
            'from_location', 'to_location', 'from_airport', 'to_airport',
            'departure_date', 'departure_time', 'arrival_date', 'arrival_time',
            'duration', 'terminal_from', 'terminal_to', 'seats', 'notes',
            'receiver_name', 'receiver_phone', 'receiver_address',
            'capacity_weight', 'available_weight', 'price_per_kg', 'accepted_parcel_types', 'parcel_images', 'status', 'created_at',
            'bookings_count', 'progress', 'traveler_name', 'traveler_email', 'traveler_id', 'traveler_avatar'
        )
        read_only_fields = ('id', 'created_at', 'available_weight')

    def get_traveler_name(self, obj) -> str:
        if not obj.user:
            return "Traveler"
        name = f"{obj.user.first_name} {obj.user.last_name}".strip()
        return name or (obj.user.email.split('@')[0] if obj.user.email else "Traveler")

    def get_traveler_avatar(self, obj) -> str:
        from common.media_utils import get_user_avatar_url
        return get_user_avatar_url(obj.user, request=self.context.get('request'))

    accepted_parcel_types = serializers.SerializerMethodField()

    def get_accepted_parcel_types(self, obj) -> list:
        from common.media_utils import is_image_ref, resolve_media_url
        raw = getattr(obj, 'accepted_parcel_types', None)
        if not raw:
            return []
        request = self.context.get('request')
        if isinstance(raw, list):
            result = []
            for t in raw:
                if isinstance(t, str):
                    if (t.startswith('http://') or t.startswith('https://') or t.startswith('/media/') or t.startswith('media/')) and len(t) < 1000:
                        resolved = resolve_media_url(t, request=request)
                        if resolved:
                            result.append(resolved)
                    elif not t.startswith('data:image') and len(t) < 300:
                        result.append(t)
                    else:
                        result.append('📦 Parcel Item')
                else:
                    result.append('📦 Parcel Item')
            return result
        if isinstance(raw, str):
            if (raw.startswith('http://') or raw.startswith('https://') or raw.startswith('/media/') or raw.startswith('media/')) and len(raw) < 1000:
                resolved = resolve_media_url(raw, request=request)
                return [resolved] if resolved else []
            if not is_image_ref(raw) and len(raw) < 300:
                return [raw]
        return ['📦 Parcel Item']

    def _parse_receiver_notes(self, obj) -> dict:
        raw = getattr(obj, 'notes', None)
        if raw and isinstance(raw, str):
            try:
                import json
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
        return {}

    def get_receiver_name(self, obj) -> str:
        notes = self._parse_receiver_notes(obj)
        name = (notes.get('receiver_name') or notes.get('receiverName') or '').strip()
        if name:
            return name
        tf = (getattr(obj, 'terminal_from', None) or '').strip()
        return '' if tf in ('', 'N/A', 'Receiver') else tf

    def get_receiver_phone(self, obj) -> str:
        notes = self._parse_receiver_notes(obj)
        phone = (notes.get('receiver_phone') or notes.get('receiverPhone') or '').strip()
        if phone:
            return phone
        tt = (getattr(obj, 'terminal_to', None) or '').strip()
        return '' if tt in ('', 'N/A') else tt

    def get_receiver_address(self, obj) -> str:
        notes = self._parse_receiver_notes(obj)
        addr = (notes.get('receiver_address') or notes.get('receiverAddress') or '').strip()
        return addr or (getattr(obj, 'to_location', None) or '').strip()

    def get_parcel_images(self, obj) -> list:
        from common.media_utils import extract_valid_image_urls
        return extract_valid_image_urls(getattr(obj, 'accepted_parcel_types', None), request=self.context.get('request'))

    def get_bookings_count(self, obj) -> int:
        if hasattr(obj, 'bookings_count_annotated'):
            return obj.bookings_count_annotated
        if not hasattr(obj, 'bookings'):
            return 0
        return obj.bookings.exclude(status__in=['REJECTED', 'CANCELLED']).count()

    def get_progress(self, obj) -> int:
        cap = float(obj.capacity_weight or 0)
        avail = float(obj.available_weight or 0)
        if cap <= 0:
            return 0
        used = cap - avail
        return int((used / cap) * 100)

class TripCreateSerializer(serializers.ModelSerializer):
    flight_number = serializers.CharField(required=False, allow_blank=True, default='FL-101')
    airline = serializers.CharField(required=False, allow_blank=True, default='Domestic Travel')
    departure_time = serializers.CharField(required=False, allow_blank=True, default='10:00')
    arrival_date = serializers.DateField(required=False, allow_null=True)
    arrival_time = serializers.CharField(required=False, allow_blank=True, default='12:30')
    capacity_weight = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=20.00)
    available_weight = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=20.00)
    price_per_kg = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=15.00)
    status = serializers.CharField(required=False, default='Active')

    class Meta:
        model = Trip
        fields = (
            'flight_number', 'airline', 'aircraft',
            'from_location', 'to_location', 'from_airport', 'to_airport',
            'departure_date', 'departure_time', 'arrival_date', 'arrival_time',
            'duration', 'terminal_from', 'terminal_to', 'seats', 'notes',
            'capacity_weight', 'available_weight', 'price_per_kg', 'accepted_parcel_types', 'status'
        )

    def to_internal_value(self, data):
        # Normalize date strings if in MM/DD/YYYY format
        data_copy = data.copy() if hasattr(data, 'copy') else dict(data)
        for date_field in ['departure_date', 'arrival_date']:
            val = data_copy.get(date_field)
            if val and isinstance(val, str) and '/' in val:
                parts = val.split('/')
                if len(parts) == 3 and len(parts[2]) == 4:
                    try:
                        data_copy[date_field] = f"{parts[2]}-{parts[0].zfill(2)}-{parts[1].zfill(2)}"
                    except Exception:
                        pass
        return super().to_internal_value(data_copy)

    def validate(self, attrs):
        if attrs.get('terminal_from'):
            attrs['terminal_from'] = str(attrs['terminal_from']).strip()[:20]
        if attrs.get('terminal_to'):
            attrs['terminal_to'] = str(attrs['terminal_to']).strip()[:20]
        if not attrs.get('arrival_date') and attrs.get('departure_date'):
            attrs['arrival_date'] = attrs['departure_date']
        if not attrs.get('flight_number'):
            attrs['flight_number'] = 'FL-101'
        if not attrs.get('airline'):
            attrs['airline'] = 'Domestic Travel'
        if not attrs.get('departure_time'):
            attrs['departure_time'] = '10:00'
        if not attrs.get('arrival_time'):
            attrs['arrival_time'] = '12:30'
        if not attrs.get('status'):
            attrs['status'] = 'Active'
        return attrs

    def create(self, validated_data):
        # Auto-fill arrival date and time if omitted by mobile or web form
        if not validated_data.get('arrival_date'):
            validated_data['arrival_date'] = validated_data.get('departure_date')
        if not validated_data.get('arrival_time'):
            validated_data['arrival_time'] = validated_data.get('departure_time') or '12:30:00'

        # Default available weight to capacity weight initially
        if not validated_data.get('available_weight'):
            validated_data['available_weight'] = validated_data.get('capacity_weight', 20.00)
        return super().create(validated_data)
