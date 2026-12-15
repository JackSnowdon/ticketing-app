from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from tickets.models import Booking, Event, Ticket
from tickets.services.bookings import create_booking
from tickets.tests.factories import create_event_with_tickets, create_user


class BookingConfirmAPITests(APITestCase):
    def setUp(self):
        self.user = create_user()
        self.other_user = create_user(username="otheruser")
        self.client.force_authenticate(user=self.user)

        self.event, self.standard, self.vip = create_event_with_tickets()
        self.booking = create_booking(
            user=self.user,
            ticket_type_id=self.standard.id,
            quantity=2,
        )
        self.url = reverse(
            "booking-confirm",
            kwargs={"reference": self.booking.reference},
        )

    def test_confirm_returns_confirmed_booking_with_tickets(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "confirmed")

        tickets = response.data["items"][0]["tickets"]
        self.assertEqual(
            [ticket["reference"] for ticket in tickets],
            [
                f"{self.booking.reference}-01",
                f"{self.booking.reference}-02",
            ],
        )
        self.assertTrue(all(ticket["status"] == "valid" for ticket in tickets))

    def test_ticket_output_does_not_expose_code_or_internal_id(self):
        response = self.client.post(self.url)

        for ticket in response.data["items"][0]["tickets"]:
            self.assertEqual(set(ticket.keys()), {"reference", "status"})

    def test_booking_detail_shows_tickets_after_confirm(self):
        self.client.post(self.url)

        detail = self.client.get(
            reverse("booking-detail", kwargs={"reference": self.booking.reference})
        )

        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(len(detail.data["items"][0]["tickets"]), 2)

    def test_pending_booking_has_no_tickets(self):
        detail = self.client.get(
            reverse("booking-detail", kwargs={"reference": self.booking.reference})
        )

        self.assertEqual(detail.data["items"][0]["tickets"], [])

    def test_unauthenticated_user_cannot_confirm(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_cannot_confirm_another_users_booking(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.PENDING)
        self.assertEqual(Ticket.objects.count(), 0)

    def test_confirming_twice_returns_400(self):
        self.client.post(self.url)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["detail"],
            "This booking is already confirmed.",
        )
        self.assertEqual(Ticket.objects.count(), 2)

    def test_confirm_after_doors_open_returns_400(self):
        self.event.doors_open_at = timezone.now() - timezone.timedelta(hours=1)
        self.event.save(update_fields=["doors_open_at"])

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["detail"],
            "Booking has closed for this event.",
        )
        self.assertEqual(Ticket.objects.count(), 0)

    def test_customer_cannot_cancel_a_confirmed_booking(self):
        self.client.post(self.url)

        response = self.client.post(
            reverse("booking-cancel", kwargs={"reference": self.booking.reference})
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["detail"],
            "Confirmed bookings cannot be cancelled.",
        )

    def test_confirm_after_event_cancelled_returns_400(self):
        self.event.status = Event.Status.CANCELLED
        self.event.save(update_fields=["status"])

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["detail"],
            "This event is not available for booking.",
        )
        self.assertEqual(Ticket.objects.count(), 0)