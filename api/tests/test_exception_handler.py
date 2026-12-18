from django.http import Http404
from django.test import SimpleTestCase

from api.exceptions import api_exception_handler
from tickets.exceptions import (
    EventPermissionError,
    EventValidationError,
    InvalidEventTransitionError,
    TicketingError,
)


class ApiExceptionHandlerTests(SimpleTestCase):
    def test_domain_errors_map_to_http_statuses(self):
        cases = [
            (EventPermissionError("no"), 403),
            (InvalidEventTransitionError("bad state"), 409),
            (EventValidationError("incomplete"), 400),
            (TicketingError("generic"), 400),
        ]

        for exc, expected in cases:
            with self.subTest(exc=type(exc).__name__):
                response = api_exception_handler(exc, {})

                self.assertEqual(response.status_code, expected)
                self.assertEqual(response.data, {"detail": str(exc)})

    def test_other_exceptions_fall_through_to_drf(self):
        response = api_exception_handler(Http404(), {})

        self.assertEqual(response.status_code, 404)

    def test_unknown_errors_are_not_swallowed(self):
        self.assertIsNone(api_exception_handler(RuntimeError("boom"), {}))