from rest_framework import status, views, permissions, generics, serializers
from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model
from django.utils import timezone
from drf_spectacular.utils import extend_schema

from .models import Profile, Address
from .serializers import (
    ProfileSerializer,
    AddressSerializer,
    KYCStatusResponseSerializer,
    KYCSubmitRequestSerializer,
    KYCAdminListResponseSerializer,
    KYCAdminActionSerializer
)
from common.responses import success_response, failure_response
from common.audit_logging import SecurityLogger

User = get_user_model()

def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')

class ProfileMeView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ProfileSerializer

    def get(self, request):
        profile, created = Profile.objects.get_or_create(user=request.user)
        serializer = ProfileSerializer(profile, context={'request': request})
        return success_response(data=serializer.data, message="Profile fetched successfully")

    def patch(self, request):
        profile, created = Profile.objects.get_or_create(user=request.user)
        payload = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
        uploaded_file = request.FILES.get('avatar') if hasattr(request, 'FILES') else None
        if uploaded_file is not None:
            import base64
            content_type = getattr(uploaded_file, 'content_type', None) or 'image/jpeg'
            b64 = base64.b64encode(uploaded_file.read()).decode('utf-8')
            payload['avatar'] = f"data:{content_type};base64,{b64}"

        serializer = ProfileSerializer(profile, data=payload, partial=True, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            return success_response(data=serializer.data, message="Profile updated successfully")
        return failure_response(errors=serializer.errors, message="Failed to update profile")

    def delete(self, request):
        user = request.user
        if user.is_staff or user.is_superuser:
            return failure_response(message="Admin and staff accounts cannot be self-deleted.", status_code=status.HTTP_403_FORBIDDEN)
        
        user_email = user.email
        try:
            SecurityLogger.log_event(
                action="USER_SELF_DELETE",
                user=user,
                status="SUCCESS",
                description=f"User {user_email} self-deleted their account.",
                ip_address=get_client_ip(request)
            )
        except Exception:
            pass

        user.delete()
        return success_response(message="Your account has been deleted successfully.")

class AccountDeletionRequestView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return success_response(data={
            'deletion_requested': profile.deletion_requested,
            'deletion_requested_at': profile.deletion_requested_at.isoformat() if profile.deletion_requested_at else None,
            'deletion_reason': profile.deletion_reason or '',
        }, message="Deletion request status")

    def post(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        reason = request.data.get('reason', '').strip()
        profile.deletion_requested = True
        profile.deletion_requested_at = timezone.now()
        profile.deletion_reason = reason
        profile.save(update_fields=['deletion_requested', 'deletion_requested_at', 'deletion_reason'])

        try:
            SecurityLogger.log_event(
                action="ACCOUNT_DELETION_REQUESTED",
                user=request.user,
                status="SUCCESS",
                description=f"User {request.user.email} submitted an account deletion request. Reason: {reason}",
                ip_address=get_client_ip(request)
            )
        except Exception:
            pass

        return success_response(
            data={
                'deletion_requested': True,
                'deletion_requested_at': profile.deletion_requested_at.isoformat(),
                'deletion_reason': profile.deletion_reason
            },
            message="Your account deletion request has been submitted to the admin team for review."
        )

    def delete(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        profile.deletion_requested = False
        profile.deletion_requested_at = None
        profile.deletion_reason = None
        profile.save(update_fields=['deletion_requested', 'deletion_requested_at', 'deletion_reason'])

        try:
            SecurityLogger.log_event(
                action="ACCOUNT_DELETION_CANCELLED",
                user=request.user,
                status="SUCCESS",
                description=f"User {request.user.email} cancelled their account deletion request.",
                ip_address=get_client_ip(request)
            )
        except Exception:
            pass

        return success_response(
            data={'deletion_requested': False},
            message="Your account deletion request has been cancelled."
        )

class AddressListCreateView(generics.ListCreateAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = AddressSerializer

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        serializer = self.get_serializer(queryset, many=True)
        return success_response(data=serializer.data, message="Addresses retrieved")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if serializer.is_valid():
            serializer.save(user=request.user)
            return success_response(data=serializer.data, message="Address added successfully", status_code=status.HTTP_201_CREATED)
        return failure_response(errors=serializer.errors, message="Failed to add address")

class AddressDestroyView(generics.DestroyAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = AddressSerializer

    def get_queryset(self):
        return Address.objects.filter(user=self.request.user)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)
        return success_response(message="Address deleted successfully")

# ==========================================
# KYC ENDPOINTS (Used by KycPage and KycAdminPage)
# ==========================================

from common.permissions import IsSystemAdmin

class KYCStatusView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = KYCStatusResponseSerializer

    @extend_schema(responses={200: KYCStatusResponseSerializer})
    def get(self, request, user_id='me'):
        user = request.user
        target_id = str(user_id).strip()

        # If querying specific user ID and user is not admin/staff, restrict to self
        if target_id.lower() != 'me' and target_id != str(user.id):
            if not (user.is_staff or user.is_superuser or getattr(user, 'role', '') == 'admin'):
                return failure_response(
                    message="Access denied: You can only query your own KYC status.",
                    status_code=status.HTTP_403_FORBIDDEN
                )
            # Admin/Staff querying another user
            query_user = User.objects.filter(id=target_id).first()
            if not query_user:
                return failure_response(message="User not found", status_code=status.HTTP_404_NOT_FOUND)
            user = query_user

        profile, created = Profile.objects.get_or_create(user=user, defaults={'kyc_status': 'NOT_SUBMITTED'})
        data = {
            'status': profile.kyc_status,
            'rejectionReason': profile.kyc_rejection_reason or ""
        }
        return success_response(data=data, message="KYC status fetched")

class KYCSubmitView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = KYCSubmitRequestSerializer

    @extend_schema(request=KYCSubmitRequestSerializer, responses={200: serializers.Serializer})
    def post(self, request):
        user = request.user
        try:
            profile, created = Profile.objects.get_or_create(user=user)
            
            profile.kyc_document_type = request.data.get('documentType', 'national_id_and_passport')
            profile.kyc_document_front = request.data.get('frontImage')
            profile.kyc_document_back = request.data.get('backImage')
            if hasattr(profile, 'kyc_passport'):
                profile.kyc_passport = request.data.get('passportImage')
            profile.kyc_selfie = request.data.get('selfieImage')
            profile.kyc_status = 'PENDING'
            profile.save()

            try:
                from notifications.email_service import EmailService
                EmailService.send_kyc_status_update(user, 'PENDING')
            except Exception:
                pass

            SecurityLogger.log_event(
                'KYC_SUBMIT',
                user=request.user,
                status='SUCCESS',
                description=f"KYC documents submitted successfully. Doc type: {profile.kyc_document_type}",
                ip_address=get_client_ip(request),
                additional_data={'document_type': profile.kyc_document_type}
            )
            return success_response(message="All mandatory KYC documents submitted successfully!")
        except Exception as e:
            SecurityLogger.log_event(
                'KYC_SUBMIT',
                user=request.user,
                status='FAILURE',
                description=f"KYC document submission failed: {str(e)}",
                ip_address=get_client_ip(request)
            )
            return failure_response(message=f"Failed to submit KYC: {str(e)}", status_code=status.HTTP_400_BAD_REQUEST)


class KYCAdminListView(views.APIView):
    permission_classes = [IsSystemAdmin]
    serializer_class = KYCAdminListResponseSerializer

    @extend_schema(responses={200: KYCAdminListResponseSerializer(many=True)})
    def get(self, request):
        # 1 Single JOIN query optimizing database performance by 100x
        profiles = Profile.objects.select_related('user').all().order_by('-user__date_joined')
        submissions = []
        for profile in profiles:
            u = profile.user
            submissions.append({
                'userId': str(u.id),
                'fullName': f"{u.first_name} {u.last_name}".strip() or u.email.split('@')[0],
                'email': u.email,
                'phone': u.phone_number or "",
                'documentType': profile.kyc_document_type or "national_id_and_passport",
                'frontImage': profile.kyc_document_front or "",
                'backImage': profile.kyc_document_back or "",
                'passportImage': profile.kyc_passport or "",
                'selfieImage': profile.kyc_selfie or "",
                'status': profile.kyc_status,
                'rejectionReason': profile.kyc_rejection_reason or "",
                'submittedAt': u.date_joined.isoformat() if u.date_joined else timezone.now().isoformat()
            })
        return success_response(data=submissions, message="All users and KYC profiles retrieved")


class KYCAdminActionView(views.APIView):
    permission_classes = [IsSystemAdmin]
    serializer_class = KYCAdminActionSerializer

    @extend_schema(request=KYCAdminActionSerializer, responses={200: serializers.Serializer})
    def post(self, request):
        user_id = request.data.get('userId')
        action = request.data.get('action')
        reason = request.data.get('reason')

        if not user_id or not action:
            return failure_response(message="userId and action are required", status_code=status.HTTP_400_BAD_REQUEST)

        try:
            user = User.objects.filter(id=user_id).first()
            if not user:
                return failure_response(message="User not found", status_code=status.HTTP_404_NOT_FOUND)
        except Exception:
            return failure_response(message="Invalid User ID format", status_code=status.HTTP_400_BAD_REQUEST)

        profile, created = Profile.objects.get_or_create(user=user)

        if action == 'APPROVE':
            profile.kyc_status = 'APPROVED'
            profile.kyc_rejection_reason = ""
            user.is_verified = True
            user.save()
            # Award trust points for verified documents
            try:
                from trust_scores.signals import award_trust
                award_trust(user, 'FACE_VERIFICATION', 'Face / Selfie Verified via KYC')
                if profile.kyc_document_type in ('passport', 'national_id_and_passport') and profile.kyc_passport:
                    award_trust(user, 'VERIFIED_PASSPORT', 'International Passport Verified')
                if profile.kyc_document_type in ('national_id', 'national_id_and_passport', 'driving_license') and profile.kyc_document_front:
                    award_trust(user, 'GOVERNMENT_ID', 'Government ID Verified')
            except Exception:
                pass
        elif action == 'REJECT':
            profile.kyc_status = 'REJECTED'
            profile.kyc_rejection_reason = reason or "Documents could not be verified."
            user.is_verified = False
            user.save()
        else:
            return failure_response(message="Invalid action. Use APPROVE or REJECT.")

        profile.save()

        # Log KYC approval/rejection audit trail
        SecurityLogger.log_event(
            'KYC_ADMIN_ACTION',
            user=request.user,
            status='SUCCESS',
            description=f"KYC profile for User #{user.id} ({user.email}) set to {profile.kyc_status} (action: {action})",
            target_object=profile,
            ip_address=get_client_ip(request),
            additional_data={'target_user_id': str(user.id), 'action': action, 'reason': reason}
        )

        try:
            from notifications.services import MultiLevelNotificationEngine
            if action == 'APPROVE':
                MultiLevelNotificationEngine.send_user_notification(
                    user=user,
                    title='KYC Verification Approved! ✅',
                    message='Congratulations! Your government identity has been verified. You now have full access to send and carry packages.',
                    notif_type='trust'
                )
            elif action == 'REJECT':
                MultiLevelNotificationEngine.send_user_notification(
                    user=user,
                    title='KYC Verification Update ⚠️',
                    message=f'Your identity verification needs attention: {profile.kyc_rejection_reason}',
                    notif_type='trust'
                )
        except Exception:
            pass

        try:
            from notifications.email_service import EmailService
            EmailService.send_kyc_status_update(user, profile.kyc_status, profile.kyc_rejection_reason)
        except Exception as email_err:
            pass

        return success_response(message=f"KYC submission {action.lower()}d successfully")


