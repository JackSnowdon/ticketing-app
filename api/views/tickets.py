from django.http import HttpResponse
from rest_framework import permissions
from rest_framework.exceptions import NotFound
from rest_framework.views import APIView

from tickets.models import Ticket
from tickets.services.ticket_qr import get_user_valid_ticket, render_ticket_qr_svg


class TicketQRCodeAPIView(APIView):
    """Handles GET /api/bookings/<reference>/tickets/<ticket_reference>/qr/."""

    permission_classes = [permissions.IsAuthenticated]

    def perform_content_negotiation(self, request, force=False):
        # The response is raw SVG, so don't 406 clients that ask for image/svg+xml.
        return super().perform_content_negotiation(request, force=True)

    def get(self, request, *args, **kwargs):
        try:
            ticket = get_user_valid_ticket(
                user=request.user,
                booking_reference=self.kwargs["reference"],
                ticket_reference=self.kwargs["ticket_reference"],
            )
        except Ticket.DoesNotExist as exc:
            raise NotFound("Ticket not found.") from exc

        response = HttpResponse(
            render_ticket_qr_svg(ticket),
            content_type="image/svg+xml",
        )
        response["Cache-Control"] = "no-store"
        return response