from django.contrib import admin

from .models import Stock, StockMovement


@admin.register(Stock)
class StockAdmin(admin.ModelAdmin):
    list_display = ("product", "quantity", "updated_at")
    search_fields = ("product__name",)
    list_select_related = ("product",)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        "product_id",
        "movement_type",
        "quantity",
        "quantity_before",
        "quantity_after",
        "created_at",
    )
    list_filter = ("movement_type", "created_at")
    search_fields = ("product_id__name", "reason")
    list_select_related = ("product_id",)
