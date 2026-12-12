from rest_framework import serializers
from .models import Profile, Address

class ProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source='user.email', read_only=True)
    first_name = serializers.CharField(source='user.first_name', required=False, allow_blank=True)
    last_name = serializers.CharField(source='user.last_name', required=False, allow_blank=True)
    phone_number = serializers.CharField(source='user.phone_number', required=False, allow_blank=True)
    # Accept arbitrarily large base64 data URIs or URLs on input; update() persists them to /media/avatars/
    avatar = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    avatar_url = serializers.CharField(required=False, allow_blank=True, allow_null=True, write_only=True)

    class Meta:
        model = Profile
        fields = (
            'id', 'email', 'first_name', 'last_name', 'phone_number',
            'avatar', 'avatar_url', 'bio', 'languages', 'emergency_contact',
            'pref_fragile', 'pref_electronics', 'pref_documents', 'pref_liquid',
            'kyc_status', 'kyc_rejection_reason', 'level', 'completed_trips', 'rating',
            'deletion_requested', 'deletion_requested_at', 'deletion_reason'
        )
        read_only_fields = (
            'id', 'kyc_status', 'kyc_rejection_reason', 'level', 'completed_trips', 'rating',
            'deletion_requested', 'deletion_requested_at', 'deletion_reason'
        )

    def to_representation(self, instance):
        from common.media_utils import resolve_media_url
        data = super().to_representation(instance)
        resolved = resolve_media_url(data.get('avatar'), request=self.context.get('request')) or ''
        data['avatar'] = resolved
        data['avatar_url'] = resolved
        return data

    def update(self, instance, validated_data):
        from common.media_utils import persist_image_item
        user_data = validated_data.pop('user', {})
        if user_data:
            user = instance.user
            for attr, value in user_data.items():
                setattr(user, attr, value)
            user.save()
            instance.user = user

        raw_avatar_url = validated_data.pop('avatar_url', None)
        has_avatar_key = 'avatar' in validated_data
        raw_avatar = validated_data.pop('avatar', None)
        candidate_avatar = raw_avatar if (raw_avatar is not None and str(raw_avatar).strip()) else raw_avatar_url

        if candidate_avatar is not None and str(candidate_avatar).strip():
            persisted = persist_image_item(str(candidate_avatar).strip(), subdir='avatars')
            if persisted:
                validated_data['avatar'] = persisted
            elif has_avatar_key and not instance.avatar:
                # Ignore invalid transient client-only strings (e.g. file://) without failing other profile fields
                pass
        # Never wipe an existing saved avatar simply because an unhydrated form sent ""
        updated_instance = super().update(instance, validated_data)
        updated_instance.refresh_from_db()
        return updated_instance

class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = ('id', 'tag', 'text', 'created_at')
        read_only_fields = ('id', 'created_at')

class KYCSubmitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        fields = ('kyc_document_type', 'kyc_document_front', 'kyc_document_back', 'kyc_passport', 'kyc_selfie')
        extra_kwargs = {
            'kyc_document_front': {'required': True},
            'kyc_document_back': {'required': True},
            'kyc_passport': {'required': True},
            'kyc_selfie': {'required': True},
        }

class KYCReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[('APPROVED', 'Approved'), ('REJECTED', 'Rejected')])
    rejection_reason = serializers.CharField(required=False, allow_blank=True)

# Documentation helper serializers
class KYCStatusResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
    rejectionReason = serializers.CharField(allow_blank=True)

class KYCSubmitRequestSerializer(serializers.Serializer):
    userId = serializers.CharField(required=True)
    documentType = serializers.CharField(required=False, default="national_id_and_passport")
    frontImage = serializers.CharField(required=True)      # National ID Front Side
    backImage = serializers.CharField(required=True)       # National ID Back Side
    passportImage = serializers.CharField(required=True)   # Passport Bio Page
    selfieImage = serializers.CharField(required=True)     # Live Selfie Photo

class KYCAdminListResponseSerializer(serializers.Serializer):
    userId = serializers.CharField()
    fullName = serializers.CharField()
    email = serializers.EmailField()
    phone = serializers.CharField(allow_blank=True)
    documentType = serializers.CharField()
    frontImage = serializers.CharField(allow_blank=True)
    backImage = serializers.CharField(allow_blank=True)
    passportImage = serializers.CharField(allow_blank=True)
    selfieImage = serializers.CharField(allow_blank=True)
    status = serializers.CharField()
    rejectionReason = serializers.CharField(allow_blank=True)
    submittedAt = serializers.CharField()

class KYCAdminActionSerializer(serializers.Serializer):
    userId = serializers.CharField(required=True)
    action = serializers.ChoiceField(choices=['APPROVE', 'REJECT'], required=True)
    reason = serializers.CharField(required=False, allow_blank=True)

