from rest_framework.test import APITestCase

from tickets.models import Event, Venue, VenueMembership
from tickets.tests.factories import create_event_at_venue, create_user

Role = VenueMembership.Role
Status = Event.Status

ROW_KEYS = {
    "id",
    "title",
    "venue",
    "starts_at",
    "doors_open_at",
    "status",
    "created_by_name",
    "actions",
}
DETAIL_KEYS = ROW_KEYS | {"description", "ticket_types"}
TICKET_TYPE_KEYS = {
    "id",
    "name",
    "price",
    "quantity_total",
    "quantity_available",
    "max_per_booking",
}

class ManageEventTestCase(APITestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="KK's", city="Wolverhampton")
        self.owner = create_user(username="owner")
        self.promoter = create_user(username="promoter")
        self.other_promoter = create_user(username="other_promoter")
        self.door = create_user(username="door")
        self.outsider = create_user(username="outsider")

        for user, role in [
            (self.owner, Role.OWNER),
            (self.promoter, Role.PROMOTER),
            (self.other_promoter, Role.PROMOTER),
            (self.door, Role.DOOR_STAFF),
        ]:
            VenueMembership.objects.create(user=user, venue=self.venue, role=role)

    def make_event(self, **kwargs):
        kwargs.setdefault("created_by", self.promoter)
        return create_event_at_venue(venue=self.venue, **kwargs)