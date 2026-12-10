from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render

from inventory.forms import StockMovementForm
from inventory.constants import LOW_STOCK_THRESHOLD
from inventory.models import Stock, StockMovement

from .forms import CategoryForm, ProductForm
from .models import Category, Product


@login_required
def product_list(request):
    products = (
        Product.objects.filter(category__user=request.user)
        .select_related("category")
        .annotate(stock_quantity=Coalesce("stock__quantity", Value(0)))
        .order_by("name")
    )
    search = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "").strip()

    if search:
        products = products.filter(name__icontains=search)
    if category_id.isdigit():
        products = products.filter(category_id=category_id)

    return render(
        request,
        "inventory/product_list.html",
        {
            "products": products,
            "categories": Category.objects.filter(user=request.user).order_by("name"),
            "search": search,
            "selected_category": category_id,
            "low_stock_threshold": LOW_STOCK_THRESHOLD,
        },
    )


@login_required
def category_list(request):
    categories = (
        Category.objects.filter(user=request.user)
        .annotate(product_count=Count("products"))
        .order_by("name")
    )
    return render(
        request,
        "inventory/category_list.html",
        {"categories": categories},
    )


@login_required
def product_create(request):
    categories_available = Category.objects.filter(user=request.user).exists()
    form = ProductForm(
        request.POST if request.method == "POST" else None,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            product = form.save()
            Stock.objects.create(product=product)
        return redirect("product_detail", pk=product.pk)

    return render(
        request,
        "inventory/product_form.html",
        {
            "form": form,
            "page_title": "Add product",
            "categories_available": categories_available,
        },
    )


@login_required
def category_create(request):
    form = CategoryForm(
        request.POST if request.method == "POST" else None,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        category = form.save(commit=False)
        category.user = request.user
        category.save()
        messages.success(request, "Category created. You can now add a product.")
        return redirect("product_create")

    return render(
        request,
        "inventory/category_form.html",
        {"form": form, "page_title": "Add category"},
    )


@login_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk, category__user=request.user)
    form = ProductForm(
        request.POST if request.method == "POST" else None,
        instance=product,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("product_detail", pk=product.pk)

    return render(
        request,
        "inventory/product_form.html",
        {
            "form": form,
            "page_title": "Edit product",
            "product": product,
            "categories_available": True,
        },
    )


@login_required
def product_detail(request, pk):
    product = get_object_or_404(
        Product.objects.select_related("category"),
        pk=pk,
        category__user=request.user,
    )
    stock, _ = Stock.objects.get_or_create(product=product)
    form = StockMovementForm(request.POST if request.method == "POST" else None)

    if request.method == "POST" and form.is_valid():
        movement_type = form.cleaned_data["movement_type"]
        quantity = form.cleaned_data["quantity"]

        with transaction.atomic():
            stock = Stock.objects.select_for_update().get(pk=stock.pk)
            quantity_before = stock.quantity
            if (
                movement_type == StockMovement.MovementType.REMOVAL
                and quantity > quantity_before
            ):
                form.add_error(
                    "quantity",
                    f"Only {quantity_before} items are currently in stock.",
                )
            else:
                quantity_after = (
                    quantity_before + quantity
                    if movement_type == StockMovement.MovementType.ADDITION
                    else quantity_before - quantity
                )
                stock.quantity = quantity_after
                stock.save(update_fields=("quantity", "updated_at"))
                StockMovement.objects.create(
                    product_id=product,
                    movement_type=movement_type,
                    quantity=quantity,
                    quantity_before=quantity_before,
                    quantity_after=quantity_after,
                    reason=form.cleaned_data["reason"],
                )
                action = (
                    "Added"
                    if movement_type == StockMovement.MovementType.ADDITION
                    else "Removed"
                )
                messages.success(
                    request,
                    f"{action} {quantity} unit(s). "
                    f"{product.name} now has {quantity_after} in stock.",
                )
                return redirect("product_detail", pk=product.pk)

    return render(
        request,
        "inventory/product_detail.html",
        {
            "product": product,
            "stock": stock,
            "form": form,
            "movements": StockMovement.objects.filter(product_id=product)
            .order_by("-created_at")[:12],
        },
    )
