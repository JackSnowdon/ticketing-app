from collections.abc import Callable
from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from tickets.exceptions import (
    EventPermissionError,
    EventValidationError,
    InvalidEventTransitionError,
)
from tickets.models import (
    Booking, 
    BookingItem, 
    Event, 
    Ticket, 
    TicketType,
    Venue,
    VenueMembership
)
from tickets.services.policy import ROLE_PERMISSIONS, Action, can, can_on_event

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


@dataclass(frozen=True)
class Transition:
    verb: str
    action: Action
    allowed_from: frozenset
    to_status: str
    validate: bool = False
    after: Callable | None = None


# Order matters: it is the order actions will be shown to the frontend.
TRANSITIONS = {
    "submit": Transition(
        verb="submit",
        action=Action.SUBMIT_EVENTS,
        allowed_from=frozenset({Status.DRAFT}),
        to_status=Status.PENDING_APPROVAL,
        validate=True,
    ),
    "publish": Transition(
        verb="publish",
        action=Action.APPROVE_EVENTS,
        allowed_from=frozenset({Status.DRAFT, Status.PENDING_APPROVAL}),
        to_status=Status.PUBLISHED,
        validate=True,
    ),
    "reject": Transition(
        verb="reject",
        action=Action.APPROVE_EVENTS,
        allowed_from=frozenset({Status.PENDING_APPROVAL}),
        to_status=Status.DRAFT,
    ),
    "cancel": Transition(
        verb="cancel",
        action=Action.CANCEL_EVENTS,
        allowed_from=frozenset({Status.PUBLISHED}),
        to_status=Status.CANCELLED,
        after=_cancel_bookings_for,
    ),
}


@transaction.atomic
def _transition(*, user, event, transition):
    locked = (
        Event.objects
        .select_for_update(of=("self",))
        .select_related("venue")
        .get(pk=event.pk)
    )

    if not can_on_event(user, transition.action, locked):
        raise EventPermissionError("You do not have permission to do this.")

    if locked.status not in transition.allowed_from:
        raise InvalidEventTransitionError(
            f"You cannot {transition.verb} an event that is "
            f"{locked.get_status_display().lower()}."
        )

    if transition.validate:
        validate_event_ready(locked)

    locked.status = transition.to_status
    locked.save(update_fields=["status", "updated_at"])

    if transition.after is not None:
        transition.after(locked)

    return locked


def submit_event(*, user, event):
    return _transition(user=user, event=event, transition=TRANSITIONS["submit"])


def publish_event(*, user, event):
    return _transition(user=user, event=event, transition=TRANSITIONS["publish"])


def reject_event(*, user, event):
    return _transition(user=user, event=event, transition=TRANSITIONS["reject"])


def cancel_event(*, user, event):
    return _transition(user=user, event=event, transition=TRANSITIONS["cancel"])


def available_actions(user, event, *, roles=None):
    actions = []

    if event.status == Status.DRAFT and can_on_event(
        user, Action.MANAGE_EVENTS, event, roles=roles
    ):
        actions.append("edit")

    for name, transition in TRANSITIONS.items():
        if event.status in transition.allowed_from and can_on_event(
            user, transition.action, event, roles=roles
        ):
            actions.append(name)

    return actions


def events_managed_by(user):
    if user is None or not user.is_authenticated:
        return Event.objects.none()

    if user.is_superuser:
        return Event.objects.all()

    memberships = VenueMembership.objects.filter(user=user)
    owned_venues = memberships.filter(
        role=VenueMembership.Role.OWNER
    ).values("venue_id")
    promoter_venues = memberships.filter(
        role=VenueMembership.Role.PROMOTER
    ).values("venue_id")

    return Event.objects.filter(
        Q(venue_id__in=owned_venues)
        | Q(venue_id__in=promoter_venues, created_by=user)
    )


def venues_managed_by(user):
    roles = [
        role
        for role, permissions in ROLE_PERMISSIONS.items()
        if Action.MANAGE_EVENTS in permissions
    ]
    return Venue.objects.filter(
        pk__in=VenueMembership.objects.filter(
            user=user, role__in=roles
        ).values("venue_id")
    )


@transaction.atomic
def create_draft_event(user, data):
    data = dict(data)
    ticket_types = data.pop("ticket_types", [])

    if not can(user, Action.MANAGE_EVENTS, data["venue"]):
        raise EventPermissionError("You cannot create events at this venue.")

    event = Event.objects.create(
        status=Event.Status.DRAFT,
        created_by=user,
        **data,
    )
    TicketType.objects.bulk_create(
        [
            TicketType(
                event=event,
                quantity_available=ticket_type["quantity_total"],
                **ticket_type,
            )
            for ticket_type in ticket_types
        ]
    )
    return event


@transaction.atomic
def update_draft_event(user, event, data):
    event = Event.objects.select_for_update().select_related("venue").get(pk=event.pk)

    if not can_on_event(user, Action.MANAGE_EVENTS, event):
        raise EventPermissionError("You cannot edit this event.")

    if event.status != Event.Status.DRAFT:
        raise InvalidEventTransitionError("Only draft events can be edited.")

    data = dict(data)
    ticket_types = data.pop("ticket_types", None)

    for field, value in data.items():
        setattr(event, field, value)
    event.save()

    if ticket_types is not None:
        event.ticket_types.all().delete()
        TicketType.objects.bulk_create(
            [
                TicketType(
                    event=event,
                    quantity_available=item["quantity_total"],
                    **item,
                )
                for item in ticket_types
            ]
        )

    return event