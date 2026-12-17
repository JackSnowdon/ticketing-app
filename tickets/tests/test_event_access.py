from tickets.models import Event
from tickets.services.events import available_actions
from tickets.tests.test_event_transitions import EventTransitionTestCase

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