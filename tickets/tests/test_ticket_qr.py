from unittest.mock import patch

import qrcode
from django.test import TestCase

from tickets.models import Ticket
from tickets.services.bookings import confirm_booking, create_booking
from tickets.services.ticket_codes import read_ticket_code
from tickets.services.ticket_qr import render_ticket_qr_svg
from tickets.tests.factories import create_event_with_tickets, create_user


class TicketQRServiceTests(TestCase):
    def setUp(self):
        self.user = create_user()
        _, standard, _ = create_event_with_tickets()
        booking = create_booking(
            user=self.user,
            ticket_type_id=standard.id,
            quantity=1,
        )
        confirm_booking(user=self.user, reference=booking.reference)
        self.ticket = Ticket.objects.get()

    def test_renders_svg_bytes(self):
        svg = render_ticket_qr_svg(self.ticket)

        self.assertIsInstance(svg, bytes)
        self.assertIn(b"<svg", svg)

    def test_qr_encodes_the_signed_code_for_this_ticket(self):
        with patch(
            "tickets.services.ticket_qr.qrcode.make",
            wraps=qrcode.make,
        ) as mocked_make:
            render_ticket_qr_svg(self.ticket)

        encoded_code = mocked_make.call_args.args[0]
        self.assertEqual(read_ticket_code(encoded_code), self.ticket.id)