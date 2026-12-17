from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from tickets.exceptions import (
    EventNotPublishedError,
    EventPermissionError,
    EventValidationError,
    InvalidEventTransitionError,
    TicketingError,
)
from tickets.models import Booking, Event, Ticket, TicketType, Venue, VenueMembership
from tickets.services.bookings import cancel_booking, confirm_booking ,create_booking
from tickets.services.events import cancel_event, publish_event, reject_event, submit_event
from tickets.tests.factories import create_user

Role = VenueMembership.Role
Status = Event.Status


class EventTransitionTestCase(TestCase):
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

    def make_event(self, *, status=Status.DRAFT, with_ticket_type=True, **overrides):
        now = timezone.now()
        values = {
            "title": "Gig",
            "venue": self.venue,
            "starts_at": now + timedelta(days=7),
            "doors_open_at": now + timedelta(days=7, hours=-1),
            "status": status,
            "created_by": self.promoter,
        }
        values.update(overrides)
        event = Event.objects.create(**values)

        if with_ticket_type:
            TicketType.objects.create(
                event=event,
                name="Standard",
                price=10,
                quantity_total=50,
                quantity_available=50,
            )

        return event

    def assertStatus(self, event, status):
        event.refresh_from_db()
        self.assertEqual(event.status, status)


class SubmitEventTests(EventTransitionTestCase):
    def test_promoter_can_submit_their_own_draft(self):
        event = self.make_event()

        result = submit_event(user=self.promoter, event=event)

        self.assertEqual(result.status, Status.PENDING_APPROVAL)
        self.assertStatus(event, Status.PENDING_APPROVAL)

    def test_owner_can_submit_a_draft(self):
        event = self.make_event()

        submit_event(user=self.owner, event=event)

        self.assertStatus(event, Status.PENDING_APPROVAL)

    def test_promoter_cannot_submit_another_promoters_draft(self):
        event = self.make_event()

        with self.assertRaises(EventPermissionError):
            submit_event(user=self.other_promoter, event=event)

        self.assertStatus(event, Status.DRAFT)

    def test_outsider_cannot_submit(self):
        event = self.make_event()

        with self.assertRaises(EventPermissionError):
            submit_event(user=self.outsider, event=event)

    def test_only_drafts_can_be_submitted(self):
        for status in (Status.PENDING_APPROVAL, Status.PUBLISHED, Status.CANCELLED):
            with self.subTest(status=status):
                event = self.make_event(status=status)

                with self.assertRaises(InvalidEventTransitionError):
                    submit_event(user=self.promoter, event=event)

                self.assertStatus(event, status)


class PublishEventTests(EventTransitionTestCase):
    def test_owner_can_publish_straight_from_draft(self):
        event = self.make_event()

        publish_event(user=self.owner, event=event)

        self.assertStatus(event, Status.PUBLISHED)

    def test_owner_can_publish_a_pending_event(self):
        event = self.make_event(status=Status.PENDING_APPROVAL)

        publish_event(user=self.owner, event=event)

        self.assertStatus(event, Status.PUBLISHED)

    def test_promoter_cannot_publish_even_their_own_event(self):
        event = self.make_event()

        with self.assertRaises(EventPermissionError):
            publish_event(user=self.promoter, event=event)

        self.assertStatus(event, Status.DRAFT)

    def test_owner_of_another_venue_cannot_publish(self):
        other_venue = Venue.objects.create(name="Other", city="Birmingham")
        other_owner = create_user(username="other_owner")
        VenueMembership.objects.create(
            user=other_owner, venue=other_venue, role=Role.OWNER
        )
        event = self.make_event()

        with self.assertRaises(EventPermissionError):
            publish_event(user=other_owner, event=event)

    def test_published_and_cancelled_events_cannot_be_published(self):
        for status in (Status.PUBLISHED, Status.CANCELLED):
            with self.subTest(status=status):
                event = self.make_event(status=status)

                with self.assertRaises(InvalidEventTransitionError):
                    publish_event(user=self.owner, event=event)

                self.assertStatus(event, status)


class RejectEventTests(EventTransitionTestCase):
    def test_owner_can_reject_a_pending_event_back_to_draft(self):
        event = self.make_event(status=Status.PENDING_APPROVAL)

        reject_event(user=self.owner, event=event)

        self.assertStatus(event, Status.DRAFT)

    def test_promoter_cannot_reject(self):
        event = self.make_event(status=Status.PENDING_APPROVAL)

        with self.assertRaises(EventPermissionError):
            reject_event(user=self.promoter, event=event)

        self.assertStatus(event, Status.PENDING_APPROVAL)

    def test_only_pending_events_can_be_rejected(self):
        for status in (Status.DRAFT, Status.PUBLISHED, Status.CANCELLED):
            with self.subTest(status=status):
                event = self.make_event(status=status)

                with self.assertRaises(InvalidEventTransitionError):
                    reject_event(user=self.owner, event=event)


