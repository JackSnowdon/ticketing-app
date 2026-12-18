from django.urls import path

from api.views.manage import ManageVenueListAPIView

urlpatterns = [
    path("venues/", ManageVenueListAPIView.as_view(), name="manage-venue-list"),
]