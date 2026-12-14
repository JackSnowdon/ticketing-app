from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from tickets.models import Ticket
from tickets.services.bookings import confirm_booking, create_booking
from tickets.tests.factories import create_event_with_tickets, create_user


class TicketQRAPITests(APITestCase):
    def setUp(self):
        self.user = create_user()
        self.other_user = create_user(username="otheruser")
        self.client.force_authenticate(user=self.user)

        self.event, self.standard, self.vip = create_event_with_tickets()
        self.booking = self.make_confirmed_booking(quantity=2)
        self.ticket = Ticket.objects.filter(
            booking_item__booking=self.booking
        ).order_by("reference").first()

    def make_confirmed_booking(self, quantity):
        booking = create_booking(
            user=self.user,
            ticket_type_id=self.standard.id,
            quantity=quantity,
        )
        confirm_booking(user=self.user, reference=booking.reference)
        return booking

    def url_for(self, booking_reference, ticket_reference):
        return reverse(
            "ticket-qr",
            kwargs={
                "reference": booking_reference,
                "ticket_reference": ticket_reference,
            },
        )

    def test_returns_svg_for_valid_ticket(self):
        response = self.client.get(
            self.url_for(self.booking.reference, self.ticket.reference)
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response["Content-Type"].startswith("image/svg+xml"))
        self.assertIn(b"<svg", response.content)
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_client_asking_for_svg_is_not_rejected(self):
        response = self.client.get(
            self.url_for(self.booking.reference, self.ticket.reference),
            HTTP_ACCEPT="image/svg+xml",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_unauthenticated_user_gets_401(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            self.url_for(self.booking.reference, self.ticket.reference)
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_another_user_gets_404(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.get(
            self.url_for(self.booking.reference, self.ticket.reference)
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unknown_ticket_reference_gets_404(self):
        response = self.client.get(
            self.url_for(self.booking.reference, "DOESNOTEXIST-99")
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_ticket_from_a_different_booking_gets_404(self):
        second = self.make_confirmed_booking(quantity=1)

        response = self.client.get(
            self.url_for(self.booking.reference, f"{second.reference}-01")
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_used_ticket_gets_404(self):
        Ticket.objects.filter(pk=self.ticket.pk).update(
            status=Ticket.Status.USED,
            scanned_at=timezone.now(),
        )

        response = self.client.get(
            self.url_for(self.booking.reference, self.ticket.reference)
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cancelled_ticket_gets_404(self):
        Ticket.objects.filter(pk=self.ticket.pk).update(
            status=Ticket.Status.CANCELLED,
        )

        response = self.client.get(
            self.url_for(self.booking.reference, self.ticket.reference)
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)