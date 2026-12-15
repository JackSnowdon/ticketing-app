from django.contrib import admin

from .models import (
    Booking, 
    BookingItem, 
    Event, 
    Ticket, 
    TicketType, 
    Venue, 
    VenueMembership,
)


@admin.register(Venue)
class VenueAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "city"]
    search_fields = ["name", "city"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "venue", "starts_at", "status", "created_by")
    list_filter = ("status", "venue")
    search_fields = ("title", "venue__name")
    date_hierarchy = "starts_at"
    raw_id_fields = ("created_by",)


@admin.register(TicketType)
class TicketTypeAdmin(admin.ModelAdmin):
    list_display = (
        "event",
        "name",
        "price",
        "quantity_total",
        "quantity_available",
        "max_per_booking",
    )
    list_filter = ("event",)


class BookingItemInline(admin.TabularInline):
    model = BookingItem
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("reference", "user", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("reference", "user__username")
    inlines = [BookingItemInline]


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = (
        "reference",
        "booking_item",
        "status",
        "scanned_at",
        "scanned_by",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = ("reference", "id", "booking_item__booking__reference")
    readonly_fields = ("id", "created_at")
    raw_id_fields = ("booking_item", "scanned_by")


@admin.register(VenueMembership)
class VenueMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "venue", "role", "created_at")
    list_filter = ("role", "venue")
    search_fields = ("user__username", "venue__name")
    raw_id_fields = ("user",)
    readonly_fields = ("created_at",)