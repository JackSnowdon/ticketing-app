from enum import StrEnum

from tickets.models import VenueMembership

Role = VenueMembership.Role


class Action(StrEnum):
    MANAGE_EVENTS = "manage_events"
    SUBMIT_EVENTS = "submit_events"
    APPROVE_EVENTS = "approve_events"
    CANCEL_EVENTS = "cancel_events"
    REQUEST_CANCELLATION = "request_cancellation"
    SCAN_TICKETS = "scan_tickets"
    MANAGE_MEMBERS = "manage_members"


ROLE_PERMISSIONS = {
    Role.OWNER: {
        Action.MANAGE_EVENTS,
        Action.SUBMIT_EVENTS,
        Action.APPROVE_EVENTS,
        Action.CANCEL_EVENTS,
        Action.SCAN_TICKETS,
        Action.MANAGE_MEMBERS,
    },
    Role.PROMOTER: {
        Action.MANAGE_EVENTS,
        Action.SUBMIT_EVENTS,
        Action.REQUEST_CANCELLATION,
    },
    Role.DOOR_STAFF: {
        Action.SCAN_TICKETS,
    },
}

PROMOTER_OWN_EVENTS_ONLY = {
    Action.MANAGE_EVENTS,
    Action.SUBMIT_EVENTS,
    Action.REQUEST_CANCELLATION,
}


def load_roles(user):
    return dict(
        VenueMembership.objects
        .filter(user=user)
        .values_list("venue_id", "role")
    )


def get_role(user, venue, roles=None):
    if roles is not None:
        return roles.get(venue.pk)

    return (
        VenueMembership.objects.filter(user=user, venue=venue)
        .values_list("role", flat=True)
        .first()
    )


def can(user, action, venue, *, roles=None):
    if user is None or not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    role = get_role(user, venue, roles)

    if role is None:
        return False

    return action in ROLE_PERMISSIONS[role]


def can_on_event(user, action, event, *, roles=None):
    if not can(user, action, event.venue, roles=roles):
        return False

    if user.is_superuser:
        return True

    if (
        action in PROMOTER_OWN_EVENTS_ONLY
        and get_role(user, event.venue, roles) == Role.PROMOTER
    ):
        return event.created_by_id == user.id

    return True