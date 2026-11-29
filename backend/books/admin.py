from django.contrib import admin

from .models import Book, Offer, Scan


class OfferInline(admin.TabularInline):
    model = Offer
    extra = 0


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "owner", "status", "source", "created_at")
    list_filter = ("status", "source")
    search_fields = ("title", "author", "isbn")
    inlines = [OfferInline]


@admin.register(Scan)
class ScanAdmin(admin.ModelAdmin):
    list_display = ("id", "owner", "status", "created_at")
    list_filter = ("status",)


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("title", "site_name", "price", "currency", "condition", "fetched_at")
    list_filter = ("site",)
