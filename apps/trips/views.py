from rest_framework import generics, permissions, status
from django.db.models import Q
from .models import Trip
from .serializers import TripSerializer, TripCreateSerializer
from common.responses import success_response, failure_response
from common.permissions import IsKYCApproved

class TripListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated, IsKYCApproved]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return TripCreateSerializer
        return TripSerializer

    def get_queryset(self):
        from django.db.models import Count
        queryset = Trip.objects.all().select_related('user', 'user__profile').annotate(bookings_count_annotated=Count('bookings'))
        
        # Filter for admin overview, user only, or active sender searches
        admin_all = self.request.query_params.get('admin_all', 'false').lower() == 'true'
        user_only = self.request.query_params.get('user_only', 'false').lower() == 'true'
        
        if admin_all and (self.request.user.role == 'admin' or self.request.user.is_staff):
            pass  # Admins can view all trips (Active, Completed, Cancelled)
        elif user_only:
            queryset = queryset.filter(user=self.request.user)
        else:
            # Senders search active trips - strictly exclude self-matching
            queryset = queryset.filter(status='Active')
            if self.request.user and self.request.user.is_authenticated:
                queryset = queryset.exclude(user=self.request.user)

        # Filter criteria
        from_loc = self.request.query_params.get('from')
        to_loc = self.request.query_params.get('to')
        dep_date = self.request.query_params.get('date')

        if from_loc:
            queryset = queryset.filter(from_location__icontains=from_loc)
        if to_loc:
            queryset = queryset.filter(to_location__icontains=to_loc)
        if dep_date:
            queryset = queryset.filter(departure_date=dep_date)

        return queryset.order_by('-created_at')

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return success_response(data=serializer.data, message="Trips retrieved successfully")

    def create(self, request, *args, **kwargs):
        data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
        # Ensure receiver details passed either directly or inside notes are always persisted in Trip.notes
        rec_name = (data.get('receiver_name') or data.get('receiverName') or '').strip()
        rec_phone = (data.get('receiver_phone') or data.get('receiverPhone') or '').strip()
        rec_addr = (data.get('receiver_address') or data.get('receiverAddress') or '').strip()
        if rec_name or rec_phone or rec_addr:
            import json as _json
            existing_notes = {}
            if data.get('notes'):
                try:
                    parsed = _json.loads(data['notes']) if isinstance(data['notes'], str) else data['notes']
                    if isinstance(parsed, dict):
                        existing_notes = parsed
                except Exception:
                    pass
            if rec_name and not existing_notes.get('receiver_name'):
                existing_notes['receiver_name'] = rec_name
            if rec_phone and not existing_notes.get('receiver_phone'):
                existing_notes['receiver_phone'] = rec_phone
            if rec_addr and not existing_notes.get('receiver_address'):
                existing_notes['receiver_address'] = rec_addr
            data['notes'] = _json.dumps(existing_notes)
        if data.get('terminal_from'):
            data['terminal_from'] = str(data['terminal_from']).strip()[:20]
        if data.get('terminal_to'):
            data['terminal_to'] = str(data['terminal_to']).strip()[:20]

        serializer = self.get_serializer(data=data)
        if serializer.is_valid():
            trip = serializer.save(user=request.user)
            
            # Sync to LuggageListing model
            try:
                from luggage_sharing.models import LuggageListing
                from decimal import Decimal
                dep_time = '12:00:00'
                raw_time = str(trip.departure_time or '').strip()
                if raw_time:
                    import re
                    if re.match(r'^\d{1,2}:\d{2}(:\d{2})?$', raw_time):
                        parts = raw_time.split(':')
                        dep_time = f"{int(parts[0]):02d}:{parts[1]}:{parts[2] if len(parts) > 2 else '00'}"
                    elif 'AM' in raw_time.upper() or 'PM' in raw_time.upper():
                        from datetime import datetime
                        try:
                            dep_time = datetime.strptime(raw_time, '%I:%M %p').strftime('%H:%M:%S')
                        except Exception:
                            dep_time = '12:00:00'

                LuggageListing.objects.create(
                    owner=request.user,
                    airline=trip.airline if trip.airline and trip.airline != 'TRAVELER_TRIP' else 'Custom Flight',
                    flight_number=trip.flight_number or 'TRIP',
                    departure_airport=trip.from_location or 'N/A',
                    arrival_airport=trip.to_location or 'N/A',
                    departure_date=trip.departure_date,
                    departure_time=dep_time,
                    cabin_class='Economy',
                    max_airline_allowance=trip.available_weight or Decimal('20.00'),
                    currently_used_weight=Decimal('0.00'),
                    available_weight=trip.available_weight or Decimal('20.00'),
                    price_per_kg=trip.price_per_kg or Decimal('15.00'),
                    min_kg=Decimal('1.00'),
                    max_kg=trip.available_weight or Decimal('20.00'),
                    accept_partial_booking=True,
                    instant_booking=True,
                    insurance=True,
                    description=f'Trip from {trip.from_location} to {trip.to_location}',
                    status='ACTIVE'
                )
            except Exception as e:
                print("Error syncing LuggageListing:", e)

            full_data = TripSerializer(trip, context={'request': request}).data
            return success_response(data=full_data, message="Trip registered successfully", status_code=status.HTTP_201_CREATED)
        return failure_response(errors=serializer.errors, message="Failed to create trip")


