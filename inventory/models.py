from django.db import models

# Create your models here.

class Stock(models.Model):
    """ This model represents the stock of a product in the inventory system. 
    It keeps track of the quantity of each product available in the inventory. """

    id = models.BigAutoField(primary_key=True)
    product = models.OneToOneField('products.Product', on_delete=models.CASCADE, related_name='stock')
    quantity = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Product: {self.product.name}, Quantity: {self.quantity}'

    
class StockMovement(models.Model):
    """ This model represents a stock movement in the inventory system. 
    It records the changes in stock levels for products, including additions and removals. """

    class MovementType(models.TextChoices):
        """ This inner class defines the possible types of stock movements. 
        It uses Django's TextChoices to create a set of choices for the movement_type field. """
        
        ADDITION = "addition", "Addition"
        REMOVAL = "removal", "Removal"

    id = models.BigAutoField(primary_key=True)
    product_id = models.ForeignKey('products.Product', on_delete=models.CASCADE, related_name='stock_movements')
    movement_type = models.CharField(max_length=50, choices=MovementType.choices)
    quantity = models.PositiveIntegerField()
    quantity_before = models.PositiveIntegerField()
    quantity_after = models.PositiveIntegerField()
    reason = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Product: {self.product_id.name}, Movement Type: {self.movement_type}, Quantity: {self.quantity}'
