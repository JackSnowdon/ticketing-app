from datetime import timedelta
from unittest import mock

from django.utils import timezone

from tickets.models import Event, TicketType, VenueMembership
from tickets.services.events import create_draft_event
from tickets.exceptions import (
    EventPermissionError,
)

from tickets.tests.factories import create_user
from tickets.tests.test_event_transitions import EventTransitionTestCase


class CreateDraftEventTests(EventTransitionTestCase):
    def setUp(self):
        super().setUp()
        self.door = create_user(username="creation_door")
        self.outsider = create_user(username="creation_outsider")
        VenueMembership.objects.create(
            user=self.door,
            venue=self.venue,
            role=VenueMembership.Role.DOOR_STAFF,
        )
    
    def data(self):
        return {
            "venue": self.venue,
            "title": "Gig",
            "starts_at": timezone.now() + timedelta(days=30),
            "ticket_types": [
                {
                    "name": "Standard",
                    "price": 10,
                    "quantity_total": 50,
                    "max_per_booking": 4,
                }
            ],
        }

    def test_creates_a_draft_owned_by_the_user_with_full_stock(self):
        event = create_draft_event(self.promoter, self.data())

        self.assertEqual(event.status, Event.Status.DRAFT)
        self.assertEqual(event.created_by, self.promoter)
        ticket_type = event.ticket_types.get()
        self.assertEqual(ticket_type.quantity_available, 50)

    def test_users_without_manage_rights_are_refused(self):
        for user in (self.door, self.outsider):
            with self.subTest(user=user.username):
                with self.assertRaises(EventPermissionError):
                    create_draft_event(user, self.data())

        self.assertEqual(Event.objects.count(), 0)

    def test_nothing_is_saved_if_ticket_types_fail(self):
        with mock.patch.object(
            TicketType.objects, "bulk_create", side_effect=RuntimeError
        ):
            with self.assertRaises(RuntimeError):
                create_draft_event(self.owner, self.data())

        self.assertEqual(Event.objects.count(), 0)