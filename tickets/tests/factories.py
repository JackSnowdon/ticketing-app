from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import Address
from tickets.models import Event, Ticket, TicketType, Venue
from tickets.services.bookings import build_ticket_reference

User = get_user_model()


def create_user(
    username="testuser",
    password="testpass123",
    email=None,
    date_of_birth=None,
    address_data=None,
):
    if email is None:
        email = f"{username}@example.com"

    if date_of_birth is None:
        date_of_birth = date(1995, 1, 1)

    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        date_of_birth=date_of_birth,
    )

    if address_data is not None:
        Address.objects.create(user=user, **address_data)

    return user


def create_event_with_tickets(
    *,
    standard_available=10,
    vip_available=2,
    starts_in_days=7,
):
    venue = Venue.objects.create(
        name="Test Venue",
        city="Wolverhampton",
    )

    event = Event.objects.create(
        title="Test Event",
        venue=venue,
        starts_at=timezone.now() + timezone.timedelta(days=starts_in_days),
        status=Event.Status.PUBLISHED,
    )

    standard = TicketType.objects.create(
        event=event,
        name="Standard",
        price=25,
        quantity_total=standard_available,
        quantity_available=standard_available,
        max_per_booking=4,
    )

    vip = TicketType.objects.create(
        event=event,
        name="VIP",
        price=45,
        quantity_total=vip_available,
        quantity_available=vip_available,
        max_per_booking=5,
    )

    return event, standard, vip


def create_ticket(booking_item, **kwargs):
    booking = booking_item.booking
    number = Ticket.objects.filter(booking_item__booking=booking).count() + 1

    return Ticket.objects.create(
        booking_item=booking_item,
        reference=build_ticket_reference(booking, number),
        **kwargs,
    )


def create_event_at_venue(
    *,
    venue,
    created_by=None,
    status=Event.Status.DRAFT,
    with_ticket_type=True,
    **overrides,
):
    now = timezone.now()
    values = {
        "title": "Gig",
        "venue": venue,
        "starts_at": now + timedelta(days=7),
        "doors_open_at": now + timedelta(days=7, hours=-1),
        "status": status,
        "created_by": created_by,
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