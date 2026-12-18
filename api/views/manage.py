from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter
from rest_framework import generics, permissions, status
from rest_framework.response import Response

from api.serializers.manage import (
    ManageEventDetailSerializer,
    ManageEventListSerializer,
    ManageEventUpdateSerializer,
    ManageEventWriteSerializer,
    ManageVenueSerializer,
)
from tickets.models import VenueMembership
from tickets.services.events import create_draft_event, events_managed_by, update_draft_event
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


class ManageEventListAPIView(RolesContextMixin, generics.ListCreateAPIView):
    """Handles GET /api/manage/events/."""

    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["status", "venue"]
    ordering = ["starts_at"]

    def get_queryset(self):
        return (
            events_managed_by(self.request.user)
            .select_related("venue", "created_by")
        )

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ManageEventWriteSerializer
        return ManageEventListSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        event = create_draft_event(request.user, serializer.validated_data)

        event = (
            self.get_queryset()
            .prefetch_related("ticket_types")
            .get(pk=event.pk)
        )
        output = ManageEventDetailSerializer(
            event, context=self.get_serializer_context()
        )
        return Response(output.data, status=status.HTTP_201_CREATED)


class ManageEventDetailAPIView(RolesContextMixin, generics.RetrieveUpdateAPIView):
    """Handles GET /api/manage/events/<id>/."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ManageEventDetailSerializer

    def get_queryset(self):
        return (
            events_managed_by(self.request.user)
            .select_related("venue", "created_by")
            .prefetch_related("ticket_types")
        )

    http_method_names = ["get", "patch", "head", "options"]

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return ManageEventUpdateSerializer
        return ManageEventDetailSerializer

    def update(self, request, *args, **kwargs):
        event = self.get_object()
        serializer = self.get_serializer(event, data=request.data)
        serializer.is_valid(raise_exception=True)
        update_draft_event(request.user, event, serializer.validated_data)

        event = self.get_queryset().get(pk=event.pk)
        output = ManageEventDetailSerializer(
            event, context=self.get_serializer_context()
        )
        return Response(output.data)