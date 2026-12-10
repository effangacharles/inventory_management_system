from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from products.models import Category, Product

from .models import Stock, StockMovement


class InventoryViewsTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="inventory-user",
            password="Secure-test-password-2026",
        )
        self.client.force_login(self.user)
        self.category = Category.objects.create(user=self.user, name="Office")
        self.product = Product.objects.create(
            name="Notebook",
            category=self.category,
            price=Decimal("9.99"),
        )
        self.stock = Stock.objects.create(product=self.product, quantity=3)

    def test_dashboard_shows_stock_and_inventory_value(self):
        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_items"], 3)
        self.assertEqual(response.context["inventory_value"], Decimal("29.97"))
        self.assertContains(response, "Overview")
        self.assertContains(response, "Notebook")
        self.assertContains(response, "Manage stock")
        self.assertContains(response, "Add quantity")

    def test_stock_levels_show_quantities_and_recent_movements(self):
        movement = StockMovement.objects.create(
            product_id=self.product,
            movement_type=StockMovement.MovementType.ADDITION,
            quantity=3,
            quantity_before=0,
            quantity_after=3,
            reason="Initial count",
        )

        response = self.client.get(reverse("stock_levels"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_products"], 1)
        self.assertEqual(response.context["total_items"], 3)
        self.assertEqual(response.context["low_stock_count"], 1)
        self.assertEqual(list(response.context["recent_movements"]), [movement])
        self.assertContains(response, "Stock levels")
        self.assertContains(response, "Initial count")
        self.assertContains(response, reverse("stock_levels"))

    def test_stock_levels_can_reduce_quantity_and_record_movement(self):
        response = self.client.post(
            reverse("reduce_stock", args=(self.product.pk,)),
            {"quantity": "2", "reason": "Damaged"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 1)
        movement = StockMovement.objects.get()
        self.assertEqual(movement.movement_type, StockMovement.MovementType.REMOVAL)
        self.assertEqual(movement.quantity, 2)
        self.assertEqual(movement.quantity_before, 3)
        self.assertEqual(movement.quantity_after, 1)
        self.assertEqual(movement.reason, "Damaged")
        self.assertContains(response, "Removed 2 unit(s). Notebook now has 1 in stock.")

    def test_stock_reduction_cannot_remove_more_than_available(self):
        response = self.client.post(
            reverse("reduce_stock", args=(self.product.pk,)),
            {"quantity": "4", "reason": "Sale"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 3)
        self.assertFalse(StockMovement.objects.exists())
        self.assertContains(
            response,
            "Cannot remove 4 units from Notebook; only 3 are in stock.",
        )

    def test_stock_reduction_rejects_zero_quantity(self):
        response = self.client.post(
            reverse("reduce_stock", args=(self.product.pk,)),
            {"quantity": "0", "reason": "Invalid adjustment"},
            follow=True,
        )

        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 3)
        self.assertFalse(StockMovement.objects.exists())
        self.assertContains(response, "Enter a valid quantity greater than zero.")

    def test_stock_reduction_does_not_allow_access_to_another_users_product(self):
        other_user = get_user_model().objects.create_user(
            username="other-reduction-user",
            password="Another-secure-test-password",
        )
        other_category = Category.objects.create(user=other_user, name="Private")
        other_product = Product.objects.create(
            name="Private product",
            category=other_category,
            price=Decimal("3.00"),
        )
        other_stock = Stock.objects.create(product=other_product, quantity=5)

        response = self.client.post(
            reverse("reduce_stock", args=(other_product.pk,)),
            {"quantity": "1", "reason": "Unauthorized"},
        )

        self.assertEqual(response.status_code, 404)
        other_stock.refresh_from_db()
        self.assertEqual(other_stock.quantity, 5)
        self.assertFalse(StockMovement.objects.exists())

    def test_stock_levels_do_not_show_other_users_inventory_or_movements(self):
        other_user = get_user_model().objects.create_user(
            username="other-stock-user",
            password="Another-secure-test-password",
        )
        other_category = Category.objects.create(user=other_user, name="Private")
        other_product = Product.objects.create(
            name="Private stock item",
            category=other_category,
            price=Decimal("3.00"),
        )
        Stock.objects.create(product=other_product, quantity=8)
        StockMovement.objects.create(
            product_id=other_product,
            movement_type=StockMovement.MovementType.ADDITION,
            quantity=8,
            quantity_before=0,
            quantity_after=8,
            reason="Private adjustment",
        )

        response = self.client.get(reverse("stock_levels"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_products"], 1)
        self.assertEqual(response.context["total_items"], 3)
        self.assertEqual(list(response.context["recent_movements"]), [])
        self.assertContains(response, "Notebook")
        self.assertNotContains(response, "Private stock item")
        self.assertNotContains(response, "Private adjustment")

    def test_dashboard_only_shows_the_signed_in_users_inventory(self):
        other_user = get_user_model().objects.create_user(
            username="other-inventory-user",
            password="Another-secure-test-password",
        )
        other_category = Category.objects.create(user=other_user, name="Office")
        other_product = Product.objects.create(
            name="Foreign item",
            category=other_category,
            price=Decimal("2.50"),
        )
        Stock.objects.create(product=other_product, quantity=4)
        self.client.force_login(other_user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_products"], 1)
        self.assertEqual(response.context["total_items"], 4)
        self.assertEqual(response.context["inventory_value"], Decimal("10.00"))
        self.assertContains(response, "Foreign item")
        self.assertNotContains(response, "Notebook")

    def test_product_list_only_shows_the_signed_in_users_products(self):
        other_user = get_user_model().objects.create_user(
            username="other-list-user",
            password="Another-secure-test-password",
        )
        other_category = Category.objects.create(user=other_user, name="Office")
        Product.objects.create(
            name="Private product",
            category=other_category,
            price=Decimal("2.50"),
        )

        response = self.client.get(reverse("product_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Notebook")
        self.assertNotContains(response, "Private product")
        self.assertEqual(list(response.context["categories"]), [self.category])

    def test_category_menu_lists_only_owned_categories_and_product_counts(self):
        other_user = get_user_model().objects.create_user(
            username="other-category-list-user",
            password="Another-secure-test-password",
        )
        Category.objects.create(user=other_user, name="Private category")

        response = self.client.get(reverse("category_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Office")
        self.assertContains(response, "1")
        self.assertNotContains(response, "Private category")
        self.assertContains(response, reverse("category_create"))

    def test_product_create_prompts_for_category_first(self):
        user = get_user_model().objects.create_user(
            username="no-category-user",
            password="Another-secure-test-password",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("product_create"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Create a category first")
        self.assertContains(response, reverse("category_create"))

    def test_foreign_product_detail_edit_and_stock_adjustment_are_denied(self):
        other_user = get_user_model().objects.create_user(
            username="other-detail-user",
            password="Another-secure-test-password",
        )
        other_category = Category.objects.create(user=other_user, name="Private")
        other_product = Product.objects.create(
            name="Private product",
            category=other_category,
            price=Decimal("2.50"),
        )
        other_stock = Stock.objects.create(product=other_product, quantity=4)

        detail_url = reverse("product_detail", args=(other_product.pk,))
        edit_url = reverse("product_edit", args=(other_product.pk,))
        self.assertEqual(self.client.get(detail_url).status_code, 404)
        self.assertEqual(self.client.get(edit_url).status_code, 404)

        response = self.client.post(
            edit_url,
            {
                "name": "Modified by another user",
                "category": self.category.pk,
                "description": "",
                "price": "2.50",
                "is_active": "on",
            },
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.post(
            detail_url,
            {"movement_type": "addition", "quantity": "3", "reason": "Restock"},
        )

        self.assertEqual(response.status_code, 404)
        other_product.refresh_from_db()
        self.assertEqual(other_product.name, "Private product")
        other_stock.refresh_from_db()
        self.assertEqual(other_stock.quantity, 4)
        self.assertFalse(StockMovement.objects.exists())

    def test_product_form_rejects_foreign_categories_and_category_is_owned(self):
        other_user = get_user_model().objects.create_user(
            username="other-category-user",
            password="Another-secure-test-password",
        )
        other_category = Category.objects.create(user=other_user, name="Office")
        product_count = Product.objects.count()

        response = self.client.post(
            reverse("product_create"),
            {
                "name": "Cross-account product",
                "category": other_category.pk,
                "description": "",
                "price": "1.25",
                "is_active": "on",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Product.objects.count(), product_count)
        self.assertContains(response, "Select a valid choice")

        self.client.post(
            reverse("category_create"),
            {"name": "Hardware", "description": ""},
        )
        self.assertTrue(
            Category.objects.filter(user=self.user, name="Hardware").exists()
        )

    def test_product_create_initializes_zero_stock(self):
        response = self.client.post(
            reverse("product_create"),
            {
                "name": "Pencil",
                "category": self.category.pk,
                "description": "",
                "price": "1.25",
                "is_active": "on",
            },
        )

        product = Product.objects.get(name="Pencil")
        self.assertRedirects(response, reverse("product_detail", args=(product.pk,)))
        self.assertEqual(Stock.objects.get(product=product).quantity, 0)

    def test_category_create_returns_to_product_form(self):
        response = self.client.post(
            reverse("category_create"),
            {"name": "Hardware", "description": ""},
        )

        self.assertRedirects(response, reverse("product_create"))
        self.assertTrue(
            Category.objects.filter(user=self.user, name="Hardware").exists()
        )

    def test_stock_adjustment_records_movement_and_prevents_overdraw(self):
        detail_url = reverse("product_detail", args=(self.product.pk,))
        response = self.client.post(
            detail_url,
            {"movement_type": "addition", "quantity": "2", "reason": "Restock"},
        )

        self.assertRedirects(response, detail_url)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 5)
        movement = StockMovement.objects.get()
        self.assertEqual(movement.quantity_before, 3)
        self.assertEqual(movement.quantity_after, 5)

        response = self.client.post(
            detail_url,
            {"movement_type": "removal", "quantity": "6", "reason": "Sale"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Only 5 items are currently in stock.")
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 5)
        self.assertEqual(StockMovement.objects.count(), 1)

    def test_stock_can_be_added_from_zero_with_confirmation(self):
        self.stock.quantity = 0
        self.stock.save(update_fields=("quantity",))
        detail_url = reverse("product_detail", args=(self.product.pk,))
        page = self.client.get(detail_url)
        self.assertEqual(
            page.context["form"]["movement_type"].value(),
            StockMovement.MovementType.ADDITION,
        )
        self.assertEqual(page.context["form"]["quantity"].field.min_value, 1)
        self.assertContains(page, "Add quantity")
        self.assertContains(page, "Remove quantity")
        self.assertNotContains(page, '<select name="movement_type"')

        response = self.client.post(
            detail_url,
            {"movement_type": "addition", "quantity": "4", "reason": "Initial count"},
        )

        self.assertRedirects(response, detail_url, fetch_redirect_response=False)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity, 4)
        response = self.client.get(detail_url)
        self.assertContains(response, "Added 4 unit(s). Notebook now has 4 in stock.")

    def test_product_list_search_filters_catalog(self):
        Product.objects.create(
            name="Marker",
            category=self.category,
            price=Decimal("2.50"),
        )

        response = self.client.get(reverse("product_list"), {"q": "note"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Notebook")
        self.assertNotContains(response, "Marker")
