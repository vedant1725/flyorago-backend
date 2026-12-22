import hmac
import hashlib
import secrets
import uuid
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.contrib.auth.hashers import make_password, check_password
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError, PermissionDenied

from wallet.models import Wallet, Transaction
from notifications.models import Notification
from .models import (
    BuyCarryRequest,
    BuyCarryTripAvailability,
    BuyCarryOffer,
    BuyCarryOrder,
    BuyCarryProof,
    BuyCarryAuditLog,
)
from .state_machine import validate_transition

PLATFORM_REWARD_FEE_RATE = Decimal('0.10')  # 10% on delivery reward
ESCROW_PROTECTION_RATE = Decimal('0.02')    # 2% on item value for escrow protection
MIN_PLATFORM_FEE_INR = Decimal('49.00')
MAX_OTP_ATTEMPTS = 5


def calculate_fees(item_price_inr: Decimal, reward_inr: Decimal) -> tuple[Decimal, Decimal]:
    """Return (platform_fee_inr, total_escrow_inr) rounded to 2 decimals."""
    fee = (reward_inr * PLATFORM_REWARD_FEE_RATE) + (item_price_inr * ESCROW_PROTECTION_RATE)
    fee = max(fee, MIN_PLATFORM_FEE_INR).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    total = (item_price_inr + reward_inr + fee).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return fee, total


def _generate_order_number() -> str:
    return f"BC-{timezone.now().strftime('%y%m%d')}-{secrets.token_hex(3).upper()}"


def _notify(user, title: str, message: str, category: str = 'booking') -> None:
    try:
        Notification.objects.create(
            user=user,
            title=title[:200],
            message=message,
            type=category,
        )
    except Exception:
        pass


def _audit(order: BuyCarryOrder, actor, from_status: str, to_status: str, action: str, metadata: dict = None, ip: str = None):
    BuyCarryAuditLog.objects.create(
        order=order,
        actor=actor,
        from_status=from_status,
        to_status=to_status,
        action=action,
        metadata=metadata or {},
        ip_address=ip,
    )


@transaction.atomic
def create_traveler_offer(request_obj: BuyCarryRequest, traveler, data: dict) -> BuyCarryOffer:
    req = BuyCarryRequest.objects.select_for_update().get(pk=request_obj.pk)
    if req.status != 'OPEN':
        raise ValidationError('This Buy & Carry request is no longer open.')
    if req.buyer_id == traveler.id:
        raise ValidationError('You cannot submit an offer on your own request.')

    fee, total = calculate_fees(data['quoted_item_price_inr'], data['delivery_reward_inr'])
    offer = BuyCarryOffer.objects.create(
        offer_type='TRAVELER_OFFER',
        request=req,
        buyer=req.buyer,
        traveler=traveler,
        product_title=req.product_title,
        product_url=req.product_url,
        quantity=req.quantity,
        quoted_item_price_inr=data['quoted_item_price_inr'],
        delivery_reward_inr=data['delivery_reward_inr'],
        platform_fee_inr=fee,
        total_escrow_inr=total,
        estimated_delivery_date=data['estimated_delivery_date'],
        flight_number=data.get('flight_number', ''),
        message=data.get('message', ''),
    )
    _notify(
        req.buyer,
        'New Buy & Carry Offer Received',
        f"A verified traveler offered to bring '{req.product_title}' for ₹{total} (incl. item & reward).",
    )
    return offer


@transaction.atomic
def create_direct_buyer_request(avail_obj: BuyCarryTripAvailability, buyer, data: dict) -> BuyCarryOffer:
    avail = BuyCarryTripAvailability.objects.select_for_update().get(pk=avail_obj.pk)
    if avail.status != 'ACTIVE':
        raise ValidationError('This traveler availability is no longer active.')
    if avail.traveler_id == buyer.id:
        raise ValidationError('You cannot send a Buy & Carry request to yourself.')
    if data['quoted_item_price_inr'] > avail.max_item_budget_inr:
        raise ValidationError(
            f"Item price exceeds this traveler's max budget of ₹{avail.max_item_budget_inr}."
        )
    if data['delivery_reward_inr'] < avail.min_reward_inr:
        raise ValidationError(
            f"Offered reward must be at least ₹{avail.min_reward_inr} for this traveler."
        )

    fee, total = calculate_fees(data['quoted_item_price_inr'], data['delivery_reward_inr'])
    offer = BuyCarryOffer.objects.create(
        offer_type='BUYER_DIRECT_REQUEST',
        availability=avail,
        buyer=buyer,
        traveler=avail.traveler,
        product_title=data['product_title'],
        product_url=data.get('product_url', ''),
        quantity=data.get('quantity', 1),
        quoted_item_price_inr=data['quoted_item_price_inr'],
        delivery_reward_inr=data['delivery_reward_inr'],
        platform_fee_inr=fee,
        total_escrow_inr=total,
        estimated_delivery_date=avail.arrival_date,
        flight_number=avail.flight_number,
        message=data.get('message', ''),
    )
    _notify(
        avail.traveler,
        'New Direct Buy & Carry Request',
        f"A buyer wants '{data['product_title']}' on your {avail.origin_city} → {avail.destination_city} trip (Reward: ₹{data['delivery_reward_inr']}).",
    )
    return offer


