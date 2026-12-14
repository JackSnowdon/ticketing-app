from django.test import TestCase
from django.utils import timezone

from tickets.exceptions import BookingClosedError, EventNotPublishedError
from tickets.models import Booking, Ticket
from tickets.services.bookings import (
    booking_closes_at,
    confirm_booking,
    create_booking,
)
from tickets.tests.factories import create_event_with_tickets, create_user


class BookingWindowTests(TestCase):
    def setUp(self):
        self.user = create_user()
        self.event, self.standard, self.vip = create_event_with_tickets()

    def set_times(self, *, doors_offset_hours, start_offset_hours):
        now = timezone.now()
        self.event.doors_open_at = now + timezone.timedelta(hours=doors_offset_hours)
        self.event.starts_at = now + timezone.timedelta(hours=start_offset_hours)
        self.event.save(update_fields=["doors_open_at", "starts_at"])

    def test_closes_at_doors_when_doors_are_set(self):
        self.set_times(doors_offset_hours=1, start_offset_hours=2)

        self.assertEqual(booking_closes_at(self.event), self.event.doors_open_at)

    def test_closes_at_start_when_doors_are_missing(self):
        self.event.doors_open_at = None

        self.assertEqual(booking_closes_at(self.event), self.event.starts_at)

    def test_booking_allowed_before_doors_open(self):
        self.set_times(doors_offset_hours=1, start_offset_hours=2)

        booking = create_booking(
            user=self.user,
            ticket_type_id=self.standard.id,
            quantity=1,
        )

        self.assertEqual(booking.status, Booking.Status.PENDING)

    def test_booking_rejected_after_doors_open_even_though_show_has_not_started(self):
        self.set_times(doors_offset_hours=-1, start_offset_hours=1)

        with self.assertRaises(BookingClosedError):
            create_booking(
                user=self.user,
                ticket_type_id=self.standard.id,
                quantity=1,
            )

        self.standard.refresh_from_db()
        self.assertEqual(self.standard.quantity_available, 10)

    def test_booking_closed_error_is_an_event_not_published_error(self):
        self.assertTrue(issubclass(BookingClosedError, EventNotPublishedError))

    def test_booking_rejected_after_start_when_no_doors_time(self):
        self.event.doors_open_at = None
        self.event.starts_at = timezone.now() - timezone.timedelta(minutes=1)
        self.event.save(update_fields=["doors_open_at", "starts_at"])

        with self.assertRaises(BookingClosedError):
            create_booking(
                user=self.user,
                ticket_type_id=self.standard.id,
                quantity=1,
            )

    def test_confirm_allowed_before_doors_open(self):
        self.set_times(doors_offset_hours=1, start_offset_hours=2)
        booking = create_booking(
            user=self.user,
            ticket_type_id=self.standard.id,
            quantity=2,
        )

        confirmed = confirm_booking(user=self.user, reference=booking.reference)

        self.assertEqual(confirmed.status, Booking.Status.CONFIRMED)
        self.assertEqual(Ticket.objects.count(), 2)

    def test_confirm_rejected_after_doors_open(self):
        self.set_times(doors_offset_hours=1, start_offset_hours=2)
        booking = create_booking(
            user=self.user,
            ticket_type_id=self.standard.id,
            quantity=2,
        )
        self.set_times(doors_offset_hours=-1, start_offset_hours=1)

        with self.assertRaises(BookingClosedError):
            confirm_booking(user=self.user, reference=booking.reference)

        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.PENDING)
        self.assertEqual(Ticket.objects.count(), 0)