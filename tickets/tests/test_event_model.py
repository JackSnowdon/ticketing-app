from django.test import TestCase
from django.utils import timezone

from tickets.models import Event, Venue
from tickets.tests.factories import create_user


class EventStatusModelTests(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="The Venue", city="Wolverhampton")

    def create_event(self, **kwargs):
        return Event.objects.create(
            title="Test",
            venue=self.venue,
            starts_at=timezone.now() + timezone.timedelta(days=1),
            **kwargs,
        )

    def test_new_events_default_to_draft_without_a_creator(self):
        event = self.create_event()

        self.assertEqual(event.status, Event.Status.DRAFT)
        self.assertIsNone(event.created_by)

    def test_deleting_the_creator_keeps_the_event(self):
        user = create_user()
        event = self.create_event(created_by=user)

        user.delete()
        event.refresh_from_db()

        self.assertIsNone(event.created_by)