from datetime import timedelta

from django.utils import timezone
from django.test import TestCase

from api.tests.manage_base import Role
from tickets.models import Event, TicketType, Venue, VenueMembership
from tickets.tests.factories import create_user

Status = Event.Status

class EventTransitionTestCase(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="KK's", city="Wolverhampton")
        self.owner = create_user(username="owner")
        self.promoter = create_user(username="promoter")
        self.other_promoter = create_user(username="other_promoter")
        self.outsider = create_user(username="outsider")

        for user, role in [
            (self.owner, Role.OWNER),
            (self.promoter, Role.PROMOTER),
            (self.other_promoter, Role.PROMOTER),
        ]:
            VenueMembership.objects.create(user=user, venue=self.venue, role=role)

    def make_event(self, *, status=Status.DRAFT, with_ticket_type=True, **overrides):
        now = timezone.now()
        values = {
            "title": "Gig",
            "venue": self.venue,
            "starts_at": now + timedelta(days=7),
            "doors_open_at": now + timedelta(days=7, hours=-1),
            "status": status,
            "created_by": self.promoter,
        }
        values.update(overrides)
        event = Event.objects.create(**values)

        if with_ticket_type:
            TicketType.objects.create(
                event=event,
                name="Standard",
                price=10,
                quantity_total=50,
                quantity_available=50,
            )

        return event

    def assertStatus(self, event, status):
        event.refresh_from_db()
        self.assertEqual(event.status, status)