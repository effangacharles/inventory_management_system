from django import forms

from .models import StockMovement


class StockReductionForm(forms.Form):
    quantity = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={"min": 1}),
    )
    reason = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={"maxlength": 500}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class StockMovementForm(forms.ModelForm):
    class Meta:
        model = StockMovement
        fields = ("movement_type", "quantity", "reason")
        widgets = {
            "quantity": forms.NumberInput(attrs={"min": 1}),
            "reason": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["movement_type"].initial = StockMovement.MovementType.ADDITION
        quantity_field = self.fields["quantity"]
        if not isinstance(quantity_field, forms.IntegerField):
            raise TypeError("Stock quantity must use an integer form field.")
        quantity_field.min_value = 1
        quantity_field.widget.attrs["min"] = 1
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"

    def clean_quantity(self):
        quantity = self.cleaned_data["quantity"]
        if quantity < 1:
            raise forms.ValidationError("Enter a quantity greater than zero.")
        return quantity
