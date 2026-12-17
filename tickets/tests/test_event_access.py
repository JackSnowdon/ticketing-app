from django.contrib.auth.models import AnonymousUser

from tickets.models import Event, Venue, VenueMembership
from tickets.services.events import available_actions, events_managed_by
from tickets.tests.factories import create_user
from tickets.tests.test_event_transitions import EventTransitionTestCase

Role = VenueMembership.Role
Status = Event.Status


class AvailableActionsTests(EventTransitionTestCase):
    def test_promoter_can_edit_and_submit_their_own_draft(self):
        event = self.make_event()

        self.assertEqual(
            available_actions(self.promoter, event), ["edit", "submit"]
        )

    def test_owner_can_edit_submit_or_publish_a_draft(self):
        event = self.make_event()

        self.assertEqual(
            available_actions(self.owner, event), ["edit", "submit", "publish"]
        )

    def test_owner_can_publish_or_reject_a_pending_event(self):
        event = self.make_event(status=Status.PENDING_APPROVAL)

        self.assertEqual(
            available_actions(self.owner, event), ["publish", "reject"]
        )

    def test_owner_can_cancel_a_published_event(self):
        event = self.make_event(status=Status.PUBLISHED)

        self.assertEqual(available_actions(self.owner, event), ["cancel"])

    def test_cancelled_events_have_no_actions(self):
        event = self.make_event(status=Status.CANCELLED)

        self.assertEqual(available_actions(self.owner, event), [])

    def test_promoter_has_no_actions_once_submitted_or_published(self):
        for status in (Status.PENDING_APPROVAL, Status.PUBLISHED):
            with self.subTest(status=status):
                event = self.make_event(status=status)

                self.assertEqual(available_actions(self.promoter, event), [])

    def test_promoter_has_no_actions_on_someone_elses_event(self):
        event = self.make_event()

        self.assertEqual(available_actions(self.other_promoter, event), [])

    def test_outsider_has_no_actions(self):
        event = self.make_event()

        self.assertEqual(available_actions(self.outsider, event), [])


class EventsManagedByTests(EventTransitionTestCase):
    def test_owner_sees_every_status_at_their_venue(self):
        events = [self.make_event(status=status) for status in Status.values]

        self.assertCountEqual(events_managed_by(self.owner), events)

    def test_owner_does_not_see_other_venues(self):
        other_venue = Venue.objects.create(name="Other", city="Birmingham")
        self.make_event(venue=other_venue)

        self.assertEqual(list(events_managed_by(self.owner)), [])

    def test_promoter_sees_only_their_own_events(self):
        mine = self.make_event(created_by=self.promoter)
        self.make_event(created_by=self.other_promoter)
        self.make_event(created_by=None)

        self.assertEqual(list(events_managed_by(self.promoter)), [mine])

    def test_door_staff_see_nothing(self):
        door_staff = create_user(username="door")
        VenueMembership.objects.create(
            user=door_staff, venue=self.venue, role=Role.DOOR_STAFF
        )
        self.make_event()

        self.assertEqual(list(events_managed_by(door_staff)), [])

    def test_outsiders_and_anonymous_users_see_nothing(self):
        self.make_event()

        self.assertEqual(list(events_managed_by(self.outsider)), [])
        self.assertEqual(list(events_managed_by(AnonymousUser())), [])

    def test_superuser_sees_everything(self):
        admin = create_user(username="admin")
        admin.is_superuser = True
        admin.save(update_fields=["is_superuser"])
        event = self.make_event()

        self.assertEqual(list(events_managed_by(admin)), [event])