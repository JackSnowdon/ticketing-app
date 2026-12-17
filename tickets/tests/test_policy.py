from django.contrib.auth.models import AnonymousUser
from django.test import TestCase

from datetime import timedelta
from django.utils import timezone

from tickets.models import Venue, VenueMembership
from tickets.services.policy import Action, PROMOTER_OWN_EVENTS_ONLY, can, can_on_event, Role
from tickets.models import Event
from tickets.tests.factories import create_user

Role = VenueMembership.Role

EXPECTED = {
    Role.OWNER: {
        Action.MANAGE_EVENTS: True,
        Action.SUBMIT_EVENTS: True,
        Action.APPROVE_EVENTS: True,
        Action.SCAN_TICKETS: True,
        Action.MANAGE_MEMBERS: True,
    },
    Role.PROMOTER: {
        Action.MANAGE_EVENTS: True,
        Action.SUBMIT_EVENTS: True,
        Action.APPROVE_EVENTS: False,
        Action.SCAN_TICKETS: False,
        Action.MANAGE_MEMBERS: False,
    },
    Role.DOOR_STAFF: {
        Action.MANAGE_EVENTS: False,
        Action.SUBMIT_EVENTS: False,
        Action.APPROVE_EVENTS: False,
        Action.SCAN_TICKETS: True,
        Action.MANAGE_MEMBERS: False,
    },
}


class PolicyTests(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="The Venue", city="Wolverhampton")
        self.other_venue = Venue.objects.create(name="Other", city="Birmingham")
        self.user = create_user()

    def join(self, role, venue=None):
        return VenueMembership.objects.create(
            user=self.user, venue=venue or self.venue, role=role
        )

    def test_role_permission_matrix(self):
        for role, actions in EXPECTED.items():
            VenueMembership.objects.all().delete()
            self.join(role)

            for action, allowed in actions.items():
                with self.subTest(role=role, action=action):
                    self.assertEqual(can(self.user, action, self.venue), allowed)

    def test_user_without_membership_can_do_nothing(self):
        for action in Action:
            with self.subTest(action=action):
                self.assertFalse(can(self.user, action, self.venue))

    def test_membership_at_another_venue_grants_nothing(self):
        self.join(Role.OWNER, venue=self.other_venue)

        for action in Action:
            with self.subTest(action=action):
                self.assertFalse(can(self.user, action, self.venue))

    def test_superuser_can_do_everything_without_membership(self):
        self.user.is_superuser = True
        self.user.save()

        for action in Action:
            with self.subTest(action=action):
                self.assertTrue(can(self.user, action, self.venue))

    def test_is_staff_alone_grants_nothing(self):
        self.user.is_staff = True
        self.user.save()

        self.assertFalse(can(self.user, Action.SCAN_TICKETS, self.venue))

    def test_anonymous_and_none_users_are_refused(self):
        self.assertFalse(can(AnonymousUser(), Action.SCAN_TICKETS, self.venue))
        self.assertFalse(can(None, Action.SCAN_TICKETS, self.venue))

    def test_inactive_owner_is_refused(self):
        self.join(Role.OWNER)
        self.user.is_active = False
        self.user.save()

        self.assertFalse(can(self.user, Action.APPROVE_EVENTS, self.venue))

    def test_unknown_action_is_refused(self):
        self.join(Role.OWNER)

        self.assertFalse(can(self.user, "delete_the_database", self.venue))

    def test_check_uses_a_single_query(self):
        self.join(Role.DOOR_STAFF)

        with self.assertNumQueries(1):
            can(self.user, Action.SCAN_TICKETS, self.venue)


class CanOnEventTests(TestCase):
    def setUp(self):
        self.venue = Venue.objects.create(name="KK's", city="Wolverhampton")
        self.owner = create_user(username="owner")
        self.promoter = create_user(username="promoter")
        self.other_promoter = create_user(username="other_promoter")
        self.outsider = create_user(username="outsider")

        for user, role in [
            (self.owner, Role.OWNER),
            (self.promoter, Role.PROMOTER),
            (self.other_promoter, Role.PROMOTER),
        ]:
            VenueMembership.objects.create(user=user, venue=self.venue, role=role)

        self.event = Event.objects.create(
            title="Gig",
            venue=self.venue,
            starts_at=timezone.now() + timedelta(days=7),
            created_by=self.promoter,
        )

    def test_promoter_can_act_on_own_event(self):
        for action in PROMOTER_OWN_EVENTS_ONLY:
            with self.subTest(action=action):
                self.assertTrue(can_on_event(self.promoter, action, self.event))

    def test_promoter_cannot_act_on_another_promoters_event(self):
        for action in PROMOTER_OWN_EVENTS_ONLY:
            with self.subTest(action=action):
                self.assertFalse(
                    can_on_event(self.other_promoter, action, self.event)
                )

    def test_promoter_cannot_act_on_event_with_no_creator(self):
        self.event.created_by = None
        self.event.save(update_fields=["created_by"])

        self.assertFalse(
            can_on_event(self.promoter, Action.MANAGE_EVENTS, self.event)
        )

    def test_promoter_cannot_publish_or_cancel_even_their_own_event(self):
        for action in (Action.APPROVE_EVENTS, Action.CANCEL_EVENTS):
            with self.subTest(action=action):
                self.assertFalse(can_on_event(self.promoter, action, self.event))

    def test_owner_can_manage_any_event_at_their_venue(self):
        for action in (
            Action.MANAGE_EVENTS,
            Action.APPROVE_EVENTS,
            Action.CANCEL_EVENTS,
        ):
            with self.subTest(action=action):
                self.assertTrue(can_on_event(self.owner, action, self.event))

    def test_outsider_cannot_act_on_event(self):
        self.assertFalse(
            can_on_event(self.outsider, Action.MANAGE_EVENTS, self.event)
        )