@transaction.atomic
def accept_offer(offer_id, actor, idempotency_key: str = None, ip: str = None) -> BuyCarryOrder:
    if idempotency_key:
        existing = BuyCarryOrder.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing

    offer = BuyCarryOffer.objects.select_for_update().get(pk=offer_id)
    if offer.status != 'PENDING':
        raise ValidationError(f"Offer cannot be accepted in '{offer.status}' status.")

    # Authorization: Buyer accepts TRAVELER_OFFER; Traveler accepts BUYER_DIRECT_REQUEST
    if offer.offer_type == 'TRAVELER_OFFER' and offer.buyer_id != actor.id:
        raise PermissionDenied('Only the request buyer can accept this traveler offer.')
    if offer.offer_type == 'BUYER_DIRECT_REQUEST' and offer.traveler_id != actor.id:
        raise PermissionDenied('Only the traveler can accept this direct buyer request.')

    if offer.request_id:
        req = BuyCarryRequest.objects.select_for_update().get(pk=offer.request_id)
        if req.status != 'OPEN':
            raise ValidationError('The underlying request is no longer open.')
        req.status = 'MATCHED'
        req.save(update_fields=['status', 'updated_at'])
        # Reject other pending offers on the same request
        BuyCarryOffer.objects.filter(request=req, status='PENDING').exclude(pk=offer.pk).update(status='REJECTED')

    offer.status = 'ACCEPTED'
    offer.save(update_fields=['status', 'updated_at'])

    origin_country = offer.request.origin_country if offer.request else offer.availability.origin_country
    destination_city = offer.request.destination_city if offer.request else offer.availability.destination_city

    order = BuyCarryOrder.objects.create(
        order_number=_generate_order_number(),
        offer=offer,
        buyer=offer.buyer,
        traveler=offer.traveler,
        product_title=offer.product_title,
        product_url=offer.product_url,
        origin_country=origin_country,
        destination_city=destination_city,
        flight_number=offer.flight_number,
        estimated_delivery_date=offer.estimated_delivery_date,
        item_amount_inr=offer.quoted_item_price_inr,
        delivery_reward_inr=offer.delivery_reward_inr,
        platform_fee_inr=offer.platform_fee_inr,
        total_escrow_inr=offer.total_escrow_inr,
        idempotency_key=idempotency_key or None,
        status='AWAITING_PAYMENT',
    )
    _audit(order, actor, '', 'AWAITING_PAYMENT', 'OFFER_ACCEPTED', {'offer_id': str(offer.id)}, ip)
    _notify(
        offer.buyer,
        'Offer Accepted — Lock Escrow Payment',
        f"Order {order.order_number} is ready. Pay ₹{order.total_escrow_inr} into Escrow to start.",
    )
    return order


@transaction.atomic
def lock_escrow_payment(order_id, actor, payment_data: dict, ip: str = None) -> BuyCarryOrder:
    order = BuyCarryOrder.objects.select_for_update().get(pk=order_id)
    if order.buyer_id != actor.id:
        raise PermissionDenied('Only the buyer can pay for this order.')
    if order.status == 'ESCROW_LOCKED':
        return order  # Idempotent repeat
    validate_transition(order.status, 'ESCROW_LOCKED')

    use_wallet = payment_data.get('use_wallet', False)
    if use_wallet:
        buyer_wallet, _ = Wallet.objects.select_for_update().get_or_create(user=actor)
        if buyer_wallet.balance_available < order.total_escrow_inr:
            raise ValidationError({
                'detail': f"Insufficient wallet balance (Available: ₹{buyer_wallet.balance_available}, Required: ₹{order.total_escrow_inr}). Please add funds to your wallet."
            })
        buyer_wallet.balance_available -= order.total_escrow_inr
        buyer_wallet.balance_escrow += order.total_escrow_inr
        buyer_wallet.save(update_fields=['balance_available', 'balance_escrow', 'updated_at'])
        Transaction.objects.create(
            wallet=buyer_wallet,
            amount=order.total_escrow_inr,
            type='Escrow Hold',
            status='Completed',
            description=f"Buy & Carry Escrow Hold for {order.order_number}",
            reference_id=order.order_number,
        )
        order.payment_reference = f"WALLET-{uuid.uuid4().hex[:12].upper()}"
    else:
        # Verify Razorpay signature if secret is configured
        rzp_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', '') or ''
        rzp_order_id = payment_data.get('razorpay_order_id', '')
        rzp_sig = payment_data.get('razorpay_signature', '')
        pay_ref = payment_data['payment_reference']
        if rzp_secret and rzp_order_id and rzp_sig:
            expected = hmac.new(
                rzp_secret.encode(),
                f"{rzp_order_id}|{pay_ref}".encode(),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected, rzp_sig):
                raise ValidationError('Invalid Razorpay payment signature.')
        order.payment_reference = pay_ref
        order.razorpay_order_id = rzp_order_id

    prev_status = order.status
    order.status = 'ESCROW_LOCKED'
    order.escrow_locked_at = timezone.now()
    order.save(update_fields=['status', 'escrow_locked_at', 'payment_reference', 'razorpay_order_id', 'updated_at'])

    _audit(order, actor, prev_status, 'ESCROW_LOCKED', 'ESCROW_LOCKED', {'payment_reference': order.payment_reference}, ip)
    _notify(
        order.traveler,
        'Escrow Locked — Safe to Purchase Item',
        f"Buyer locked ₹{order.total_escrow_inr} for {order.order_number}. You can now purchase '{order.product_title}' and upload the receipt.",
    )
    return order


