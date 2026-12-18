from rest_framework import serializers

from api.serializers.events import VenueSerializer
from tickets.models import Event, TicketType, VenueMembership
from tickets.services.events import available_actions


class ManageVenueSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="venue.id", read_only=True)
    name = serializers.CharField(source="venue.name", read_only=True)
    city = serializers.CharField(source="venue.city", read_only=True)

    class Meta:
        model = VenueMembership
        fields = ["id", "name", "city", "role"]


class ManageTicketTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketType
        fields = [
            "id",
            "name",
            "price",
            "quantity_total",
            "quantity_available",
            "max_per_booking",
        ]


class ManageEventListSerializer(serializers.ModelSerializer):
    venue = VenueSerializer(read_only=True)
    created_by_name = serializers.CharField(
        source="created_by.username",
        read_only=True,
        default=None,
    )
    actions = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            "id",
            "title",
            "venue",
            "starts_at",
            "doors_open_at",
            "status",
            "created_by_name",
            "actions",
        ]

    def get_actions(self, obj):
        return available_actions(
            self.context["request"].user,
            obj,
            roles=self.context.get("roles"),
        )


class ManageEventDetailSerializer(ManageEventListSerializer):
    ticket_types = ManageTicketTypeSerializer(many=True, read_only=True)

    class Meta(ManageEventListSerializer.Meta):
        fields = ManageEventListSerializer.Meta.fields + [
            "description",
            "ticket_types",
        ]