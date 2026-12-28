from django.urls import path

from . import api, shipping_api

app_name = "delivery"

urlpatterns = [
    path("", api.collection, name="collection"),
    path("cities/", shipping_api.city_search, name="cities"),
    path("points/", shipping_api.point_search, name="points"),
    path("estimate/", shipping_api.checkout_estimate, name="estimate"),
    path("<str:service>/", api.item, name="item"),
]
