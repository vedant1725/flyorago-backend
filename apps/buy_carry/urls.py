from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    BuyCarryRequestViewSet,
    BuyCarryAvailabilityViewSet,
    BuyCarryOfferViewSet,
    BuyCarryOrderViewSet,
    BuyCarryAdminOrderViewSet,
    LiveFXRatesView,
    AIProductLookupView,
)

router = DefaultRouter()
router.register(r'requests', BuyCarryRequestViewSet, basename='buycarry-request')
router.register(r'availabilities', BuyCarryAvailabilityViewSet, basename='buycarry-availability')
router.register(r'offers', BuyCarryOfferViewSet, basename='buycarry-offer')
router.register(r'orders', BuyCarryOrderViewSet, basename='buycarry-order')
router.register(r'admin/orders', BuyCarryAdminOrderViewSet, basename='buycarry-admin-order')

urlpatterns = [
    path('fx-rates/', LiveFXRatesView.as_view(), name='buycarry-fx-rates'),
    path('ai-lookup/', AIProductLookupView.as_view(), name='buycarry-ai-lookup'),
    path('', include(router.urls)),
]
