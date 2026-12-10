from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render

from products.models import Product

from .constants import LOW_STOCK_THRESHOLD
from .forms import StockReductionForm
from .models import Stock, StockMovement


@login_required
def dashboard(request):
    stock_totals = Stock.objects.filter(
        product__category__user=request.user
    ).aggregate(
        total_items=Coalesce(Sum("quantity"), Value(0)),
        inventory_value=Coalesce(
            Sum(
                ExpressionWrapper(
                    F("quantity") * F("product__price"),
                    output_field=DecimalField(max_digits=20, decimal_places=2),
                )
            ),
            Value(0),
            output_field=DecimalField(max_digits=20, decimal_places=2),
        ),
    )
    low_stock = (
        Product.objects.filter(category__user=request.user, is_active=True)
        .select_related("category")
        .annotate(stock_quantity=Coalesce("stock__quantity", Value(0)))
        .filter(stock_quantity__lte=LOW_STOCK_THRESHOLD)
        .order_by("stock_quantity", "name")
    )
    low_stock_count = low_stock.count()
    low_stock_products = low_stock[:6]
    recent_movements = (
        StockMovement.objects.filter(product_id__category__user=request.user)
        .select_related("product_id")
        .order_by("-created_at")[:8]
    )

    return render(
        request,
        "inventory/dashboard.html",
        {
            "active_products": Product.objects.filter(
                category__user=request.user,
                is_active=True,
            ).count(),
            "total_items": stock_totals["total_items"],
            "inventory_value": stock_totals["inventory_value"],
            "low_stock_count": low_stock_count,
            "low_stock_products": low_stock_products,
            "recent_movements": recent_movements,
            "low_stock_threshold": LOW_STOCK_THRESHOLD,
        },
    )


@login_required
def reduce_stock(request, pk):
    if request.method != "POST":
        return redirect("stock_levels")

    product = get_object_or_404(
        Product,
        pk=pk,
        category__user=request.user,
    )
    form = StockReductionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a valid quantity greater than zero.")
        return redirect("stock_levels")

    quantity = form.cleaned_data["quantity"]
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=product.pk)
        stock, _ = Stock.objects.select_for_update().get_or_create(product=product)
        quantity_before = stock.quantity

        if quantity > quantity_before:
            messages.error(
                request,
                f"Cannot remove {quantity} units from {product.name}; "
                f"only {quantity_before} are in stock.",
            )
        else:
            quantity_after = quantity_before - quantity
            stock.quantity = quantity_after
            stock.save(update_fields=("quantity", "updated_at"))
            StockMovement.objects.create(
                product_id=product,
                movement_type=StockMovement.MovementType.REMOVAL,
                quantity=quantity,
                quantity_before=quantity_before,
                quantity_after=quantity_after,
                reason=form.cleaned_data["reason"],
            )
            messages.success(
                request,
                f"Removed {quantity} unit(s). "
                f"{product.name} now has {quantity_after} in stock.",
            )

    return redirect("stock_levels")


@login_required
def stock_levels(request):
    products = (
        Product.objects.filter(category__user=request.user)
        .select_related("category")
        .annotate(
            stock_quantity=Coalesce("stock__quantity", Value(0)),
            stock_updated_at=F("stock__updated_at"),
        )
        .order_by("stock_quantity", "name")
    )
    stock_totals = Stock.objects.filter(
        product__category__user=request.user
    ).aggregate(total_items=Coalesce(Sum("quantity"), Value(0)))
    recent_movements = (
        StockMovement.objects.filter(product_id__category__user=request.user)
        .select_related("product_id", "product_id__category")
        .order_by("-created_at")[:20]
    )

    return render(
        request,
        "inventory/stock_levels.html",
        {
            "products": products,
            "total_products": products.count(),
            "total_items": stock_totals["total_items"],
            "low_stock_count": products.filter(
                is_active=True,
                stock_quantity__lte=LOW_STOCK_THRESHOLD,
            ).count(),
            "movement_count": StockMovement.objects.filter(
                product_id__category__user=request.user
            ).count(),
            "recent_movements": recent_movements,
            "low_stock_threshold": LOW_STOCK_THRESHOLD,
        },
    )
