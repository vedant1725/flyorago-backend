from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import viewsets, permissions, status, mixins
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from common.permissions import IsKYCApproved, IsSystemAdmin
from .fx import get_live_rates_to_inr, COUNTRY_CURRENCY_MAP
from .ai_lookup import lookup_product_details
from .models import (
    BuyCarryRequest,
    BuyCarryTripAvailability,
    BuyCarryOffer,
    BuyCarryOrder,
)
from .permissions import IsOrderParticipant
from .serializers import (
    BuyCarryRequestSerializer,
    BuyCarryTripAvailabilitySerializer,
    BuyCarryOfferSerializer,
    CreateTravelerOfferSerializer,
    CreateDirectRequestSerializer,
    BuyCarryOrderSerializer,
    VerifyPaymentSerializer,
    CompleteOrderOTPSerializer,
    DisputeOrderSerializer,
    AdminResolveDisputeSerializer,
)
from . import services


class OTPRateThrottle(UserRateThrottle):
    scope = 'buy_carry_otp'
    rate = '30/min'


class LiveFXRatesView(APIView):
    """Returns live exchange rates to INR + country-to-currency mapping."""
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({
            'base': 'INR',
            'rates_to_inr': get_live_rates_to_inr(),
            'country_currency_map': COUNTRY_CURRENCY_MAP,
        })


