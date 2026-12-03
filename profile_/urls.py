from django.urls import path
from cart import api as cart
from delivery import api as delivery
from orders import api as orders
from notifications import api as messenger

urlpatterns = [
    path('messengers/', messenger.links),
    path('messengers/<str:provider>/', messenger.link_action),
    path('cart/', cart.collection),
    path('cart/merge/', cart.merge),
    path('cart/items/<uuid:product_uuid>/', cart.item),
    path('delivery/', delivery.collection),
    path('delivery/<str:service>/', delivery.item),
    path('orders/', orders.collection),
    path('orders/checkout/', orders.checkout_preview),
    path('orders/<uuid:order_uuid>/cancel/', orders.cancel),
    path('orders/<uuid:order_uuid>/', orders.detail),
]
