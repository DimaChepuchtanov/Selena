from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from catalog.public_detail_api import PublicProductDetail
from cart.api import quote
from notifications.api import webhook
from catalog.urls import urls as catalog_urls
from identity.views import current_user_view, profile_redirect

urlpatterns = [
    path("api/bots/<str:provider>/", webhook),
    path("", RedirectView.as_view(url=settings.FRONTEND_ORIGIN + "/", permanent=False)),
    path("profile/", profile_redirect, name="profile-redirect"),
    path("user/", include("identity.urls")),
    path("api/cart/quote/", quote, name="cart-quote"),
    path("api/profile/cart/", include("cart.urls")),
    path("api/profile/delivery/", include("delivery.urls")),
    path("api/profile/orders/", include("orders.urls")),
    path("api/profile/messengers/", include("notifications.urls")),
    path("api/manage/orders/", include("orders.admin_urls")),
    path("api/me/", current_user_view, name="current-user"),
    path("api/manage/", include("catalog.admin.admin_urls")),
    path(
        "api/catalog/products/<uuid:product_id>/",
        PublicProductDetail.as_view(),
        name="public-product-detail",
    ),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
] + catalog_urls

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
