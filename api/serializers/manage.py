from rest_framework import serializers

from api.serializers.events import VenueSerializer
from tickets.models import Event, TicketType, Venue, VenueMembership
from tickets.services.events import available_actions, venues_managed_by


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


class ManageTicketTypeInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = TicketType
        fields = ["name", "price", "quantity_total", "max_per_booking"]
        extra_kwargs = {
            "price": {"min_value": 0},
            "quantity_total": {"min_value": 1},
            "max_per_booking": {"min_value": 1},
        }

    def validate(self, attrs):
        max_per_booking = attrs.get("max_per_booking")

        if max_per_booking is not None and max_per_booking > attrs["quantity_total"]:
            raise serializers.ValidationError(
                {"max_per_booking": "Cannot exceed the total quantity."}
            )

        return attrs


class ManageEventWriteSerializer(serializers.ModelSerializer):
    venue = serializers.PrimaryKeyRelatedField(queryset=Venue.objects.none())
    ticket_types = ManageTicketTypeInputSerializer(many=True, required=False)

    class Meta:
        model = Event
        fields = [
            "venue",
            "title",
            "description",
            "starts_at",
            "doors_open_at",
            "ticket_types",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")

        if request is not None and "venue" in self.fields:
            self.fields["venue"].queryset = venues_managed_by(request.user)

    def validate_ticket_types(self, value):
        names = [item["name"].strip().lower() for item in value]

        if len(names) != len(set(names)):
            raise serializers.ValidationError(
                "Ticket type names must be unique within an event."
            )

        return value

    def validate(self, attrs):
        starts_at = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        doors_open_at = attrs.get(
            "doors_open_at", getattr(self.instance, "doors_open_at", None)
        )

        if starts_at and doors_open_at and doors_open_at > starts_at:
            raise serializers.ValidationError(
                {"doors_open_at": "Doors cannot open after the event starts."}
            )

        return attrs


class ManageEventUpdateSerializer(ManageEventWriteSerializer):
    venue = None

    class Meta(ManageEventWriteSerializer.Meta):
        fields = [
            name
            for name in ManageEventWriteSerializer.Meta.fields
            if name != "venue"
        ]
        extra_kwargs = {
            "title": {"required": False},
            "starts_at": {"required": False},
        }