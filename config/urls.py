from trips.location_views import LocationSearchView
from common.geo_views import GlobalCountriesView, CurrencyResolveView
from django.contrib import admin
from django.conf import settings
from django.urls import path, include, re_path
from django.views.static import serve as media_serve


def cached_media_serve(request, path, document_root=None):
    response = media_serve(request, path, document_root=document_root)
    if response.status_code == 200:
        response['Cache-Control'] = 'public, max-age=31536000, immutable'
    return response
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from profiles.views import KYCStatusView, KYCSubmitView, KYCAdminListView, KYCAdminActionView
from bookings.views import MatchTravellerListView, MatchShipmentListView
from config.views import api_root
from common.admin_views import (
    AdminStatsView, AdminChartDataView,
    AdminTripsListView, AdminBookingsListView, AdminShipmentsListView, AdminUsersListView,
    AdminTripActionView, AdminBookingActionView, AdminShipmentActionView, AdminUserActionView,
    AdminChangeCredentialsView,
    AdminDashboardOverviewView, SenderDashboardOverviewView, TravelerDashboardOverviewView, UserDashboardOverviewView
)
from notifications.views import AdminEmailActivityView
from rest_framework.views import APIView
from common.permissions import IsSystemAdmin

class RunMigrationsView(APIView):
    permission_classes = [IsSystemAdmin]

    def get(self, request):
        from django.core.management import call_command
        from django.http import JsonResponse
        try:
            call_command('migrate', interactive=False)
            return JsonResponse({'status': 'success', 'message': 'All database migrations applied successfully!'})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

    def post(self, request):
        return self.get(request)

