from rest_framework import generics, permissions, status, views, serializers
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from .models import Notification, DevicePushToken
from .serializers import NotificationSerializer
from common.responses import success_response, failure_response
from common.permissions import IsSystemAdmin

class NotificationListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).order_by('-created_at')[:50]

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        serializer = self.get_serializer(queryset, many=True)
        return success_response(data=serializer.data, message="Notifications retrieved successfully")

class NotificationActionResponseSerializer(serializers.Serializer):
    message = serializers.CharField()

class NotificationMarkReadAllView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = serializers.Serializer

    @extend_schema(request=None, responses={200: NotificationActionResponseSerializer})
    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return success_response(message="All notifications marked as read")

class NotificationMarkReadSingleView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = serializers.Serializer

    @extend_schema(request=None, responses={200: NotificationActionResponseSerializer})
    def post(self, request, pk):
        notif = get_object_or_404(Notification, pk=pk, user=request.user)
        notif.is_read = True
        notif.save()
        return success_response(message="Notification marked as read")

class NotificationDeleteSingleView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, pk):
        notif = get_object_or_404(Notification, pk=pk, user=request.user)
        notif.delete()
        return success_response(message="Notification deleted successfully")

class NotificationClearAllView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request):
        Notification.objects.filter(user=request.user).delete()
        return success_response(message="All notifications deleted successfully")

class AdminEmailActivityView(views.APIView):
    permission_classes = [IsSystemAdmin]

    def get(self, request):
        from .models import EmailLog
        logs = EmailLog.objects.all().order_by('-created_at')[:200]
        data = []
        for l in logs:
            data.append({
                'id': l.id,
                'recipient': l.recipient,
                'template': l.template,
                'subject': l.subject,
                'event': l.event,
                'provider': l.provider,
                'status': l.status,
                'messageId': l.message_id or '',
                'createdAt': l.created_at.isoformat() if l.created_at else None,
                'sentAt': l.sent_at.isoformat() if l.sent_at else None,
                'error': l.error or ''
            })
        return success_response(data=data, message="Email activity retrieved successfully")


class RegisterDeviceTokenView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        token = (request.data.get('token') or '').strip()
        platform = (request.data.get('platform') or 'android').strip()[:20]
        if not token:
            return failure_response("Push token is required", status_code=status.HTTP_400_BAD_REQUEST)

        DevicePushToken.objects.update_or_create(
            token=token,
            defaults={
                'user': request.user,
                'platform': platform,
                'is_active': True,
            },
        )
        return success_response(message="Device push token registered")

    def delete(self, request):
        token = (request.data.get('token') or '').strip()
        if token:
            DevicePushToken.objects.filter(user=request.user, token=token).update(is_active=False)
        else:
            DevicePushToken.objects.filter(user=request.user).update(is_active=False)
        return success_response(message="Device push token unregistered")
