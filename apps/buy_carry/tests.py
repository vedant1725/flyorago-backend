from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from profiles.models import Profile
from wallet.models import Wallet
from .models import BuyCarryRequest, BuyCarryTripAvailability, BuyCarryOrder

User = get_user_model()


class BuyCarryLifecycleTests(APITestCase):
    def setUp(self):
        self.buyer = User.objects.create_user(email='buyer@flyorago.test', password='Password123!')
        self.traveler = User.objects.create_user(email='traveler@flyorago.test', password='Password123!')
        self.unverified = User.objects.create_user(email='unverified@flyorago.test', password='Password123!')

        Profile.objects.update_or_create(user=self.buyer, defaults={'kyc_status': 'APPROVED'})
        Profile.objects.update_or_create(user=self.traveler, defaults={'kyc_status': 'APPROVED'})
        Profile.objects.update_or_create(user=self.unverified, defaults={'kyc_status': 'PENDING'})

        self.buyer_wallet, _ = Wallet.objects.get_or_create(user=self.buyer)
        self.buyer_wallet.balance_available = Decimal('50000.00')
        self.buyer_wallet.save()

        self.traveler_wallet, _ = Wallet.objects.get_or_create(user=self.traveler)
        self.future_date = (timezone.localdate() + timedelta(days=10)).isoformat()
        self.arrival_date = (timezone.localdate() + timedelta(days=11)).isoformat()

    def test_kyc_required_to_post_request(self):
        self.client.force_authenticate(user=self.unverified)
        res = self.client.post('/api/buy-carry/requests/', {
            'product_title': 'iPhone 16 Pro',
            'category': 'ELECTRONICS',
            'estimated_item_price': '999.00',
            'currency': 'USD',
            'estimated_item_price_inr': '85000.00',
            'delivery_reward_inr': '4000.00',
            'origin_country': 'USA',
            'destination_city': 'Mumbai',
            'needed_by_date': self.future_date,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    def test_prohibited_item_blocked(self):
        self.client.force_authenticate(user=self.buyer)
        res = self.client.post('/api/buy-carry/requests/', {
            'product_title': 'Custom Drone with Camera',
            'category': 'ELECTRONICS',
            'estimated_item_price': '500.00',
            'currency': 'USD',
            'estimated_item_price_inr': '42000.00',
            'delivery_reward_inr': '3000.00',
            'origin_country': 'USA',
            'destination_city': 'Delhi',
            'needed_by_date': self.future_date,
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_full_buyer_initiated_escrow_and_otp_payout(self):
        # 1. Buyer creates request
        self.client.force_authenticate(user=self.buyer)
        req_res = self.client.post('/api/buy-carry/requests/', {
            'product_title': 'Sony WH-1000XM5 Headphones',
            'category': 'ELECTRONICS',
            'estimated_item_price': '300.00',
            'currency': 'USD',
            'estimated_item_price_inr': '25000.00',
            'delivery_reward_inr': '2000.00',
            'origin_country': 'UAE',
            'origin_city': 'Dubai',
            'destination_city': 'Mumbai',
            'needed_by_date': self.future_date,
        }, format='json')
        self.assertEqual(req_res.status_code, status.HTTP_201_CREATED)
        req_id = req_res.data['id']

        # 2. Traveler submits offer
        self.client.force_authenticate(user=self.traveler)
        offer_res = self.client.post(f'/api/buy-carry/requests/{req_id}/offers/', {
            'quoted_item_price_inr': '25000.00',
            'delivery_reward_inr': '2000.00',
            'estimated_delivery_date': self.arrival_date,
            'flight_number': 'EK 502',
            'message': 'Flying Dubai to Mumbai next week!',
        }, format='json')
        self.assertEqual(offer_res.status_code, status.HTTP_201_CREATED)
        offer_id = offer_res.data['id']

        # 3. Buyer accepts offer (with idempotency key)
        self.client.force_authenticate(user=self.buyer)
        accept_res = self.client.post(
            f'/api/buy-carry/offers/{offer_id}/accept/',
            {},
            format='json',
            HTTP_IDEMPOTENCY_KEY='idem-test-001',
        )
        self.assertEqual(accept_res.status_code, status.HTTP_201_CREATED)
        order_id = accept_res.data['id']

        # 4. Buyer locks escrow via Wallet
        pay_res = self.client.post(f'/api/buy-carry/orders/{order_id}/verify-payment/', {
            'payment_reference': 'WALLET-PAY',
            'use_wallet': True,
        }, format='json')
        self.assertEqual(pay_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pay_res.data['status'], 'ESCROW_LOCKED')

        # 5. Traveler uploads purchase receipt
        self.client.force_authenticate(user=self.traveler)
        proof_res = self.client.post(f'/api/buy-carry/orders/{order_id}/upload-proof/', {
            'proof_type': 'PURCHASE_RECEIPT',
            'external_url': 'https://example.com/receipt.jpg',
            'caption': 'Dubai Mall Apple/Sony Store Receipt',
        }, format='json')
        self.assertEqual(proof_res.status_code, status.HTTP_200_OK)
        self.assertEqual(proof_res.data['status'], 'PURCHASED')

        # 6. Traveler marks in transit (generates OTP)
        transit_res = self.client.post(f'/api/buy-carry/orders/{order_id}/mark-in-transit/', {
            'flight_number': 'EK 502',
        }, format='json')
        self.assertEqual(transit_res.status_code, status.HTTP_200_OK)
        self.assertEqual(transit_res.data['status'], 'IN_TRANSIT')

        # Grab OTP from buyer notification
        notif = self.buyer.notifications.order_by('-created_at').first()
        otp_code = notif.title.split('OTP: ')[-1].strip()

        # Wrong OTP fails
        bad_otp = self.client.post(f'/api/buy-carry/orders/{order_id}/complete/', {'otp': '000000'}, format='json')
        self.assertEqual(bad_otp.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid OTP completes order & credits traveler wallet
        ok_otp = self.client.post(f'/api/buy-carry/orders/{order_id}/complete/', {'otp': otp_code}, format='json')
        self.assertEqual(ok_otp.status_code, status.HTTP_200_OK)
        self.assertEqual(ok_otp.data['status'], 'COMPLETED')

        self.traveler_wallet.refresh_from_db()
        self.assertEqual(self.traveler_wallet.balance_available, Decimal('27000.00'))

    def test_traveler_initiated_availability_and_direct_request(self):
        # 1. Traveler posts availability (Foreign -> India)
        self.client.force_authenticate(user=self.traveler)
        avail_res = self.client.post('/api/buy-carry/availabilities/', {
            'origin_country': 'UK',
            'origin_city': 'London',
            'destination_city': 'Delhi',
            'departure_date': self.future_date,
            'arrival_date': self.arrival_date,
            'flight_number': 'BA 143',
            'max_item_budget_inr': '40000.00',
            'min_reward_inr': '1500.00',
            'available_weight_kg': '6.00',
            'accepted_categories': ['COSMETICS', 'FASHION'],
        }, format='json')
        self.assertEqual(avail_res.status_code, status.HTTP_201_CREATED)
        avail_id = avail_res.data['id']

        # 2. Buyer sends direct request to this Traveler
        self.client.force_authenticate(user=self.buyer)
        direct_res = self.client.post(f'/api/buy-carry/availabilities/{avail_id}/request-item/', {
            'product_title': 'Charlotte Tilbury Gift Set',
            'quoted_item_price_inr': '8500.00',
            'delivery_reward_inr': '1800.00',
        }, format='json')
        self.assertEqual(direct_res.status_code, status.HTTP_201_CREATED)
        offer_id = direct_res.data['id']

        # 3. Traveler accepts the direct request
        self.client.force_authenticate(user=self.traveler)
        accept_res = self.client.post(f'/api/buy-carry/offers/{offer_id}/accept/', {}, format='json')
        self.assertEqual(accept_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(accept_res.data['status'], 'AWAITING_PAYMENT')
