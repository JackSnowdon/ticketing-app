from django.urls import path

from api.views.manage import (
    ManageVenueListAPIView,
    ManageEventListAPIView,
    ManageEventDetailAPIView
)

urlpatterns = [
    path("venues/", ManageVenueListAPIView.as_view(), name="manage-venue-list"),
    path("events/", ManageEventListAPIView.as_view(), name="manage-event-list"),
    path(
        "events/<int:pk>/",
        ManageEventDetailAPIView.as_view(),
        name="manage-event-detail",
    ),
]