@transaction.atomic
def mark_purchased_with_proof(order_id, actor, proof_type: str, image=None, external_url: str = '', caption: str = '', ip: str = None) -> BuyCarryOrder:
    order = BuyCarryOrder.objects.select_for_update().get(pk=order_id)
    if order.traveler_id != actor.id:
        raise PermissionDenied('Only the assigned traveler can upload purchase proofs.')
    if not image and not external_url:
        raise ValidationError('Either an image file or external_url is required.')

    BuyCarryProof.objects.create(
        order=order,
        uploaded_by=actor,
        proof_type=proof_type,
        image=image,
        external_url=external_url,
        caption=caption,
    )

    if order.status == 'ESCROW_LOCKED' and proof_type == 'PURCHASE_RECEIPT':
        validate_transition(order.status, 'PURCHASED')
        order.status = 'PURCHASED'
        order.purchased_at = timezone.now()
        order.save(update_fields=['status', 'purchased_at', 'updated_at'])
        _audit(order, actor, 'ESCROW_LOCKED', 'PURCHASED', 'RECEIPT_UPLOADED', {}, ip)
        _notify(
            order.buyer,
            'Item Purchased & Receipt Uploaded',
            f"Traveler uploaded the purchase receipt for {order.order_number} ({order.product_title}).",
        )
    return order


@transaction.atomic
def mark_in_transit(order_id, actor, flight_number: str = '', ip: str = None) -> tuple[BuyCarryOrder, str]:
    order = BuyCarryOrder.objects.select_for_update().get(pk=order_id)
    if order.traveler_id != actor.id:
        raise PermissionDenied('Only the assigned traveler can mark the order in transit.')
    validate_transition(order.status, 'IN_TRANSIT')

    raw_otp = f"{secrets.randbelow(900000) + 100000}"
    prev_status = order.status
    order.status = 'IN_TRANSIT'
    order.in_transit_at = timezone.now()
    order.otp_hash = make_password(raw_otp)
    order.buyer_otp_code = raw_otp
    order.otp_attempts = 0
    order.otp_generated_at = timezone.now()
    if flight_number:
        order.flight_number = flight_number
    order.save(update_fields=[
        'status', 'in_transit_at', 'otp_hash', 'buyer_otp_code', 'otp_attempts',
        'otp_generated_at', 'flight_number', 'updated_at',
    ])

    _audit(order, actor, prev_status, 'IN_TRANSIT', 'MARKED_IN_TRANSIT', {'flight_number': order.flight_number}, ip)
    _notify(
        order.buyer,
        f"Your Item is In Transit — Handover OTP: {raw_otp}",
        f"Order {order.order_number} is on its way! Share OTP {raw_otp} with the traveler ONLY after inspecting '{order.product_title}'.",
    )
    return order, raw_otp


