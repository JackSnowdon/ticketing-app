from django.test import TestCase

from tickets.exceptions import InvalidBookingStateError
from tickets.models import Booking, Ticket
from tickets.services.bookings import (
    cancel_booking,
    confirm_booking,
    create_booking,
)
from tickets.tests.factories import create_event_with_tickets, create_user


class ConfirmBookingTests(TestCase):
    def setUp(self):
        self.user = create_user()
        self.event, self.standard, self.vip = create_event_with_tickets()
        self.booking = create_booking(
            user=self.user,
            ticket_type_id=self.standard.id,
            quantity=3,
        )

    def test_confirm_sets_status_and_creates_one_ticket_per_quantity(self):
        booking = confirm_booking(
            user=self.user,
            reference=self.booking.reference,
        )

        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(Ticket.objects.count(), 3)

    def test_created_tickets_are_valid_and_linked_to_the_booking_item(self):
        confirm_booking(user=self.user, reference=self.booking.reference)

        item = self.booking.items.first()
        tickets = Ticket.objects.filter(booking_item=item)

        self.assertEqual(tickets.count(), 3)
        self.assertTrue(all(t.status == Ticket.Status.VALID for t in tickets))

    def test_confirm_does_not_change_availability(self):
        confirm_booking(user=self.user, reference=self.booking.reference)

        self.standard.refresh_from_db()
        self.assertEqual(self.standard.quantity_available, 7)

    def test_confirming_twice_is_rejected_and_creates_no_extra_tickets(self):
        confirm_booking(user=self.user, reference=self.booking.reference)

        with self.assertRaises(InvalidBookingStateError):
            confirm_booking(user=self.user, reference=self.booking.reference)

        self.assertEqual(Ticket.objects.count(), 3)

    def test_cancelled_booking_cannot_be_confirmed(self):
        cancel_booking(user=self.user, reference=self.booking.reference)

        with self.assertRaises(InvalidBookingStateError):
            confirm_booking(user=self.user, reference=self.booking.reference)

        self.assertEqual(Ticket.objects.count(), 0)

    def test_other_users_cannot_confirm_a_booking(self):
        other = create_user(username="other")

        with self.assertRaises(Booking.DoesNotExist):
            confirm_booking(user=other, reference=self.booking.reference)

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.PENDING)
        self.assertEqual(Ticket.objects.count(), 0)

    def test_tickets_get_sequential_readable_references(self):
        confirm_booking(user=self.user, reference=self.booking.reference)

        references = list(
            Ticket.objects.order_by("reference").values_list("reference", flat=True)
        )

        self.assertEqual(
            references,
            [
                f"{self.booking.reference}-01",
                f"{self.booking.reference}-02",
                f"{self.booking.reference}-03",
            ],
        )