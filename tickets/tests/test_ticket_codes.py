from django.test import TestCase, override_settings

from tickets.exceptions import InvalidTicketCodeError
from tickets.models import Booking, BookingItem, Ticket
from tickets.services.ticket_codes import make_ticket_code, read_ticket_code
from tickets.tests.factories import create_event_with_tickets, create_user


class TicketCodeTests(TestCase):
    def setUp(self):
        user = create_user()
        _, standard, _ = create_event_with_tickets()
        booking = Booking.objects.create(user=user, reference="TESTREF00001")
        item = BookingItem.objects.create(
            booking=booking,
            ticket_type=standard,
            quantity=1,
            unit_price=standard.price,
        )
        self.ticket = Ticket.objects.create(booking_item=item)

    def test_round_trip_returns_ticket_id(self):
        code = make_ticket_code(self.ticket)

        self.assertEqual(read_ticket_code(code), self.ticket.id)

    def test_code_does_not_contain_plain_ticket_id(self):
        code = make_ticket_code(self.ticket)

        self.assertNotIn(str(self.ticket.id), code)

    def test_tampered_code_is_rejected(self):
        code = make_ticket_code(self.ticket)
        tampered = code[:-1] + ("A" if code[-1] != "A" else "B")

        with self.assertRaises(InvalidTicketCodeError):
            read_ticket_code(tampered)

    def test_garbage_is_rejected(self):
        for bad in ["", "not-a-code", "a:b:c"]:
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidTicketCodeError):
                    read_ticket_code(bad)

    def test_plain_uuid_is_rejected(self):
        with self.assertRaises(InvalidTicketCodeError):
            read_ticket_code(str(self.ticket.id))

    def test_code_signed_with_another_secret_is_rejected(self):
        with override_settings(SECRET_KEY="a-different-secret-key"):
            foreign_code = make_ticket_code(self.ticket)

        with self.assertRaises(InvalidTicketCodeError):
            read_ticket_code(foreign_code)