from django.urls import path

from . import api

app_name = "cart"

urlpatterns = [
    path("", api.collection, name="collection"),
    path("merge/", api.merge, name="merge"),
    path("items/<uuid:product_uuid>/", api.item, name="item"),
]