@transaction.atomic
def complete_order_with_otp(order_id, actor, otp: str, ip: str = None) -> BuyCarryOrder:
    order = BuyCarryOrder.objects.select_for_update().get(pk=order_id)
    if order.traveler_id != actor.id:
        raise PermissionDenied('Only the assigned traveler can verify the delivery OTP.')
    validate_transition(order.status, 'COMPLETED')

    if order.otp_attempts >= MAX_OTP_ATTEMPTS:
        raise ValidationError('Maximum OTP verification attempts exceeded. Please open a support dispute.')

    if not order.otp_hash or not check_password(otp, order.otp_hash):
        order.otp_attempts += 1
        order.save(update_fields=['otp_attempts', 'updated_at'])
        remaining = MAX_OTP_ATTEMPTS - order.otp_attempts
        raise ValidationError(f"Invalid OTP. {remaining} attempt(s) remaining.")

    payout_amount = (order.item_amount_inr + order.delivery_reward_inr).quantize(Decimal('0.01'))
    traveler_wallet, _ = Wallet.objects.select_for_update().get_or_create(user=order.traveler)
    traveler_wallet.balance_available += payout_amount
    traveler_wallet.save(update_fields=['balance_available', 'updated_at'])

    Transaction.objects.create(
        wallet=traveler_wallet,
        amount=payout_amount,
        type='Escrow Release',
        status='Completed',
        description=f"Buy & Carry Payout for {order.order_number} ({order.product_title})",
        reference_id=order.order_number,
    )

    prev_status = order.status
    order.status = 'COMPLETED'
    order.buyer_otp_code = ''
    order.completed_at = timezone.now()
    order.save(update_fields=['status', 'buyer_otp_code', 'completed_at', 'updated_at'])

    if order.offer.request_id:
        BuyCarryRequest.objects.filter(pk=order.offer.request_id).update(status='COMPLETED')

    _audit(order, actor, prev_status, 'COMPLETED', 'OTP_VERIFIED_PAYOUT', {'payout_inr': str(payout_amount)}, ip)
    _notify(
        order.traveler,
        'Payout Released to Wallet!',
        f"₹{payout_amount} has been credited to your wallet for {order.order_number}.",
        category='wallet',
    )
    _notify(
        order.buyer,
        'Buy & Carry Order Completed',
        f"Order {order.order_number} is complete. Thank you for using FlyoraGo!",
    )
    return order


@transaction.atomic
def open_dispute(order_id, actor, reason: str, ip: str = None) -> BuyCarryOrder:
    order = BuyCarryOrder.objects.select_for_update().get(pk=order_id)
    if actor.id not in (order.buyer_id, order.traveler_id):
        raise PermissionDenied('Only order participants can open a dispute.')
    validate_transition(order.status, 'DISPUTED')

    prev_status = order.status
    order.status = 'DISPUTED'
    order.dispute_reason = reason
    order.save(update_fields=['status', 'dispute_reason', 'updated_at'])

    _audit(order, actor, prev_status, 'DISPUTED', 'DISPUTE_OPENED', {'reason': reason}, ip)
    other_user = order.traveler if actor.id == order.buyer_id else order.buyer
    _notify(other_user, f"Dispute Opened on {order.order_number}", f"Reason: {reason}")
    return order


@transaction.atomic
def admin_resolve_dispute(order_id, admin_user, resolution: str, notes: str = '', ip: str = None) -> BuyCarryOrder:
    order = BuyCarryOrder.objects.select_for_update().get(pk=order_id)
    if order.status != 'DISPUTED':
        raise ValidationError('Only DISPUTED orders can be resolved by admin.')

    if resolution == 'REFUND_BUYER':
        target_status = 'REFUNDED'
        buyer_wallet, _ = Wallet.objects.select_for_update().get_or_create(user=order.buyer)
        buyer_wallet.balance_available += order.total_escrow_inr
        buyer_wallet.save(update_fields=['balance_available', 'updated_at'])
        Transaction.objects.create(
            wallet=buyer_wallet,
            amount=order.total_escrow_inr,
            type='Refund',
            status='Completed',
            description=f"Buy & Carry Dispute Refund for {order.order_number}",
            reference_id=order.order_number,
        )
    else:
        target_status = 'COMPLETED'
        payout = (order.item_amount_inr + order.delivery_reward_inr).quantize(Decimal('0.01'))
        traveler_wallet, _ = Wallet.objects.select_for_update().get_or_create(user=order.traveler)
        traveler_wallet.balance_available += payout
        traveler_wallet.save(update_fields=['balance_available', 'updated_at'])
        Transaction.objects.create(
            wallet=traveler_wallet,
            amount=payout,
            type='Escrow Release',
            status='Completed',
            description=f"Buy & Carry Admin Release for {order.order_number}",
            reference_id=order.order_number,
        )

    validate_transition(order.status, target_status)
    order.status = target_status
    order.resolution_notes = notes
    if target_status == 'COMPLETED':
        order.completed_at = timezone.now()
    order.save(update_fields=['status', 'resolution_notes', 'completed_at', 'updated_at'])

    _audit(order, admin_user, 'DISPUTED', target_status, 'ADMIN_RESOLVED', {'resolution': resolution, 'notes': notes}, ip)
    return order
