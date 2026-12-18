from django.urls import reverse
from django.db import connection
from django.test.utils import CaptureQueriesContext

from rest_framework import status
from rest_framework.test import APITestCase

from tickets.models import Event, Venue, VenueMembership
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