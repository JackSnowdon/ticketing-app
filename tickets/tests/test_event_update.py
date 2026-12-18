from unittest import mock

from tickets.exceptions import EventPermissionError, InvalidEventTransitionError
from tickets.models import Event, TicketType
from tickets.services.events import update_draft_event
from tickets.tests.factories import create_event_at_venue

from tickets.tests.test_event_transitions import EventTransitionTestCase

Status = Event.Status

NEW_TICKET_TYPE = {
    "name": "New",
    "price": 5,
    "quantity_total": 10,
    "max_per_booking": 2,
}


class UpdateDraftEventTests(EventTransitionTestCase):
    def draft(self, **kwargs):
        kwargs.setdefault("created_by", self.promoter)
        kwargs.setdefault("title", "Original")
        return create_event_at_venue(venue=self.venue, **kwargs)

    def test_owner_can_edit_a_draft_created_by_a_promoter(self):
        event = self.draft()

        update_draft_event(self.owner, event, {"title": "Renamed"})

        event.refresh_from_db()
        self.assertEqual(event.title, "Renamed")

    def test_promoter_can_edit_their_own_draft(self):
        event = self.draft()

        update_draft_event(self.promoter, event, {"title": "Renamed"})

        event.refresh_from_db()
        self.assertEqual(event.title, "Renamed")

    def test_promoter_cannot_edit_someone_elses_draft(self):
        event = self.draft(created_by=self.other_promoter)

        with self.assertRaises(EventPermissionError):
            update_draft_event(self.promoter, event, {"title": "Mine now"})

        event.refresh_from_db()
        self.assertEqual(event.title, "Original")

    def test_non_drafts_cannot_be_edited(self):
        for value in (Status.PENDING_APPROVAL, Status.PUBLISHED, Status.CANCELLED):
            with self.subTest(status=value):
                event = self.draft(status=value)

                with self.assertRaises(InvalidEventTransitionError):
                    update_draft_event(self.owner, event, {"title": "Nope"})

                event.refresh_from_db()
                self.assertEqual(event.title, "Original")

    def test_permission_is_checked_before_state(self):
        event = self.draft(status=Status.PUBLISHED, created_by=self.other_promoter)

        with self.assertRaises(EventPermissionError):
            update_draft_event(self.promoter, event, {"title": "Nope"})

    def test_fields_not_in_the_data_are_left_alone(self):
        event = self.draft(description="Keep me")

        update_draft_event(self.owner, event, {"title": "Renamed"})

        event.refresh_from_db()
        self.assertEqual(event.description, "Keep me")

    def test_ticket_types_are_untouched_when_not_in_the_data(self):
        event = self.draft()
        original = event.ticket_types.get()

        update_draft_event(self.owner, event, {"title": "Renamed"})

        self.assertEqual(event.ticket_types.get().pk, original.pk)

    def test_ticket_types_are_replaced_with_full_availability(self):
        event = self.draft()
        original = event.ticket_types.get()

        update_draft_event(self.owner, event, {"ticket_types": [NEW_TICKET_TYPE]})

        new = event.ticket_types.get()
        self.assertNotEqual(new.pk, original.pk)
        self.assertEqual(new.name, "New")
        self.assertEqual(new.quantity_available, 10)

    def test_an_empty_list_clears_ticket_types(self):
        event = self.draft()

        update_draft_event(self.owner, event, {"ticket_types": []})

        self.assertEqual(event.ticket_types.count(), 0)

    def test_nothing_changes_if_replacing_ticket_types_fails(self):
        event = self.draft()

        with mock.patch.object(
            TicketType.objects, "bulk_create", side_effect=RuntimeError
        ):
            with self.assertRaises(RuntimeError):
                update_draft_event(
                    self.owner,
                    event,
                    {"title": "Changed", "ticket_types": [NEW_TICKET_TYPE]},
                )

        event.refresh_from_db()
        self.assertEqual(event.title, "Original")
        self.assertEqual(event.ticket_types.get().name, "Standard")