from django.urls import path
from . import api

urlpatterns = [
    path('', api.admin_collection),
    path('<uuid:order_uuid>/', api.admin_detail),
]
