from rest_framework import serializers
from .models import Booking
from trips.models import Trip

class BookingSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()
    traveler_name = serializers.SerializerMethodField()
    trip_price_per_kg = serializers.SerializerMethodField()
    
    # Nested fields matching the frontend interfaces
    package = serializers.SerializerMethodField()
    route = serializers.SerializerMethodField()
    sender = serializers.SerializerMethodField()
    traveler = serializers.SerializerMethodField()
    receiver = serializers.SerializerMethodField()
    createdAt = serializers.SerializerMethodField()
    paymentStatus = serializers.CharField(source='payment_status', read_only=True)
    escrow = serializers.SerializerMethodField()
    accepted_parcel_types = serializers.SerializerMethodField()
    package_image = serializers.SerializerMethodField()
    package_images = serializers.SerializerMethodField()
    verification_images = serializers.SerializerMethodField()
    receiver_name = serializers.SerializerMethodField()
    receiver_phone = serializers.SerializerMethodField()
    receiver_address = serializers.SerializerMethodField()
    delivery_otp = serializers.SerializerMethodField()
    delivery_qr_code = serializers.SerializerMethodField()
    verification_images = serializers.SerializerMethodField()
    trip_details = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = (
            'id', 'sender_name', 'traveler_name', 'trip', 'sender_trip',
            'package_name', 'package_category', 'package_image', 'package_images', 'verification_images',
            'receiver_name', 'receiver_address', 'receiver_phone', 'delivery_date',
            'weight', 'reward', 'trip_price_per_kg', 'status', 'payment_status', 'escrow_status', 'delivery_otp', 'delivery_qr_code',
            'created_at', 'updated_at',
            'package', 'route', 'sender', 'traveler', 'receiver',
            'createdAt', 'paymentStatus', 'escrow', 'accepted_parcel_types',
            'verification_images', 'trip_details'
        )

    def get_sender_name(self, obj) -> str:
        if not obj.sender:
            return ''
        return (obj.sender.first_name or '').strip() or (obj.sender.email.split('@')[0] if obj.sender.email else '')

    def get_traveler_name(self, obj) -> str:
        if not obj.traveler:
            return ''
        return (obj.traveler.first_name or '').strip() or (obj.traveler.email.split('@')[0] if obj.traveler.email else '')

    def get_trip_price_per_kg(self, obj):
        if obj.trip and obj.trip.price_per_kg is not None:
            return obj.trip.price_per_kg
        return None

    def get_trip_details(self, obj):
        if not obj.trip:
            return None
        return {
            'id': obj.trip.id,
            'from_location': obj.trip.from_location,
            'to_location': obj.trip.to_location,
            'from_airport': obj.trip.from_airport,
            'to_airport': obj.trip.to_airport,
            'departure_date': obj.trip.departure_date,
            'flight_number': obj.trip.flight_number,
            'airline': obj.trip.airline,
        }

    def _resolve_receiver_info(self, obj) -> dict:
        name = (obj.receiver_name or '').strip()
        if name.lower() in ('receiver', 'designated receiver', 'recipient'):
            name = ''
        phone = (obj.receiver_phone or '').strip()
        address = (obj.receiver_address or '').strip()

        # Check sender_trip fallback: prioritize full JSON notes over 20-char terminal_from/to
        if obj.sender_trip:
            if obj.sender_trip.notes:
                try:
                    import json
                    data = json.loads(obj.sender_trip.notes)
                    if isinstance(data, dict):
                        if not name:
                            name = (data.get('receiver_name') or data.get('receiverName') or '').strip()
                        if not phone:
                            phone = (data.get('receiver_phone') or data.get('receiverPhone') or '').strip()
                        if not address:
                            address = (data.get('receiver_address') or data.get('receiverAddress') or '').strip()
                except Exception:
                    pass
            if not name and obj.sender_trip.terminal_from and obj.sender_trip.terminal_from not in ('N/A', 'Receiver'):
                name = obj.sender_trip.terminal_from.strip()
            if not phone and obj.sender_trip.terminal_to and obj.sender_trip.terminal_to != 'N/A':
                phone = obj.sender_trip.terminal_to.strip()
            if not address and obj.sender_trip.to_location:
                address = obj.sender_trip.to_location.strip()

        return {
            'name': name,
            'phone': phone,
            'address': address or (obj.trip.to_location if obj.trip else ''),
        }

    def get_receiver_name(self, obj) -> str:
        return self._resolve_receiver_info(obj)['name']

    def get_receiver_phone(self, obj) -> str:
        return self._resolve_receiver_info(obj)['phone']

    def get_receiver_address(self, obj) -> str:
        return self._resolve_receiver_info(obj)['address']

    def get_receiver(self, obj) -> dict:
        info = self._resolve_receiver_info(obj)
        return {
            'name': info['name'] or (f"{obj.sender.first_name}'s Contact" if (obj.sender and obj.sender.first_name) else 'Designated Receiver'),
            'phone': info['phone'],
            'address': info['address'] or 'Destination Point'
        }

    def get_delivery_otp(self, obj) -> str:
        try:
            if getattr(obj, 'delivery_otp', None):
                return str(obj.delivery_otp)
            if getattr(obj, 'id', None):
                return str((obj.id * 3791 + 100000) % 900000 + 100000)
            return '123456'
        except Exception:
            return '123456'

    def get_delivery_qr_code(self, obj) -> str:
        """
        Generates actual Base64 Data-URI PNG QR Code from backend only when requested
        (e.g. detail view or include_qr=true) to keep list endpoints sub-20ms.
        """
        if not self.context.get('include_qr', False):
            request = self.context.get('request')
            if not (request and str(request.query_params.get('include_qr', '')).lower() == 'true'):
                return ""
        try:
            import qrcode, io, base64
            otp = self.get_delivery_otp(obj)
            booking_id = obj.id if getattr(obj, 'id', None) else 1
            payload = f"FLYORA-DELIVERY:{booking_id}:{otp}"

            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_M,
                box_size=8,
                border=2,
            )
            qr.add_data(payload)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            
            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            b64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
            return f"data:image/png;base64,{b64}"
        except Exception as e:
            return ""

    def _extract_package_images(self, obj) -> list:
        from common.media_utils import extract_valid_image_urls, _canonical_media_key
        request = self.context.get('request')
        urls = []
        seen_keys = set()
        for candidate in (
            getattr(obj, 'package_image', None),
            getattr(getattr(obj, 'sender_trip', None), 'accepted_parcel_types', None),
        ):
            for u in extract_valid_image_urls(candidate, request=request):
                key = _canonical_media_key(u)
                if key not in seen_keys:
                    seen_keys.add(key)
                    urls.append(u)
        try:
            shipment = getattr(obj, 'shipment', None)
            if shipment:
                for img_obj in shipment.images.filter(is_verification_image=False):
                    for u in extract_valid_image_urls(img_obj.image_url, request=request):
                        key = _canonical_media_key(u)
                        if key not in seen_keys:
                            seen_keys.add(key)
                            urls.append(u)
        except Exception:
            pass
        return urls

    def get_accepted_parcel_types(self, obj) -> list:
        from common.media_utils import resolve_media_url, _canonical_media_key
        request = self.context.get('request')
        result = []
        seen_keys = set()
        if obj.trip and hasattr(obj.trip, 'accepted_parcel_types') and obj.trip.accepted_parcel_types:
            types = obj.trip.accepted_parcel_types
            if isinstance(types, list):
                for t in types:
                    if isinstance(t, str):
                        if (t.startswith('http://') or t.startswith('https://') or t.startswith('/media/') or t.startswith('media/')) and len(t) < 1000:
                            resolved = resolve_media_url(t, request=request)
                            key = _canonical_media_key(resolved or '')
                            if resolved and key not in seen_keys:
                                seen_keys.add(key)
                                result.append(resolved)
                        elif not t.startswith('data:image') and len(t) < 300:
                            if t not in seen_keys:
                                seen_keys.add(t)
                                result.append(t)
                        elif '📦 Parcel Item' not in seen_keys:
                            seen_keys.add('📦 Parcel Item')
                            result.append('📦 Parcel Item')

        # Also include sender's parcel photos so existing Web/Admin galleries render all uploaded images cleanly
        for img_url in self._extract_package_images(obj):
            key = _canonical_media_key(img_url)
            if key not in seen_keys:
                seen_keys.add(key)
                result.append(img_url)

        if result:
            return result

        if obj.package_image and isinstance(obj.package_image, str):
            if not obj.package_image.startswith('data:image') and len(obj.package_image) < 300:
                return [obj.package_image]

        return ['General Items']

    def get_package_image(self, obj) -> str:
        urls = self._extract_package_images(obj)
        if urls:
            return urls[0]
        img = obj.package_image or '📦'
        if isinstance(img, str) and (img.startswith('data:image') or img.startswith('[') or len(img) > 500):
            return '📦'
        return img

    def get_package_images(self, obj) -> list:
        return self._extract_package_images(obj)

    def get_verification_images(self, obj) -> list:
        from common.media_utils import extract_valid_image_urls
        request = self.context.get('request')
        urls = []
        try:
            shipment = getattr(obj, 'shipment', None)
            if shipment:
                for img_obj in shipment.images.filter(is_verification_image=True):
                    for u in extract_valid_image_urls(img_obj.image_url, request=request):
                        if u not in urls:
                            urls.append(u)
        except Exception:
            pass
        return urls

    def get_package(self, obj) -> dict:
        # Keep emoji for table/card thumbnail cells (BookingRow renders booking.package.image as text)
        img = obj.package_image or '📦'
        if not isinstance(img, str) or img.startswith('data:image') or img.startswith('http') or img.startswith('/') or img.startswith('[') or len(img) > 10:
            img = '📦'
        return {
            'name': obj.package_name,
            'category': obj.package_category,
            'image': img
        }

    def get_route(self, obj) -> dict:
        t = obj.trip or obj.sender_trip
        if t:
            return {
                'from': getattr(t, 'from_location', 'Unknown') or 'Unknown',
                'to': getattr(t, 'to_location', 'Unknown') or 'Unknown',
                'fromAirport': getattr(t, 'from_airport', '') or '',
                'toAirport': getattr(t, 'to_airport', '') or ''
            }
        if hasattr(obj, 'shipment') and obj.shipment:
            return {
                'from': obj.shipment.pickup_address or 'Origin',
                'to': obj.shipment.delivery_address or 'Destination',
                'fromAirport': '',
                'toAirport': ''
            }
        return {'from': 'Origin', 'to': 'Destination', 'fromAirport': '', 'toAirport': ''}

    def get_sender(self, obj) -> dict:
        if not obj.sender:
            return {'id': '', 'name': 'Unknown', 'email': '', 'phone': '', 'avatar': '', 'kyc_status': 'NOT_SUBMITTED', 'is_kyc_verified': False, 'city': 'Sender'}
        
        from common.media_utils import get_user_avatar_url
        profile = getattr(obj.sender, 'profile', None)
        kyc_status = profile.kyc_status if profile else 'NOT_SUBMITTED'
        return {
            'id': str(obj.sender.id),
            'name': f"{obj.sender.first_name} {obj.sender.last_name}".strip() or (obj.sender.email.split('@')[0] if obj.sender.email else 'Sender'),
            'email': obj.sender.email or '',
            'phone': getattr(obj.sender, 'phone_number', '') or '',
            'avatar': get_user_avatar_url(obj.sender, request=self.context.get('request')),
            'kyc_status': kyc_status,
            'is_kyc_verified': kyc_status == 'APPROVED',
            'city': 'Sender'
        }

    def get_traveler(self, obj) -> dict:
        if not obj.traveler:
            return {'id': '', 'name': 'Not Assigned Yet', 'email': '', 'avatar': '', 'city': 'Traveler'}
        from common.media_utils import get_user_avatar_url
        return {
            'id': str(obj.traveler.id),
            'name': f"{obj.traveler.first_name} {obj.traveler.last_name}".strip() or obj.traveler.email.split('@')[0],
            'email': obj.traveler.email,
            'avatar': get_user_avatar_url(obj.traveler, request=self.context.get('request')),
            'city': 'Traveler'
        }

    def get_createdAt(self, obj) -> str:
        return obj.created_at.strftime('%Y-%m-%d')

    def get_escrow(self, obj) -> str:
        return obj.escrow_status or 'Inactive'

class BookingCreateSerializer(serializers.ModelSerializer):
    trip = serializers.PrimaryKeyRelatedField(queryset=Trip.objects.all(), required=False, allow_null=True)

    class Meta:
        model = Booking
        fields = (
            'trip', 'sender_trip', 'package_name', 'package_category', 'package_image',
            'receiver_name', 'receiver_address', 'receiver_phone', 'delivery_date',
            'weight', 'reward'
        )

    def validate(self, attrs):
        trip = attrs.get('trip')
        weight = attrs.get('weight')
        
        if trip and getattr(trip, 'available_weight', None) is not None:
            from decimal import Decimal
            if Decimal(str(trip.available_weight)) < Decimal(str(weight)):
                raise serializers.ValidationError("Booking weight exceeds trip available space allowance.")
        return attrs

class BookingActionRequestSerializer(serializers.Serializer):
    action = serializers.CharField(required=True)
    payload = serializers.JSONField(required=False, allow_null=True)

