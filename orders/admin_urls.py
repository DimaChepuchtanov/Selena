from django.urls import path
from . import api
from notifications import api as messenger

urlpatterns = [
    path('payment-settings/', messenger.payment_settings),
    path('conversations/', messenger.conversations),
    path('conversations/<int:link_id>/', messenger.conversation),
    path('', api.admin_collection),
    path('<uuid:order_uuid>/', api.admin_detail),
]
