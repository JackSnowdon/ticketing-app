from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.db import connection
from django.test.utils import CaptureQueriesContext

from rest_framework import status
from rest_framework.test import APITestCase

from tickets.models import Event, TicketType, Venue, VenueMembership
from tickets.tests.factories import create_event_at_venue, create_user

Role = VenueMembership.Role
Status = Event.Status

ROW_KEYS = {
    "id",
    "title",
    "venue",
    "starts_at",
    "doors_open_at",
    "status",
    "created_by_name",
    "actions",
}
DETAIL_KEYS = ROW_KEYS | {"description", "ticket_types"}
TICKET_TYPE_KEYS = {
    "id",
    "name",
    "price",
    "quantity_total",
    "quantity_available",
    "max_per_booking",
}


class ManageEventTestCase(APITestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="KK's", city="Wolverhampton")
        self.owner = create_user(username="owner")
        self.promoter = create_user(username="promoter")
        self.other_promoter = create_user(username="other_promoter")
        self.door = create_user(username="door")
        self.outsider = create_user(username="outsider")

        for user, role in [
            (self.owner, Role.OWNER),
            (self.promoter, Role.PROMOTER),
            (self.other_promoter, Role.PROMOTER),
            (self.door, Role.DOOR_STAFF),
        ]:
            VenueMembership.objects.create(user=user, venue=self.venue, role=role)

    def make_event(self, **kwargs):
        kwargs.setdefault("created_by", self.promoter)
        return create_event_at_venue(venue=self.venue, **kwargs)


