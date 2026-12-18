from datetime import timedelta

from django.urls import reverse
from rest_framework import status

from api.tests.manage_base import DETAIL_KEYS, ManageEventTestCase, Status
from tickets.models import TicketType, Venue


class ManageEventUpdateTests(ManageEventTestCase):
    def setUp(self):
        super().setUp()
        self.event = self.make_event(
            created_by=self.promoter,
            title="Original",
            description="Keep me",
        )

    def url_for(self, event=None):
        event = event or self.event
        return reverse("manage-event-detail", kwargs={"pk": event.pk})

    def patch(self, data, user=None, event=None):
        self.client.force_authenticate(user or self.owner)
        return self.client.patch(self.url_for(event), data, format="json")

    def test_anonymous_users_are_rejected(self):
        response = self.client.patch(self.url_for(), {"title": "New"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_can_edit_a_draft(self):
        response = self.patch({"title": "Renamed"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(set(response.data), DETAIL_KEYS)
        self.assertEqual(response.data["title"], "Renamed")
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Renamed")

    def test_promoter_can_edit_their_own_draft(self):
        response = self.patch({"title": "Mine"}, user=self.promoter)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_events_outside_your_scope_return_404_and_stay_unchanged(self):
        for user in (self.other_promoter, self.door, self.outsider):
            with self.subTest(user=user.username):
                response = self.patch({"title": "Hacked"}, user=user)

                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Original")

    def test_fields_that_are_not_sent_are_left_alone(self):
        ticket_type = self.event.ticket_types.get()

        self.patch({"title": "Renamed"})

        self.event.refresh_from_db()
        self.assertEqual(self.event.description, "Keep me")
        self.assertEqual(self.event.ticket_types.get().pk, ticket_type.pk)

    def test_sending_ticket_types_replaces_the_whole_set(self):
        old = self.event.ticket_types.get()

        response = self.patch(
            {
                "ticket_types": [
                    {"name": "Early", "price": "8.00", "quantity_total": 20, "max_per_booking": 4},
                    {"name": "Late", "price": "12.00", "quantity_total": 30, "max_per_booking": 4},
                ]
            }
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = set(self.event.ticket_types.values_list("name", flat=True))
        self.assertEqual(names, {"Early", "Late"})
        self.assertFalse(TicketType.objects.filter(pk=old.pk).exists())
        for ticket_type in self.event.ticket_types.all():
            self.assertEqual(ticket_type.quantity_available, ticket_type.quantity_total)

    def test_an_empty_ticket_type_list_clears_them(self):
        response = self.patch({"ticket_types": []})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.event.ticket_types.count(), 0)

    def test_invalid_ticket_types_are_rejected_and_nothing_changes(self):
        response = self.patch(
            {
                "title": "Renamed",
                "ticket_types": [
                    {"name": "Bad", "price": "-1.00", "quantity_total": 10, "max_per_booking": 2}
                ],
            }
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ticket_types", response.data)
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Original")
        self.assertEqual(self.event.ticket_types.get().name, "Standard")

    def test_only_drafts_can_be_edited(self):
        for value in (Status.PENDING_APPROVAL, Status.PUBLISHED, Status.CANCELLED):
            with self.subTest(status=value):
                event = self.make_event(status=value, created_by=self.promoter)

                for user in (self.owner, self.promoter):
                    response = self.patch({"title": "Nope"}, user=user, event=event)

                    self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

                event.refresh_from_db()
                self.assertEqual(event.title, "Gig")

    def test_put_is_not_allowed(self):
        self.client.force_authenticate(self.owner)

        response = self.client.put(self.url_for(), {"title": "x"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_venue_and_server_controlled_fields_cannot_be_changed(self):
        elsewhere = Venue.objects.create(name="Elsewhere", city="Dudley")

        response = self.patch(
            {
                "venue": elsewhere.pk,
                "status": Status.PUBLISHED,
                "created_by": self.owner.pk,
            }
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.event.refresh_from_db()
        self.assertEqual(self.event.venue, self.venue)
        self.assertEqual(self.event.status, Status.DRAFT)
        self.assertEqual(self.event.created_by, self.promoter)

    def test_a_blank_title_is_rejected(self):
        response = self.patch({"title": ""})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("title", response.data)

    def test_doors_are_checked_against_the_existing_start_time(self):
        later = self.event.starts_at + timedelta(hours=1)

        response = self.patch({"doors_open_at": later.isoformat()})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("doors_open_at", response.data)

    def test_start_time_is_checked_against_the_existing_doors_time(self):
        earlier = self.event.doors_open_at - timedelta(hours=1)

        response = self.patch({"starts_at": earlier.isoformat()})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)