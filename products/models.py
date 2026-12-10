from django.conf import settings
from django.db import models

# Create your models here.


class Category(models.Model):
    """ This model represents a product category in the inventory system. 
    It is used to categorize products for better organization and management. """

    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="inventory_categories",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "name"),
                name="unique_category_name_per_user",
            )
        ]

    def __str__(self):
        return f'{self.name}'


class Product(models.Model):
    """ This model represents a product in the inventory system. 
    It contains information about the product, including its category, pricing, and availability. """

    id = models.BigAutoField(primary_key=True)
    name = models.CharField(max_length=200)
    
    description = models.TextField(blank=True, null=True)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.name} (Name: {self.name}) (Price: {self.price}) (Category: {self.category.name})'