class ManageEventListTests(ManageEventTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("manage-event-list")

    def test_anonymous_users_are_rejected(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_sees_every_status_at_their_venue(self):
        for value in Status.values:
            self.make_event(status=value)
        self.client.force_authenticate(self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 4)

    def test_promoter_sees_only_their_own_events(self):
        mine = self.make_event(created_by=self.promoter)
        self.make_event(created_by=self.other_promoter)
        self.client.force_authenticate(self.promoter)

        response = self.client.get(self.url)

        self.assertEqual(
            [row["id"] for row in response.data["results"]], [mine.pk]
        )

    def test_door_staff_and_outsiders_get_an_empty_list(self):
        self.make_event()

        for user in (self.door, self.outsider):
            with self.subTest(user=user.username):
                self.client.force_authenticate(user)

                response = self.client.get(self.url)

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data["results"], [])

    def test_row_shape(self):
        self.make_event()
        self.client.force_authenticate(self.owner)

        row = self.client.get(self.url).data["results"][0]

        self.assertEqual(set(row), ROW_KEYS)
        self.assertEqual(row["created_by_name"], "promoter")

    def test_row_with_no_creator_has_a_null_creator_name(self):
        self.make_event(created_by=None)
        self.client.force_authenticate(self.owner)

        row = self.client.get(self.url).data["results"][0]

        self.assertIsNone(row["created_by_name"])

    def test_rows_carry_the_actions_for_the_current_user(self):
        self.make_event(status=Status.PENDING_APPROVAL)
        self.client.force_authenticate(self.owner)

        row = self.client.get(self.url).data["results"][0]

        self.assertEqual(row["actions"], ["publish", "reject"])

    def test_can_filter_by_status(self):
        draft = self.make_event(status=Status.DRAFT)
        self.make_event(status=Status.PUBLISHED)
        self.client.force_authenticate(self.owner)

        response = self.client.get(self.url, {"status": Status.DRAFT})

        self.assertEqual(
            [row["id"] for row in response.data["results"]], [draft.pk]
        )

    # count_queries is a helper method to check how many database queries are executed when fetching the event list. 
    # This is useful for ensuring that the number of queries does not grow with the number of events, 
    # which could indicate an N+1 query problem.

    # Implementing fix to look up a users role once and hand that to the policy code

    def count_queries(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return len(queries)

    def test_query_count_does_not_grow_with_the_number_of_events(self):
        self.client.force_authenticate(self.owner)
        self.make_event()
        baseline = self.count_queries()

        for value in Status.values:
            self.make_event(status=value)
            self.make_event(status=value)

        self.assertEqual(self.count_queries(), baseline)


class ManageEventDetailTests(ManageEventTestCase):
    def url_for(self, event):
        return reverse("manage-event-detail", kwargs={"pk": event.pk})

    def test_anonymous_users_are_rejected(self):
        event = self.make_event()

        response = self.client.get(self.url_for(event))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_sees_full_detail_including_stock_totals(self):
        event = self.make_event(description="Big night")
        self.client.force_authenticate(self.owner)

        response = self.client.get(self.url_for(event))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(set(response.data), DETAIL_KEYS)
        self.assertEqual(response.data["description"], "Big night")
        self.assertEqual(
            set(response.data["ticket_types"][0]), TICKET_TYPE_KEYS
        )

    def test_promoter_can_open_their_own_event(self):
        event = self.make_event()
        self.client.force_authenticate(self.promoter)

        response = self.client.get(self.url_for(event))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["actions"], ["edit", "submit"])

    def test_events_outside_your_scope_return_404(self):
        event = self.make_event(created_by=self.promoter)

        for user in (self.other_promoter, self.door, self.outsider):
            with self.subTest(user=user.username):
                self.client.force_authenticate(user)

                response = self.client.get(self.url_for(event))

                self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class ManageEventCreateTests(ManageEventTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("manage-event-list")
        self.payload = {
            "venue": self.venue.pk,
            "title": "Friday Rock Night",
            "starts_at": (timezone.now() + timedelta(days=30)).isoformat(),
            "ticket_types": [
                {
                    "name": "Standard",
                    "price": "10.00",
                    "quantity_total": 100,
                    "max_per_booking": 6,
                }
            ],
        }

    def post(self, user=None, **overrides):
        self.client.force_authenticate(user or self.owner)
        return self.client.post(self.url, {**self.payload, **overrides}, format="json")

    def test_anonymous_users_are_rejected(self):
        response = self.client.post(self.url, self.payload, format="json")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_can_create_a_draft(self):
        response = self.post(self.owner)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], Status.DRAFT)
        self.assertEqual(set(response.data), DETAIL_KEYS)
        self.assertIn("edit", response.data["actions"])
        self.assertIn("publish", response.data["actions"])
        event = Event.objects.get(pk=response.data["id"])
        self.assertEqual(event.created_by, self.owner)

    def test_promoter_can_create_a_draft_they_own(self):
        response = self.post(self.promoter)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["actions"], ["edit", "submit"])
        event = Event.objects.get(pk=response.data["id"])
        self.assertEqual(event.created_by, self.promoter)

    def test_ticket_types_are_created_with_full_availability(self):
        response = self.post()

        event = Event.objects.get(pk=response.data["id"])
        ticket_type = event.ticket_types.get()
        self.assertEqual(ticket_type.name, "Standard")
        self.assertEqual(ticket_type.quantity_total, 100)
        self.assertEqual(ticket_type.quantity_available, 100)

    def test_server_controlled_fields_are_ignored(self):
        self.payload["ticket_types"][0]["quantity_available"] = 5

        response = self.post(
            self.promoter,
            status=Status.PUBLISHED,
            created_by=self.owner.pk,
        )

        event = Event.objects.get(pk=response.data["id"])
        self.assertEqual(event.status, Status.DRAFT)
        self.assertEqual(event.created_by, self.promoter)
        self.assertEqual(event.ticket_types.get().quantity_available, 100)

    def test_users_without_manage_rights_cannot_create(self):
        for user in (self.door, self.outsider):
            with self.subTest(user=user.username):
                response = self.post(user)

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("venue", response.data)

        self.assertEqual(Event.objects.count(), 0)

    def test_cannot_create_at_a_venue_you_are_not_a_member_of(self):
        other_venue = Venue.objects.create(name="Elsewhere", city="Dudley")

        response = self.post(self.owner, venue=other_venue.pk)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("venue", response.data)
        self.assertEqual(Event.objects.count(), 0)

    def test_a_draft_needs_only_venue_title_and_start_time(self):
        for field in ("venue", "title", "starts_at"):
            with self.subTest(missing=field):
                self.client.force_authenticate(self.owner)
                payload = {k: v for k, v in self.payload.items() if k != field}

                response = self.client.post(self.url, payload, format="json")

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.data)

        self.payload.pop("ticket_types")
        response = self.post()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.data["doors_open_at"])
        self.assertEqual(response.data["ticket_types"], [])

    def test_an_empty_ticket_type_list_is_allowed(self):
        response = self.post(ticket_types=[])

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_doors_cannot_open_after_the_event_starts(self):
        starts_at = timezone.now() + timedelta(days=30)

        response = self.post(
            starts_at=starts_at.isoformat(),
            doors_open_at=(starts_at + timedelta(hours=1)).isoformat(),
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("doors_open_at", response.data)

    def test_invalid_ticket_types_are_rejected(self):
        good = self.payload["ticket_types"][0]
        cases = {
            "negative price": {**good, "price": "-1.00"},
            "zero quantity": {**good, "quantity_total": 0},
            "zero max per booking": {**good, "max_per_booking": 0},
            "max above total": {**good, "quantity_total": 5, "max_per_booking": 6},
        }

        for label, ticket_type in cases.items():
            with self.subTest(case=label):
                response = self.post(ticket_types=[ticket_type])

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("ticket_types", response.data)

        self.assertEqual(Event.objects.count(), 0)

    def test_duplicate_ticket_type_names_are_rejected(self):
        good = self.payload["ticket_types"][0]

        response = self.post(ticket_types=[good, dict(good)])

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ticket_types", response.data)
        self.assertEqual(TicketType.objects.count(), 0)