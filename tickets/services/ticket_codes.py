import uuid

from django.core import signing

from tickets.exceptions import InvalidTicketCodeError
from tickets.models import Ticket

TICKET_CODE_SALT = "tickets.ticket-code"


def make_ticket_code(ticket: Ticket) -> str:
    return signing.dumps(str(ticket.id), salt=TICKET_CODE_SALT, compress=True)


def read_ticket_code(code: str) -> uuid.UUID:
    try:
        raw_id = signing.loads(code, salt=TICKET_CODE_SALT)
        return uuid.UUID(raw_id)
    except (signing.BadSignature, ValueError, TypeError, AttributeError) as exc:
        raise InvalidTicketCodeError("This ticket code is not valid.") from exc