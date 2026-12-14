from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from tickets.models import Booking, BookingItem, Ticket
from tickets.tests.factories import create_event_with_tickets, create_ticket, create_user


class TicketModelTests(TestCase):
    def setUp(self):
        self.user = create_user()
        self.event, self.standard, self.vip = create_event_with_tickets()
        self.booking = Booking.objects.create(
            user=self.user,
            reference="TESTREF00001",
        )
        self.item = BookingItem.objects.create(
            booking=self.booking,
            ticket_type=self.standard,
            quantity=1,
            unit_price=self.standard.price,
        )

    def test_new_ticket_defaults_to_valid_with_uuid(self):
        ticket = create_ticket(self.item)

        self.assertEqual(ticket.status, Ticket.Status.VALID)
        self.assertIsNone(ticket.scanned_at)
        self.assertIsNone(ticket.scanned_by)
        self.assertEqual(len(str(ticket.id)), 36)

    def test_ticket_ids_are_unique(self):
        first = create_ticket(self.item)
        second = create_ticket(self.item)

        self.assertNotEqual(first.id, second.id)

    def test_used_ticket_with_scan_time_is_allowed(self):
        ticket = create_ticket(
            self.item,
            status=Ticket.Status.USED,
            scanned_at=timezone.now(),
            scanned_by=self.user,
        )

        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.USED)

    def test_used_ticket_without_scan_time_is_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                create_ticket(
                    self.item,
                    status=Ticket.Status.USED,
                )

    def test_deleting_scanner_keeps_ticket_and_clears_scanned_by(self):
        scanner = create_user(username="scanner")
        ticket = create_ticket(
            self.item,
            status=Ticket.Status.USED,
            scanned_at=timezone.now(),
            scanned_by=scanner,
        )

        scanner.delete()

        ticket.refresh_from_db()
        self.assertIsNone(ticket.scanned_by)
        self.assertEqual(ticket.status, Ticket.Status.USED)

    def test_reference_is_booking_reference_plus_number(self):
        ticket = create_ticket(self.item)

        self.assertEqual(ticket.reference, "TESTREF00001-01")

    def test_duplicate_reference_is_rejected(self):
        create_ticket(self.item)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Ticket.objects.create(
                    booking_item=self.item,
                    reference="TESTREF00001-01",
                )