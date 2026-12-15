from enum import StrEnum

from tickets.models import VenueMembership

Role = VenueMembership.Role


class Action(StrEnum):
    MANAGE_EVENTS = "manage_events"
    SUBMIT_EVENTS = "submit_events"
    APPROVE_EVENTS = "approve_events"
    SCAN_TICKETS = "scan_tickets"
    MANAGE_MEMBERS = "manage_members"


ROLE_PERMISSIONS = {
    Role.OWNER: {
        Action.MANAGE_EVENTS,
        Action.SUBMIT_EVENTS,
        Action.APPROVE_EVENTS,
        Action.SCAN_TICKETS,
        Action.MANAGE_MEMBERS,
    },
    Role.PROMOTER: {
        Action.MANAGE_EVENTS,
        Action.SUBMIT_EVENTS,
    },
    Role.DOOR_STAFF: {
        Action.SCAN_TICKETS,
    },
}


def get_role(user, venue):
    return (
        VenueMembership.objects.filter(user=user, venue=venue)
        .values_list("role", flat=True)
        .first()
    )


def can(user, action, venue):
    if user is None or not user.is_authenticated or not user.is_active:
        return False

    if user.is_superuser:
        return True

    role = get_role(user, venue)

    if role is None:
        return False

    return action in ROLE_PERMISSIONS[role]