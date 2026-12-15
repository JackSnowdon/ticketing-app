from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from tickets.models import Event
from tickets.tests.factories import create_event_with_tickets

NON_PUBLISHED = (
    Event.Status.DRAFT,
    Event.Status.PENDING_APPROVAL,
    Event.Status.CANCELLED,
)


class EventStatusVisibilityTests(APITestCase):
    def setUp(self):
        self.event, self.standard, self.vip = create_event_with_tickets()

    def set_status(self, value):
        self.event.status = value
        self.event.save(update_fields=["status"])

    def test_published_event_is_listed_and_viewable(self):
        listing = self.client.get(reverse("event-list"))
        detail = self.client.get(
            reverse("event-detail", kwargs={"pk": self.event.pk})
        )

        self.assertEqual(len(listing.data["results"]), 1)
        self.assertEqual(detail.status_code, status.HTTP_200_OK)

    def test_non_published_events_are_hidden_from_list(self):
        for value in NON_PUBLISHED:
            with self.subTest(status=value):
                self.set_status(value)

                response = self.client.get(reverse("event-list"))

                self.assertEqual(response.data["results"], [])

    def test_non_published_events_return_404_on_detail(self):
        for value in NON_PUBLISHED:
            with self.subTest(status=value):
                self.set_status(value)

                response = self.client.get(
                    reverse("event-detail", kwargs={"pk": self.event.pk})
                )

                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_public_event_output_does_not_expose_publish_flags(self):
        listing = self.client.get(reverse("event-list"))

        event_data = listing.data["results"][0]
        self.assertNotIn("is_published", event_data)
        self.assertNotIn("status", event_data)