from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("stock/", views.stock_levels, name="stock_levels"),
    path("stock/<int:pk>/reduce/", views.reduce_stock, name="reduce_stock"),
]
