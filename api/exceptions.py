from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from tickets.exceptions import (
    EventPermissionError,
    EventValidationError,
    InvalidEventTransitionError,
    TicketingError,
)

STATUS_BY_EXCEPTION = [
    (EventPermissionError, 403),
    (InvalidEventTransitionError, 409),
    (EventValidationError, 400),
    (TicketingError, 400),
]


def api_exception_handler(exc, context):
    for exception_type, status_code in STATUS_BY_EXCEPTION:
        if isinstance(exc, exception_type):
            return Response({"detail": str(exc)}, status=status_code)

    return drf_exception_handler(exc, context)