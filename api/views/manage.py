from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter
from rest_framework import generics, permissions

from api.serializers.manage import (
    ManageEventDetailSerializer,
    ManageEventListSerializer,
    ManageVenueSerializer,
)
from tickets.models import VenueMembership
from tickets.services.events import events_managed_by
from tickets.services.policy import load_roles


class RolesContextMixin:
    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["roles"] = load_roles(self.request.user)
        return context


class ManageVenueListAPIView(RolesContextMixin, generics.ListAPIView):
    """Handles GET /api/manage/venues/."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ManageVenueSerializer
    pagination_class = None

    def get_queryset(self):
        return (
            VenueMembership.objects
            .filter(
                user=self.request.user,
                role__in=[
                    VenueMembership.Role.OWNER,
                    VenueMembership.Role.PROMOTER,
                ],
            )
            .select_related("venue")
        )


class ManageEventListAPIView(RolesContextMixin, generics.ListAPIView):
    """Handles GET /api/manage/events/."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ManageEventListSerializer
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["status", "venue"]
    ordering = ["starts_at"]

    def get_queryset(self):
        return (
            events_managed_by(self.request.user)
            .select_related("venue", "created_by")
        )


class ManageEventDetailAPIView(RolesContextMixin, generics.RetrieveAPIView):
    """Handles GET /api/manage/events/<id>/."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ManageEventDetailSerializer

    def get_queryset(self):
        return (
            events_managed_by(self.request.user)
            .select_related("venue", "created_by")
            .prefetch_related("ticket_types")
        )