class ReadinessValidationTests(EventTransitionTestCase):
    def assertRejectedForBeingIncomplete(self, event):
        for service, user in (
            (submit_event, self.promoter),
            (publish_event, self.owner),
        ):
            with self.subTest(service=service.__name__):
                with self.assertRaises(EventValidationError):
                    service(user=user, event=event)

        self.assertStatus(event, Status.DRAFT)

    def test_event_needs_at_least_one_ticket_type(self):
        event = self.make_event(with_ticket_type=False)

        self.assertRejectedForBeingIncomplete(event)

    def test_event_must_start_in_the_future(self):
        event = self.make_event(
            starts_at=timezone.now() - timedelta(hours=1),
            doors_open_at=None,
        )

        self.assertRejectedForBeingIncomplete(event)

    def test_doors_must_open_before_the_start(self):
        starts_at = timezone.now() + timedelta(days=7)
        event = self.make_event(
            starts_at=starts_at,
            doors_open_at=starts_at + timedelta(hours=1),
        )

        self.assertRejectedForBeingIncomplete(event)

    def test_doors_time_is_optional(self):
        event = self.make_event(doors_open_at=None)

        publish_event(user=self.owner, event=event)

        self.assertStatus(event, Status.PUBLISHED)


class CancelEventTests(EventTransitionTestCase):
    def setUp(self):
        super().setUp()
        self.customer = create_user(username="customer")
        self.event = self.make_event(status=Status.PUBLISHED)
        self.ticket_type = self.event.ticket_types.get()

    def book(self, quantity=2, *, confirm=False, ticket_type=None):
        ticket_type = ticket_type or self.ticket_type
        booking = create_booking(
            user=self.customer,
            ticket_type_id=ticket_type.pk,
            quantity=quantity,
        )

        if confirm:
            booking = confirm_booking(
                user=self.customer,
                reference=booking.reference,
            )

        return booking

    def ticket_statuses(self, booking):
        return set(
            Ticket.objects
            .filter(booking_item__booking=booking)
            .values_list("status", flat=True)
        )

    def test_owner_can_cancel_a_published_event(self):
        result = cancel_event(user=self.owner, event=self.event)

        self.assertEqual(result.status, Status.CANCELLED)
        self.assertStatus(self.event, Status.CANCELLED)

    def test_promoter_cannot_cancel_even_their_own_event(self):
        with self.assertRaises(EventPermissionError):
            cancel_event(user=self.promoter, event=self.event)

        self.assertStatus(self.event, Status.PUBLISHED)

    def test_only_published_events_can_be_cancelled(self):
        for status in (Status.DRAFT, Status.PENDING_APPROVAL, Status.CANCELLED):
            with self.subTest(status=status):
                event = self.make_event(status=status)

                with self.assertRaises(InvalidEventTransitionError):
                    cancel_event(user=self.owner, event=event)

                self.assertStatus(event, status)

    def test_pending_bookings_are_cancelled(self):
        booking = self.book()

        cancel_event(user=self.owner, event=self.event)

        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)

    def test_confirmed_bookings_and_their_tickets_are_cancelled(self):
        booking = self.book(confirm=True)
        self.assertEqual(self.ticket_statuses(booking), {Ticket.Status.VALID})

        cancel_event(user=self.owner, event=self.event)

        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.ticket_statuses(booking), {Ticket.Status.CANCELLED})

    def test_records_are_kept_not_deleted(self):
        self.book(confirm=True)
        self.book(quantity=1)

        cancel_event(user=self.owner, event=self.event)

        self.assertEqual(Booking.objects.count(), 2)
        self.assertEqual(Ticket.objects.count(), 2)

    def test_used_tickets_are_left_alone(self):
        booking = self.book(quantity=1, confirm=True)
        Ticket.objects.filter(booking_item__booking=booking).update(
            status=Ticket.Status.USED,
            scanned_at=timezone.now(),
        )

        cancel_event(user=self.owner, event=self.event)

        self.assertEqual(self.ticket_statuses(booking), {Ticket.Status.USED})

    def test_other_events_bookings_are_untouched(self):
        other_event = self.make_event(status=Status.PUBLISHED, title="Other gig")
        other_booking = self.book(
            confirm=True,
            ticket_type=other_event.ticket_types.get(),
        )

        cancel_event(user=self.owner, event=self.event)

        other_booking.refresh_from_db()
        self.assertEqual(other_booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(
            self.ticket_statuses(other_booking), {Ticket.Status.VALID}
        )

    def test_already_cancelled_bookings_stay_cancelled(self):
        booking = self.book()
        cancel_booking(user=self.customer, reference=booking.reference)
        self.ticket_type.refresh_from_db()
        stock_before = self.ticket_type.quantity_available

        cancel_event(user=self.owner, event=self.event)

        booking.refresh_from_db()
        self.ticket_type.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.assertEqual(self.ticket_type.quantity_available, stock_before)

    def test_stock_is_left_as_it_was(self):
        self.book(quantity=2)
        self.ticket_type.refresh_from_db()
        stock_before = self.ticket_type.quantity_available

        cancel_event(user=self.owner, event=self.event)

        self.ticket_type.refresh_from_db()
        self.assertEqual(self.ticket_type.quantity_available, stock_before)

    def test_cannot_book_a_cancelled_event(self):
        cancel_event(user=self.owner, event=self.event)

        with self.assertRaises(EventNotPublishedError):
            self.book()

    def test_pending_booking_cannot_be_confirmed_after_cancellation(self):
        booking = self.book()
        cancel_event(user=self.owner, event=self.event)

        with self.assertRaises(TicketingError):
            confirm_booking(user=self.customer, reference=booking.reference)