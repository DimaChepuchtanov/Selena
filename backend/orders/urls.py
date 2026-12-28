from django.urls import path

from delivery import shipping_api

from . import api

app_name = "orders"

urlpatterns = [
    path("", api.collection, name="collection"),
    path("checkout/", api.checkout_preview, name="checkout"),
    path("<uuid:order_uuid>/cancel/", api.cancel, name="cancel"),
    path(
        "<uuid:order_uuid>/tracking/", shipping_api.customer_tracking, name="tracking"
    ),
    path("<uuid:order_uuid>/", api.detail, name="detail"),
]
