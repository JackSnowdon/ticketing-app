class TicketingError(Exception):
    """Base exception for ticketing business rules."""


class InsufficientTicketsError(TicketingError):
    pass


class InvalidQuantityError(TicketingError):
    pass


class EventNotPublishedError(TicketingError):
    pass


class InvalidTicketCodeError(TicketingError):
    pass


class InvalidBookingStateError(TicketingError):
    pass


class BookingClosedError(EventNotPublishedError):
    pass


class EventPermissionError(TicketingError):
    pass


class InvalidEventTransitionError(TicketingError):
    pass


class EventValidationError(TicketingError):
    pass