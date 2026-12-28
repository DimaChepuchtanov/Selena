from django.urls import path
from backend.cart import api as cart
from backend.delivery import api as delivery
from backend.delivery import shipping_api
from backend.orders import api as orders
from backend.notifications import api as messenger

urlpatterns = [
    path('messengers/', messenger.links),
    path('messengers/<str:provider>/', messenger.link_action),
    path('cart/', cart.collection),
    path('cart/merge/', cart.merge),
    path('cart/items/<uuid:product_uuid>/', cart.item),
    path('delivery/', delivery.collection),
    path('delivery/cities/', shipping_api.city_search),
    path('delivery/points/', shipping_api.point_search),
    path('delivery/estimate/', shipping_api.checkout_estimate),
    path('delivery/<str:service>/', delivery.item),
    path('orders/', orders.collection),
    path('orders/checkout/', orders.checkout_preview),
    path('orders/<uuid:order_uuid>/cancel/', orders.cancel),
    path('orders/<uuid:order_uuid>/tracking/', shipping_api.customer_tracking),
    path('orders/<uuid:order_uuid>/', orders.detail),
]
