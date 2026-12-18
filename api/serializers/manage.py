from rest_framework import serializers

from tickets.models import VenueMembership


class ManageVenueSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="venue.id", read_only=True)
    name = serializers.CharField(source="venue.name", read_only=True)
    city = serializers.CharField(source="venue.city", read_only=True)

    class Meta:
        model = VenueMembership
        fields = ["id", "name", "city", "role"]