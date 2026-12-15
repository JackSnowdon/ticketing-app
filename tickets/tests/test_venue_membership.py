from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from tickets.models import Venue, VenueMembership
from tickets.tests.factories import create_user


class VenueMembershipModelTests(TestCase):
    def setUp(self):
        self.user = create_user()
        self.other_user = create_user(username="otheruser")
        self.venue = Venue.objects.create(name="The Venue", city="Wolverhampton")
        self.other_venue = Venue.objects.create(name="Other Venue", city="Birmingham")

    def test_membership_can_be_created_with_role(self):
        membership = VenueMembership.objects.create(
            user=self.user,
            venue=self.venue,
            role=VenueMembership.Role.OWNER,
        )

        self.assertEqual(membership.role, "owner")
        self.assertIn("Owner", str(membership))
        self.assertIn(self.venue.name, str(membership))

    def test_user_cannot_have_two_memberships_at_same_venue(self):
        VenueMembership.objects.create(
            user=self.user, venue=self.venue, role=VenueMembership.Role.OWNER
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                VenueMembership.objects.create(
                    user=self.user,
                    venue=self.venue,
                    role=VenueMembership.Role.DOOR_STAFF,
                )

    def test_user_can_have_different_roles_at_different_venues(self):
        VenueMembership.objects.create(
            user=self.user, venue=self.venue, role=VenueMembership.Role.OWNER
        )
        VenueMembership.objects.create(
            user=self.user, venue=self.other_venue, role=VenueMembership.Role.DOOR_STAFF
        )

        self.assertEqual(self.user.venue_memberships.count(), 2)

    def test_venue_can_have_several_members(self):
        VenueMembership.objects.create(
            user=self.user, venue=self.venue, role=VenueMembership.Role.OWNER
        )
        VenueMembership.objects.create(
            user=self.other_user, venue=self.venue, role=VenueMembership.Role.DOOR_STAFF
        )

        self.assertEqual(self.venue.memberships.count(), 2)

    def test_invalid_role_is_rejected_by_validation(self):
        membership = VenueMembership(user=self.user, venue=self.venue, role="manager")

        with self.assertRaises(ValidationError):
            membership.full_clean()

    def test_deleting_user_removes_their_memberships(self):
        VenueMembership.objects.create(
            user=self.user, venue=self.venue, role=VenueMembership.Role.OWNER
        )

        self.user.delete()

        self.assertEqual(VenueMembership.objects.count(), 0)