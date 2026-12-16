from collections import Counter
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import NamedTuple
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from tickets.models import Booking, BookingItem, Event, TicketType, Venue

LONDON = ZoneInfo("Europe/London")
THU, FRI, SAT = 3, 4, 5
ACTIVE_BOOKING_STATUSES = (Booking.Status.PENDING, Booking.Status.CONFIRMED)


class TicketSpec(NamedTuple):
    name: str
    price: Decimal
    total: int
    max_per_booking: int = 4
    available: int | None = None  # fixed override, e.g. 0 for sold out


def weekly(weekday, *, weeks=0, at=(20, 0), doors_before=1):
    """Next given weekday (plus N weeks) at a fixed London time."""

    def resolve():
        today = timezone.localtime(timezone.now(), LONDON).date()
        days_until = (weekday - today.weekday()) % 7 or 7
        day = today + timedelta(days=days_until, weeks=weeks)
        starts_at = datetime.combine(day, time(*at), tzinfo=LONDON)
        doors = (
            starts_at - timedelta(hours=doors_before)
            if doors_before is not None
            else None
        )
        return starts_at, doors

    return resolve


def from_now(*, starts_in, doors_in=None):
    """Schedule relative to the moment the command runs."""

    def resolve():
        now = timezone.now()
        doors = now + doors_in if doors_in is not None else None
        return now + starts_in, doors

    return resolve


VENUES = {
    "kks-steel-mill": {
        "name": "KK's Steel Mill",
        "city": "Wolverhampton",
        "address": "South Street, Wolverhampton",
    },
    "o2-academy": {
        "name": "O2 Academy",
        "city": "Birmingham",
        "address": "52-54 Bristol Street, Birmingham",
    },
    "the-halls": {
        "name": "The Halls",
        "city": "Wolverhampton",
        "address": "North Street, Wolverhampton",
    },
}

SHOWCASE = [
    {
        "title": "Indie Rock Night",
        "description": "An evening of local and touring indie rock bands.",
        "venue": "kks-steel-mill",
        "schedule": weekly(FRI, weeks=0, at=(20, 0)),
        "tickets": [
            TicketSpec("Standard", Decimal("22.50"), 120, 4),
            TicketSpec("VIP", Decimal("45.00"), 20, 2),
        ],
    },
    {
        "title": "Acoustic Sessions",
        "description": "Intimate acoustic performances from emerging artists.",
        "venue": "the-halls",
        "schedule": weekly(SAT, weeks=1, at=(19, 30)),
        "tickets": [
            TicketSpec("Standard", Decimal("18.00"), 80, 4),
            TicketSpec("Balcony", Decimal("28.00"), 30, 4),
        ],
    },
    {
        "title": "Electronic Showcase",
        "description": "A night of electronic music, visuals, and late DJs.",
        "venue": "o2-academy",
        "schedule": weekly(FRI, weeks=2, at=(21, 0), doors_before=2),
        "tickets": [
            TicketSpec("Standard", Decimal("27.50"), 250, 6),
            TicketSpec("VIP", Decimal("65.00"), 40, 4),
        ],
    },
    {
        "title": "Comedy Night",
        "description": "A stand-up comedy showcase featuring regional acts.",
        "venue": "kks-steel-mill",
        "schedule": weekly(THU, weeks=3, at=(20, 0)),
        "tickets": [TicketSpec("Standard", Decimal("16.00"), 100, 4)],
    },
    {
        "title": "Jazz & Soul Evening",
        "description": "Live jazz, soul, and Motown classics.",
        "venue": "the-halls",
        "schedule": weekly(SAT, weeks=4, at=(19, 30)),
        "tickets": [
            TicketSpec("Standard", Decimal("24.00"), 90, 4),
            TicketSpec("VIP", Decimal("48.00"), 15, 2),
        ],
    },
]

