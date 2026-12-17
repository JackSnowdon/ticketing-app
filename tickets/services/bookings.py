import uuid

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone

from tickets.exceptions import (
    BookingClosedError,
    EventNotPublishedError,
    InsufficientTicketsError,
    InvalidBookingStateError,
    InvalidQuantityError,
    TicketingError,
)
from tickets.models import (
    Booking, 
    BookingItem, 
    Event, 
    Ticket, 
    TicketType
)


def generate_booking_reference():
    return uuid.uuid4().hex[:12].upper()


def booking_closes_at(event):
    return event.doors_open_at or event.starts_at


def ensure_booking_open(event):
    if timezone.now() >= booking_closes_at(event):
        raise BookingClosedError("Booking has closed for this event.")


def build_ticket_reference(booking: Booking, number: int) -> str:
    return f"{booking.reference}-{number:02d}"


@transaction.atomic
def create_booking(*, user, ticket_type_id: int, quantity: int) -> Booking:
    if quantity <= 0:
        raise InvalidQuantityError("Booking quantity must be greater than zero.")

    try:
        ticket_type = (
            TicketType.objects
            .select_for_update()
            .select_related("event")
            .get(pk=ticket_type_id)
        )
    except ObjectDoesNotExist as exc:
        raise TicketingError("Ticket type not found.") from exc

    event = ticket_type.event

    if event.status != Event.Status.PUBLISHED:
        raise EventNotPublishedError("This event is not available for booking.")

    ensure_booking_open(event)

    if quantity > ticket_type.max_per_booking:
        raise InvalidQuantityError(
            f"You can book a maximum of {ticket_type.max_per_booking} "
            f"{ticket_type.name} tickets."
        )

    if ticket_type.quantity_available < quantity:
        raise InsufficientTicketsError(
            "Not enough tickets are available for this booking."
        )

    ticket_type.quantity_available -= quantity
    ticket_type.save(update_fields=["quantity_available"])

    booking = Booking.objects.create(
        user=user,
        reference=generate_booking_reference(),
        status=Booking.Status.PENDING,
    )

    BookingItem.objects.create(
        booking=booking,
        ticket_type=ticket_type,
        quantity=quantity,
        unit_price=ticket_type.price,
    )

    return booking


def get_user_booking(*, user, reference: str) -> Booking:
    try:
        return (
            Booking.objects
            .prefetch_related("items__ticket_type__event", "items__tickets")
            .get(
                reference=reference,
                user=user,
            )
        )
    except Booking.DoesNotExist as exc:
        raise Booking.DoesNotExist("Booking not found.") from exc


@transaction.atomic
def cancel_booking(*, user, reference: str) -> Booking:
    try:
        booking = (
            Booking.objects
            .select_for_update()
            .prefetch_related("items__ticket_type")
            .get(
                reference=reference,
                user=user,
            )
        )
    except Booking.DoesNotExist as exc:
        raise Booking.DoesNotExist("Booking not found.") from exc

    if booking.status == Booking.Status.CANCELLED:
        raise TicketingError("This booking has already been cancelled.")

    if booking.status == Booking.Status.CONFIRMED:
        raise TicketingError("Confirmed bookings cannot be cancelled.")

    for item in booking.items.all():
        ticket_type = (
            TicketType.objects
            .select_for_update()
            .get(pk=item.ticket_type_id)
        )

        ticket_type.quantity_available += item.quantity
        ticket_type.save(update_fields=["quantity_available"])

    booking.status = Booking.Status.CANCELLED
    booking.save(update_fields=["status", "updated_at"])

    return booking

# Lock order: event first, then booking (same as cancel_event) to avoid deadlocks.

@transaction.atomic
def confirm_booking(*, user, reference: str) -> Booking:
    try:
        preview = (
            Booking.objects
            .prefetch_related("items__ticket_type")
            .get(reference=reference, user=user)
        )
    except Booking.DoesNotExist as exc:
        raise Booking.DoesNotExist("Booking not found.") from exc

    event_ids = sorted({item.ticket_type.event_id for item in preview.items.all()})
    list(
        Event.objects
        .select_for_update()
        .filter(pk__in=event_ids)
        .order_by("pk")
    )

    try:
        booking = (
            Booking.objects
            .select_for_update()
            .prefetch_related("items__ticket_type__event")
            .get(reference=reference, user=user)
        )
    except Booking.DoesNotExist as exc:
        raise Booking.DoesNotExist("Booking not found.") from exc

    if booking.status == Booking.Status.CONFIRMED:
        raise InvalidBookingStateError("This booking is already confirmed.")

    if booking.status == Booking.Status.CANCELLED:
        raise InvalidBookingStateError("A cancelled booking cannot be confirmed.")

    for item in booking.items.all():
        event = item.ticket_type.event

        if event.status != Event.Status.PUBLISHED:
            raise EventNotPublishedError("This event is not available for booking.")

        ensure_booking_open(event)

    tickets = []
    n = 1

    for item in booking.items.all():
        for _ in range(item.quantity):
            tickets.append(
                Ticket(
                    booking_item=item,
                    reference=build_ticket_reference(booking, n),
                )
            )
            n += 1

    Ticket.objects.bulk_create(tickets)

    booking.status = Booking.Status.CONFIRMED
    booking.save(update_fields=["status", "updated_at"])

    return booking