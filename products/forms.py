from django import forms

from .models import Category, Product


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ("name", "description")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        existing_categories = Category.objects.filter(user=self.user, name=name)
        if self.instance.pk:
            existing_categories = existing_categories.exclude(pk=self.instance.pk)
        if existing_categories.exists():
            raise forms.ValidationError("You already have a category with this name.")
        return name


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ("name", "category", "description", "price", "is_active")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "price": forms.NumberInput(attrs={"min": "0.01", "step": "0.01"}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        category_field = self.fields["category"]
        if not isinstance(category_field, forms.ModelChoiceField):
            raise TypeError("Product category must be a model choice field.")
        category_field.queryset = Category.objects.filter(user=user)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        self.fields["is_active"].widget.attrs["class"] = "form-check-input"

    def clean_name(self):
        return self.cleaned_data["name"].strip()

    def clean_price(self):
        price = self.cleaned_data["price"]
        if price <= 0:
            raise forms.ValidationError("Price must be greater than zero.")
        return price