FIXTURES = {
    "sold-out": [
        {
            "title": "[Test] Sold Out Night",
            "description": "Test fixture: one sold-out type and one nearly sold out.",
            "venue": "o2-academy",
            "schedule": weekly(FRI, weeks=1, at=(20, 0)),
            "tickets": [
                TicketSpec("Sold Out", Decimal("25.00"), 50, 4, available=0),
                TicketSpec("Last Few", Decimal("40.00"), 20, 2, available=3),
            ],
        },
    ],
    "doors-open": [
        {
            "title": "[Test] Doors Open Now",
            "description": "Test fixture: doors have opened, so booking is closed.",
            "venue": "kks-steel-mill",
            "schedule": from_now(
                starts_in=timedelta(hours=3), doors_in=timedelta(hours=-1)
            ),
            "tickets": [TicketSpec("Standard", Decimal("15.00"), 40, 4)],
        },
    ],
    "no-door-time": [
        {
            "title": "[Test] No Door Time",
            "description": "Test fixture: no doors_open_at, so booking closes at the start time.",
            "venue": "the-halls",
            "schedule": weekly(THU, weeks=1, at=(20, 0), doors_before=None),
            "tickets": [TicketSpec("Standard", Decimal("12.00"), 60, 4)],
        },
    ],
    "past-event": [
        {
            "title": "[Test] Past Event",
            "description": "Test fixture: published but already over.",
            "venue": "kks-steel-mill",
            "schedule": from_now(
                starts_in=timedelta(days=-7),
                doors_in=timedelta(days=-7, hours=-1),
            ),
            "tickets": [TicketSpec("Standard", Decimal("10.00"), 30, 4)],
        },
    ],
    "unpublished": [
        {
            "title": "[Test] Draft Event",
            "description": "Test fixture: draft, hidden from the public API.",
            "venue": "the-halls",
            "status": Event.Status.DRAFT,
            "schedule": weekly(FRI, weeks=2, at=(20, 0)),
            "tickets": [TicketSpec("Standard", Decimal("14.00"), 50, 4)],
        },
        {
            "title": "[Test] Pending Approval Event",
            "description": "Test fixture: waiting for approval.",
            "venue": "o2-academy",
            "status": Event.Status.PENDING_APPROVAL,
            "schedule": weekly(SAT, weeks=2, at=(20, 0)),
            "tickets": [TicketSpec("Standard", Decimal("14.00"), 50, 4)],
        },
        {
            "title": "[Test] Cancelled Event",
            "description": "Test fixture: cancelled after publication.",
            "venue": "kks-steel-mill",
            "status": Event.Status.CANCELLED,
            "schedule": weekly(THU, weeks=2, at=(20, 0)),
            "tickets": [TicketSpec("Standard", Decimal("14.00"), 50, 4)],
        },
    ],
}


class Command(BaseCommand):
    help = (
        "Create or refresh demo venues, events, and ticket types. "
        "Use --fixture NAME or --fixtures to add [Test] events."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--fixture",
            action="append",
            choices=sorted(FIXTURES),
            default=[],
            help="Add one named test fixture group (repeatable).",
        )
        parser.add_argument(
            "--fixtures",
            action="store_true",
            help="Add every test fixture group.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        groups = sorted(FIXTURES) if options["fixtures"] else options["fixture"]

        venues = {key: self.get_or_create_venue(**data) for key, data in VENUES.items()}

        specs = list(SHOWCASE)
        for group in groups:
            specs.extend(FIXTURES[group])

        counts = Counter()
        for spec in specs:
            self.seed_event(spec, venues, counts)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: events {counts['events_created']} created, "
                f"{counts['events_updated']} updated; ticket types "
                f"{counts['tickets_created']} created, "
                f"{counts['tickets_updated']} updated."
            )
        )

    def seed_event(self, spec, venues, counts):
        starts_at, doors_open_at = spec["schedule"]()

        event, created = Event.objects.update_or_create(
            title=spec["title"],
            venue=venues[spec["venue"]],
            defaults={
                "description": spec["description"],
                "starts_at": starts_at,
                "doors_open_at": doors_open_at,
                "status": spec.get("status", Event.Status.PUBLISHED),
            },
        )
        counts["events_created" if created else "events_updated"] += 1

        for ticket in spec["tickets"]:
            _, ticket_created = TicketType.objects.update_or_create(
                event=event,
                name=ticket.name,
                defaults={
                    "price": ticket.price,
                    "quantity_total": ticket.total,
                    "quantity_available": self.available_for(event, ticket),
                    "max_per_booking": ticket.max_per_booking,
                },
            )
            counts["tickets_created" if ticket_created else "tickets_updated"] += 1

    def available_for(self, event, ticket):
        if ticket.available is not None:
            return ticket.available

        booked = (
            BookingItem.objects.filter(
                ticket_type__event=event,
                ticket_type__name=ticket.name,
                booking__status__in=ACTIVE_BOOKING_STATUSES,
            ).aggregate(total=Sum("quantity"))["total"]
            or 0
        )
        return max(ticket.total - booked, 0)

    def get_or_create_venue(self, *, name, city, address):
        venue, _ = Venue.objects.get_or_create(
            name=name,
            city=city,
            defaults={"address": address},
        )
        return venue