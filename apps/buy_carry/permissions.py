from rest_framework import permissions


class IsOrderParticipant(permissions.BasePermission):
    """Allow access only to the Buyer, Traveler, or System Admin of the order."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, 'role', '') == 'admin' or user.is_staff or user.is_superuser:
            return True
        return obj.buyer_id == user.id or obj.traveler_id == user.id
