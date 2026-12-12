from django.urls import path
from .views import TripListCreateView, TripDetailView, TripUploadPhotosView
from .location_views import LocationSearchView

urlpatterns = [
    path('', TripListCreateView.as_view(), name='trip_list_create'),
    path('<int:pk>', TripDetailView.as_view(), name='trip_detail'),
    path('<int:pk>/', TripDetailView.as_view(), name='trip_detail_slash'),
    path('<int:pk>/upload_photos/', TripUploadPhotosView.as_view(), name='trip_upload_photos'),
    path('<int:pk>/upload_photos', TripUploadPhotosView.as_view(), name='trip_upload_photos_noslash'),
    path('locations/search/', LocationSearchView.as_view(), name='trip_location_search'),
    path('locations/search', LocationSearchView.as_view(), name='trip_location_search_noslash'),
]
