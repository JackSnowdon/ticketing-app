from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from tickets.models import Booking, BookingItem, Event, TicketType
from tickets.tests.factories import create_user

SHOWCASE_TITLES = {
    "Indie Rock Night",
    "Acoustic Sessions",
    "Electronic Showcase",
    "Comedy Night",
    "Jazz & Soul Evening",
}


class SeedDemoDataTests(TestCase):
    def seed(self, *args):
        call_command("seed_demo_data", *args, stdout=StringIO())

    def test_seeds_published_upcoming_showcase_events(self):
        self.seed()

        events = Event.objects.all()
        self.assertEqual({event.title for event in events}, SHOWCASE_TITLES)
        for event in events:
            self.assertEqual(event.status, Event.Status.PUBLISHED)
            self.assertGreater(event.starts_at, timezone.now())
            self.assertLess(event.doors_open_at, event.starts_at)

    def test_running_twice_creates_no_duplicates(self):
        self.seed()
        event_count = Event.objects.count()
        ticket_count = TicketType.objects.count()

        self.seed()

        self.assertEqual(Event.objects.count(), event_count)
        self.assertEqual(TicketType.objects.count(), ticket_count)

    def test_reseeding_refreshes_stale_dates_and_status(self):
        self.seed()
        Event.objects.update(
            starts_at=timezone.now() - timedelta(days=30),
            status=Event.Status.CANCELLED,
        )

        self.seed()

        for event in Event.objects.all():
            self.assertGreater(event.starts_at, timezone.now())
            self.assertEqual(event.status, Event.Status.PUBLISHED)

    def test_no_test_fixtures_by_default(self):
        self.seed()

        self.assertFalse(Event.objects.filter(title__startswith="[Test]").exists())

    def test_named_fixture_adds_only_that_group(self):
        self.seed("--fixture", "sold-out")

        titles = set(Event.objects.values_list("title", flat=True))
        self.assertIn("[Test] Sold Out Night", titles)
        self.assertNotIn("[Test] Draft Event", titles)

    def test_sold_out_fixture_stock(self):
        self.seed("--fixture", "sold-out")

        event = Event.objects.get(title="[Test] Sold Out Night")
        self.assertEqual(event.ticket_types.get(name="Sold Out").quantity_available, 0)
        self.assertEqual(event.ticket_types.get(name="Last Few").quantity_available, 3)

    def test_all_fixtures_include_every_event_status(self):
        self.seed("--fixtures")

        statuses = set(
            Event.objects.filter(title__startswith="[Test]").values_list(
                "status", flat=True
            )
        )
        self.assertEqual(
            statuses,
            {
                Event.Status.PUBLISHED,
                Event.Status.DRAFT,
                Event.Status.PENDING_APPROVAL,
                Event.Status.CANCELLED,
            },
        )

    def test_reseeding_keeps_stock_in_line_with_active_bookings(self):
        self.seed()
        user = create_user()
        ticket_type = Event.objects.get(title="Indie Rock Night").ticket_types.get(
            name="Standard"
        )
        active = Booking.objects.create(user=user, reference="SEEDTEST0001")
        BookingItem.objects.create(
            booking=active,
            ticket_type=ticket_type,
            quantity=3,
            unit_price=ticket_type.price,
        )
        cancelled = Booking.objects.create(
            user=user,
            reference="SEEDTEST0002",
            status=Booking.Status.CANCELLED,
        )
        BookingItem.objects.create(
            booking=cancelled,
            ticket_type=ticket_type,
            quantity=5,
            unit_price=ticket_type.price,
        )

        self.seed()

        ticket_type.refresh_from_db()
        self.assertEqual(ticket_type.quantity_available, 117)