class TripUploadPhotosView(generics.GenericAPIView):
    permission_classes = [permissions.IsAuthenticated, IsKYCApproved]
    serializer_class = TripSerializer
    queryset = Trip.objects.all()

    def post(self, request, pk):
        trip = self.get_object()
        if trip.user != request.user and request.user.role != 'admin' and not request.user.is_staff:
            return failure_response(
                message="You do not have permission to upload photos for this trip",
                status_code=status.HTTP_403_FORBIDDEN
            )

        raw_images = request.data.get('images') or request.data.get('package_images') or []
        from common.media_utils import persist_image_list, _canonical_media_key
        saved_urls = persist_image_list(raw_images, subdir='parcel_images')
        if not saved_urls:
            return failure_response(message="No valid parcel images provided", status_code=status.HTTP_400_BAD_REQUEST)

        existing = trip.accepted_parcel_types if isinstance(trip.accepted_parcel_types, list) else []
        merged = []
        seen_keys = set()
        for x in existing:
            if isinstance(x, str) and x != '📦 Parcel Item':
                key = _canonical_media_key(x)
                if key not in seen_keys:
                    seen_keys.add(key)
                    merged.append(key if key.startswith('/media/') else x)
        for url in saved_urls:
            key = _canonical_media_key(url)
            if key not in seen_keys:
                seen_keys.add(key)
                merged.append(url)
        trip.accepted_parcel_types = merged
        trip.save()

        return success_response(
            data=TripSerializer(trip, context={'request': request}).data,
            message="Parcel photos uploaded successfully"
        )

class TripDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [permissions.IsAuthenticated, IsKYCApproved]
    serializer_class = TripSerializer
    queryset = Trip.objects.all().select_related('user')

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return success_response(data=serializer.data, message="Trip details fetched")

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        
        # Verify ownership or admin status
        if instance.user != request.user and request.user.role != 'admin' and not request.user.is_staff:
            return failure_response(message="You do not have permission to modify this trip", status_code=status.HTTP_403_FORBIDDEN)

        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        if serializer.is_valid():
            serializer.save()
            return success_response(data=serializer.data, message="Trip updated successfully")
        return failure_response(errors=serializer.errors, message="Failed to update trip")

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        
        # Verify ownership or admin status
        if instance.user != request.user and request.user.role != 'admin' and not request.user.is_staff:
            return failure_response(message="You do not have permission to delete this trip", status_code=status.HTTP_403_FORBIDDEN)

        self.perform_destroy(instance)
        return success_response(message="Trip deleted successfully")
