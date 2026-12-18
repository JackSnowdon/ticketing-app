from rest_framework import generics, permissions

from api.serializers.manage import ManageVenueSerializer
from tickets.models import VenueMembership


class ManageVenueListAPIView(generics.ListAPIView):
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