class AIProductLookupView(APIView):
    """Real-time URL JSON-LD/OpenGraph + optional SerpApi + smart category/reward lookup."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        query = (request.data.get('query') or '').strip()
        origin_country = (request.data.get('origin_country') or '').strip()
        if not query:
            return Response({'detail': 'Please enter a product name or URL.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response(lookup_product_details(query, requested_country=origin_country))


def _get_client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


class BuyCarryRequestViewSet(viewsets.ModelViewSet):
    """Buyer-initiated Buy & Carry requests ('I want an item from abroad')."""

    serializer_class = BuyCarryRequestSerializer
    permission_classes = [permissions.IsAuthenticated, IsKYCApproved]

    def get_queryset(self):
        qs = BuyCarryRequest.objects.select_related('buyer', 'buyer__profile').prefetch_related('offers')
        params = self.request.query_params
        if params.get('mine') == 'true':
            qs = qs.filter(buyer=self.request.user)
        elif self.action == 'list':
            status_filter = params.get('status', 'OPEN')
            if status_filter:
                qs = qs.filter(status=status_filter)
        if origin := params.get('origin_country'):
            qs = qs.filter(origin_country__icontains=origin)
        if dest := params.get('destination_city'):
            qs = qs.filter(destination_city__icontains=dest)
        if category := params.get('category'):
            qs = qs.filter(category=category)
        if q := params.get('q'):
            qs = qs.filter(Q(product_title__icontains=q) | Q(origin_country__icontains=q) | Q(destination_city__icontains=q))
        return qs

    def perform_create(self, serializer):
        serializer.save(buyer=self.request.user)

    @extend_schema(request=CreateTravelerOfferSerializer, responses={201: BuyCarryOfferSerializer})
    @action(detail=True, methods=['post'], url_path='offers')
    def submit_offer(self, request, pk=None):
        req_obj = self.get_object()
        ser = CreateTravelerOfferSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        offer = services.create_traveler_offer(req_obj, request.user, ser.validated_data)
        return Response(BuyCarryOfferSerializer(offer).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        req_obj = self.get_object()
        if req_obj.buyer_id != request.user.id:
            return Response({'detail': 'Only the buyer can cancel this request.'}, status=status.HTTP_403_FORBIDDEN)
        if req_obj.status != 'OPEN':
            return Response({'detail': 'Only OPEN requests can be cancelled.'}, status=status.HTTP_400_BAD_REQUEST)
        req_obj.status = 'CANCELLED'
        req_obj.save(update_fields=['status', 'updated_at'])
        return Response(BuyCarryRequestSerializer(req_obj).data)


class BuyCarryAvailabilityViewSet(viewsets.ModelViewSet):
    """Traveler-initiated Buy & Carry trip listings ('I am flying from abroad and can buy & carry')."""

    serializer_class = BuyCarryTripAvailabilitySerializer
    permission_classes = [permissions.IsAuthenticated, IsKYCApproved]

    def get_queryset(self):
        qs = BuyCarryTripAvailability.objects.select_related('traveler', 'traveler__profile').prefetch_related('direct_requests')
        params = self.request.query_params
        if params.get('mine') == 'true':
            qs = qs.filter(traveler=self.request.user)
        elif self.action == 'list':
            qs = qs.filter(status='ACTIVE')
        if origin := params.get('origin_country'):
            qs = qs.filter(origin_country__icontains=origin)
        if dest := params.get('destination_city'):
            qs = qs.filter(destination_city__icontains=dest)
        if q := params.get('q'):
            qs = qs.filter(Q(origin_city__icontains=q) | Q(origin_country__icontains=q) | Q(destination_city__icontains=q))
        return qs

    def perform_create(self, serializer):
        serializer.save(traveler=self.request.user)

    @extend_schema(request=CreateDirectRequestSerializer, responses={201: BuyCarryOfferSerializer})
    @action(detail=True, methods=['post'], url_path='request-item')
    def request_item(self, request, pk=None):
        avail_obj = self.get_object()
        ser = CreateDirectRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        offer = services.create_direct_buyer_request(avail_obj, request.user, ser.validated_data)
        return Response(BuyCarryOfferSerializer(offer).data, status=status.HTTP_201_CREATED)


class BuyCarryOfferViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """List & respond to offers (both Traveler offers and Direct Buyer requests)."""

    serializer_class = BuyCarryOfferSerializer
    permission_classes = [permissions.IsAuthenticated, IsKYCApproved]

    def get_queryset(self):
        user = self.request.user
        return BuyCarryOffer.objects.select_related(
            'buyer', 'buyer__profile', 'traveler', 'traveler__profile', 'request', 'availability'
        ).filter(Q(buyer=user) | Q(traveler=user))

    @extend_schema(responses={201: BuyCarryOrderSerializer})
    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        offer = self.get_object()
        idem_key = request.headers.get('Idempotency-Key') or request.data.get('idempotency_key')
        order = services.accept_offer(offer.id, request.user, idempotency_key=idem_key, ip=_get_client_ip(request))
        return Response(BuyCarryOrderSerializer(order).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        offer = self.get_object()
        if offer.status != 'PENDING':
            return Response({'detail': 'Only pending offers can be rejected.'}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.id not in (offer.buyer_id, offer.traveler_id):
            return Response({'detail': 'Not permitted.'}, status=status.HTTP_403_FORBIDDEN)
        offer.status = 'REJECTED'
        offer.save(update_fields=['status', 'updated_at'])
        return Response(BuyCarryOfferSerializer(offer).data)


class BuyCarryOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Escrow-protected Buy & Carry Order lifecycle."""

    serializer_class = BuyCarryOrderSerializer
    permission_classes = [permissions.IsAuthenticated, IsKYCApproved, IsOrderParticipant]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        user = self.request.user
        qs = BuyCarryOrder.objects.select_related(
            'buyer', 'buyer__profile', 'traveler', 'traveler__profile', 'offer'
        ).prefetch_related('proofs', 'audit_logs')
        if getattr(user, 'role', '') == 'admin' or user.is_staff or user.is_superuser:
            return qs
        return qs.filter(Q(buyer=user) | Q(traveler=user))

    @extend_schema(request=VerifyPaymentSerializer, responses={200: BuyCarryOrderSerializer})
    @action(detail=True, methods=['post'], url_path='verify-payment')
    def verify_payment(self, request, pk=None):
        order = self.get_object()
        ser = VerifyPaymentSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        updated = services.lock_escrow_payment(order.id, request.user, ser.validated_data, ip=_get_client_ip(request))
        return Response(BuyCarryOrderSerializer(updated).data)

    @action(detail=True, methods=['post'], url_path='upload-proof', parser_classes=[MultiPartParser, FormParser, JSONParser])
    def upload_proof(self, request, pk=None):
        order = self.get_object()
        proof_type = request.data.get('proof_type', 'PURCHASE_RECEIPT')
        image = request.FILES.get('image')
        external_url = request.data.get('external_url', '')
        caption = request.data.get('caption', '')
        updated = services.mark_purchased_with_proof(
            order.id, request.user, proof_type=proof_type, image=image,
            external_url=external_url, caption=caption, ip=_get_client_ip(request),
        )
        return Response(BuyCarryOrderSerializer(updated).data)

    @action(detail=True, methods=['post'], url_path='mark-in-transit')
    def mark_in_transit(self, request, pk=None):
        order = self.get_object()
        flight_number = request.data.get('flight_number', '')
        updated, _ = services.mark_in_transit(order.id, request.user, flight_number=flight_number, ip=_get_client_ip(request))
        return Response(BuyCarryOrderSerializer(updated).data)

    @extend_schema(request=CompleteOrderOTPSerializer, responses={200: BuyCarryOrderSerializer})
    @action(detail=True, methods=['post'], url_path='complete', throttle_classes=[OTPRateThrottle])
    def complete(self, request, pk=None):
        order = self.get_object()
        ser = CompleteOrderOTPSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        updated = services.complete_order_with_otp(order.id, request.user, ser.validated_data['otp'], ip=_get_client_ip(request))
        return Response(BuyCarryOrderSerializer(updated).data)

    @extend_schema(request=DisputeOrderSerializer, responses={200: BuyCarryOrderSerializer})
    @action(detail=True, methods=['post'])
    def dispute(self, request, pk=None):
        order = self.get_object()
        ser = DisputeOrderSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        updated = services.open_dispute(order.id, request.user, ser.validated_data['reason'], ip=_get_client_ip(request))
        return Response(BuyCarryOrderSerializer(updated).data)


class BuyCarryAdminOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Admin-only view for monitoring and resolving disputed Buy & Carry orders."""

    serializer_class = BuyCarryOrderSerializer
    permission_classes = [IsSystemAdmin]
    queryset = BuyCarryOrder.objects.select_related(
        'buyer', 'buyer__profile', 'traveler', 'traveler__profile', 'offer'
    ).prefetch_related('proofs', 'audit_logs')

    @extend_schema(request=AdminResolveDisputeSerializer, responses={200: BuyCarryOrderSerializer})
    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        order = get_object_or_404(BuyCarryOrder, pk=pk)
        ser = AdminResolveDisputeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        updated = services.admin_resolve_dispute(
            order.id,
            request.user,
            ser.validated_data['resolution'],
            ser.validated_data.get('notes', ''),
            ip=_get_client_ip(request),
        )
        return Response(BuyCarryOrderSerializer(updated).data)
