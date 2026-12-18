from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from tickets.models import Venue, VenueMembership
from tickets.tests.factories import create_user

Role = VenueMembership.Role


class ManageVenueListTests(APITestCase):
    def setUp(self):
        self.url = reverse("manage-venue-list")
        self.venue = Venue.objects.create(name="KK's", city="Wolverhampton")
        self.other_venue = Venue.objects.create(name="Other", city="Birmingham")

        self.owner = create_user(username="owner")
        self.promoter = create_user(username="promoter")
        self.door = create_user(username="door")
        self.outsider = create_user(username="outsider")

        VenueMembership.objects.create(
            user=self.owner, venue=self.venue, role=Role.OWNER
        )
        VenueMembership.objects.create(
            user=self.promoter, venue=self.venue, role=Role.PROMOTER
        )
        VenueMembership.objects.create(
            user=self.door, venue=self.venue, role=Role.DOOR_STAFF
        )

    def test_anonymous_users_are_rejected(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_sees_their_venue_with_their_role(self):
        self.client.force_authenticate(self.owner)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data,
            [
                {
                    "id": self.venue.pk,
                    "name": "KK's",
                    "city": "Wolverhampton",
                    "role": "owner",
                }
            ],
        )

    def test_promoter_sees_their_venue_with_their_role(self):
        self.client.force_authenticate(self.promoter)

        response = self.client.get(self.url)

        self.assertEqual([row["role"] for row in response.data], ["promoter"])

    def test_door_staff_and_outsiders_get_an_empty_list(self):
        for user in (self.door, self.outsider):
            with self.subTest(user=user.username):
                self.client.force_authenticate(user)

                response = self.client.get(self.url)

                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(response.data, [])

    def test_user_with_several_memberships_sees_them_all(self):
        VenueMembership.objects.create(
            user=self.promoter, venue=self.other_venue, role=Role.OWNER
        )
        self.client.force_authenticate(self.promoter)

        response = self.client.get(self.url)

        self.assertEqual(
            {(row["name"], row["role"]) for row in response.data},
            {("KK's", "promoter"), ("Other", "owner")},
        )