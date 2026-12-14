import io

import qrcode
import qrcode.image.svg

from tickets.models import Ticket
from tickets.services.ticket_codes import make_ticket_code


def get_user_valid_ticket(
    *, user, booking_reference: str, ticket_reference: str
) -> Ticket:
    try:
        return Ticket.objects.get(
            reference=ticket_reference,
            status=Ticket.Status.VALID,
            booking_item__booking__reference=booking_reference,
            booking_item__booking__user=user,
        )
    except Ticket.DoesNotExist as exc:
        raise Ticket.DoesNotExist("Ticket not found.") from exc


def render_ticket_qr_svg(ticket: Ticket) -> bytes:
    image = qrcode.make(
        make_ticket_code(ticket),
        image_factory=qrcode.image.svg.SvgPathImage,
    )
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue()