from django.db import transaction
from django.utils import timezone

from tickets.exceptions import (
    EventPermissionError,
    EventValidationError,
    InvalidEventTransitionError,
)
from tickets.models import Booking, BookingItem, Event, Ticket
from tickets.services.policy import Action, can_on_event

Status = Event.Status


def validate_event_ready(event):
    problems = []

    if not event.ticket_types.exists():
        problems.append("Add at least one ticket type.")

    if event.starts_at <= timezone.now():
        problems.append("The event must start in the future.")

    if event.doors_open_at and event.doors_open_at >= event.starts_at:
        problems.append("Doors must open before the event starts.")

    if problems:
        raise EventValidationError(" ".join(problems))


@transaction.atomic
def _transition(
    *,
    user,
    event,
    action,
    verb,
    allowed_from,
    to_status,
    validate=False,
    after=None,
):
    locked = (
        Event.objects
        .select_for_update(of=("self",))
        .select_related("venue")
        .get(pk=event.pk)
    )

    if not can_on_event(user, action, locked):
        raise EventPermissionError("You do not have permission to do this.")

    if locked.status not in allowed_from:
        raise InvalidEventTransitionError(
            f"You cannot {verb} an event that is "
            f"{locked.get_status_display().lower()}."
        )

    if validate:
        validate_event_ready(locked)

    locked.status = to_status
    locked.save(update_fields=["status", "updated_at"])

    if after is not None:
        after(locked)

    return locked


def submit_event(*, user, event):
    return _transition(
        user=user,
        event=event,
        action=Action.SUBMIT_EVENTS,
        verb="submit",
        allowed_from={Status.DRAFT},
        to_status=Status.PENDING_APPROVAL,
        validate=True,
    )


def publish_event(*, user, event):
    return _transition(
        user=user,
        event=event,
        action=Action.APPROVE_EVENTS,
        verb="publish",
        allowed_from={Status.DRAFT, Status.PENDING_APPROVAL},
        to_status=Status.PUBLISHED,
        validate=True,
    )


def reject_event(*, user, event):
    return _transition(
        user=user,
        event=event,
        action=Action.APPROVE_EVENTS,
        verb="reject",
        allowed_from={Status.PENDING_APPROVAL},
        to_status=Status.DRAFT,
    )

# Lock order: event first, then bookings (same as confirm_booking).
def _cancel_bookings_for(event):
    booking_ids = list(
        Booking.objects
        .select_for_update()
        .filter(
            pk__in=BookingItem.objects
            .filter(ticket_type__event=event)
            .values("booking_id"),
            status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED],
        )
        .order_by("pk")
        .values_list("pk", flat=True)
    )

    Ticket.objects.filter(
        booking_item__booking_id__in=booking_ids,
        status=Ticket.Status.VALID,
    ).update(status=Ticket.Status.CANCELLED)

    Booking.objects.filter(pk__in=booking_ids).update(
        status=Booking.Status.CANCELLED,
        updated_at=timezone.now(),
    )


def cancel_event(*, user, event):
    return _transition(
        user=user,
        event=event,
        action=Action.CANCEL_EVENTS,
        verb="cancel",
        allowed_from={Status.PUBLISHED},
        to_status=Status.CANCELLED,
        after=_cancel_bookings_for,
    )