urlpatterns = [
    path('api/locations/search/', LocationSearchView.as_view(), name='global_location_search'),
    path('api/locations/search', LocationSearchView.as_view(), name='global_location_search_noslash'),
    path('api/geo/countries/', GlobalCountriesView.as_view(), name='global_countries'),
    path('api/geo/countries', GlobalCountriesView.as_view(), name='global_countries_noslash'),
    path('api/geo/currency/', CurrencyResolveView.as_view(), name='currency_resolve'),
    path('api/geo/currency', CurrencyResolveView.as_view(), name='currency_resolve_noslash'),
    path('api/admin/run-migrations/', RunMigrationsView.as_view(), name='run_migrations'),
    path('', api_root, name='api_root'),
    path('admin/', admin.site.urls),

    # API Schema
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/schema', SpectacularAPIView.as_view(), name='schema_noslash'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/docs', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui_noslash'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    path('api/redoc', SpectacularRedocView.as_view(url_name='schema'), name='redoc_noslash'),

    # ── Consolidated High-Performance Overview Endpoints ──
    path('api/admin/dashboard-overview/', AdminDashboardOverviewView.as_view(), name='admin_dashboard_overview'),
    path('api/sender/dashboard-overview/', SenderDashboardOverviewView.as_view(), name='sender_dashboard_overview'),
    path('api/traveler/dashboard-overview/', TravelerDashboardOverviewView.as_view(), name='traveler_dashboard_overview'),
    path('api/user/dashboard-overview/', UserDashboardOverviewView.as_view(), name='user_dashboard_overview'),


    # ── Admin Panel: Stats & Lists & Chart ──
    path('api/admin/stats/', AdminStatsView.as_view(), name='admin_stats'),
    path('api/admin/stats', AdminStatsView.as_view(), name='admin_stats_noslash'),
    path('api/admin/chart/', AdminChartDataView.as_view(), name='admin_chart'),
    path('api/admin/chart', AdminChartDataView.as_view(), name='admin_chart_noslash'),
    path('api/admin/trips/', AdminTripsListView.as_view(), name='admin_trips'),
    path('api/admin/trips', AdminTripsListView.as_view(), name='admin_trips_noslash'),
    path('api/admin/bookings/', AdminBookingsListView.as_view(), name='admin_bookings'),
    path('api/admin/bookings', AdminBookingsListView.as_view(), name='admin_bookings_noslash'),
    path('api/admin/shipments/', AdminShipmentsListView.as_view(), name='admin_shipments'),
    path('api/admin/shipments', AdminShipmentsListView.as_view(), name='admin_shipments_noslash'),
    path('api/admin/users/', AdminUsersListView.as_view(), name='admin_users'),
    path('api/admin/users', AdminUsersListView.as_view(), name='admin_users_noslash'),
    path('api/admin/change-credentials/', AdminChangeCredentialsView.as_view(), name='admin_change_credentials'),
    path('api/admin/email-activity/', AdminEmailActivityView.as_view(), name='admin_email_activity'),

    # ── Admin Panel: CRUD Actions ──
    path('api/admin/trips/<int:pk>/', AdminTripActionView.as_view(), name='admin_trip_action'),
    path('api/admin/trips/<int:pk>', AdminTripActionView.as_view(), name='admin_trip_action_noslash'),
    path('api/admin/bookings/<int:pk>/', AdminBookingActionView.as_view(), name='admin_booking_action'),
    path('api/admin/bookings/<int:pk>', AdminBookingActionView.as_view(), name='admin_booking_action_noslash'),
    path('api/admin/shipments/<int:pk>/', AdminShipmentActionView.as_view(), name='admin_shipment_action'),
    path('api/admin/shipments/<int:pk>', AdminShipmentActionView.as_view(), name='admin_shipment_action_noslash'),
    path('api/admin/users/<str:pk>/', AdminUserActionView.as_view(), name='admin_user_action'),
    path('api/admin/users/<str:pk>', AdminUserActionView.as_view(), name='admin_user_action_noslash'),

    # Locations Search (All-India Real-Time Geocoding & Pincode Lookup)
    path('api/locations/search/', __import__('apps.common.location_views', fromlist=['LocationSearchView']).LocationSearchView.as_view(), name='location_search'),

    # Core API Modules
    path('api/auth/', include('users.urls_auth')),
    path('api/profiles/', include('profiles.urls')),

    # KYC
    path('api/kyc/status/<str:user_id>/', KYCStatusView.as_view(), name='kyc_status'),
    path('api/kyc/status/<str:user_id>', KYCStatusView.as_view(), name='kyc_status_noslash'),
    path('api/kyc/submit/', KYCSubmitView.as_view(), name='kyc_submit'),
    path('api/kyc/submit', KYCSubmitView.as_view(), name='kyc_submit_noslash'),
    path('api/kyc/admin/list/', KYCAdminListView.as_view(), name='kyc_admin_list'),
    path('api/kyc/admin/list', KYCAdminListView.as_view(), name='kyc_admin_list_noslash'),
    path('api/kyc/admin/action/', KYCAdminActionView.as_view(), name='kyc_admin_action'),
    path('api/kyc/admin/action', KYCAdminActionView.as_view(), name='kyc_admin_action_noslash'),

    path('api/trips/', include('trips.urls')),
    path('api/bookings/', include('bookings.urls')),
    path('api/shipments/', include('shipments.urls')),
    path('api/wallet/', include('wallet.urls')),
    path('api/payments/', include('payments.urls')),
    path('api/chat/', include('chat.urls')),
    path('api/notifications/', include('notifications.urls')),
    path('api/reviews/', include('reviews.urls')),
    path('api/support/', include('support.urls')),
    path('api/flights/', include('flights.urls')),
    path('api/trust/', include('trust_scores.urls')),
    path('api/luggage/', include('luggage_sharing.urls')),
    path('api/ai/', include('ai_assistant.urls')),
    path('api/buy-carry/', include('buy_carry.urls')),

    # Matching Engine
    path('api/matches/find-travellers/<int:shipment_id>/', MatchTravellerListView.as_view(), name='match_travellers_root'),
    path('api/matches/find-shipments/<int:trip_id>/', MatchShipmentListView.as_view(), name='match_shipments_root'),

    # Serve uploaded parcel/verification media files with immutable caching
    re_path(r'^media/(?P<path>.*)$', cached_media_serve, {'document_root': settings.MEDIA_ROOT}),
]

from django.conf import settings
from django.conf.urls.static import static

if settings.MEDIA_ROOT:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

