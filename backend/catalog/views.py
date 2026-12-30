from django.conf import settings
from django.db.models import Prefetch
from django.shortcuts import redirect, get_object_or_404
from rest_framework.response import Response
from rest_framework.viewsets import ViewSet

from catalog.models import Product, Catalog, ProductImage


class PagesView(ViewSet):
    def catalog(self, request):
        url = settings.FRONTEND_ORIGIN.rstrip("/") + "/catalog"
        query = request.query_params.urlencode()
        return redirect(f"{url}?{query}" if query else url)


class CatalogView(ViewSet):
    def get_catalog(self, request):
        catalogs = Catalog.objects.order_by("-code")
        return Response(
            [{"id": cat.id, "name": cat.name, "code": cat.code} for cat in catalogs]
        )

    def get_current_catalog(self, request, catalog_id):
        catalog = get_object_or_404(Catalog, pk=catalog_id)
        products = (
            Product.objects.filter(catalog_id=catalog_id, is_published=True)
            .order_by("-created_at", "uuid")
            .prefetch_related(
                Prefetch(
                    "images",
                    queryset=ProductImage.gallery()[:1],
                    to_attr="cover_images",
                )
            )
        )
        return Response(
            [
                {
                    "uuid": card.uuid,
                    "catalog_id": catalog.pk,
                    "catalog_name": catalog.name,
                    "catalog_code": catalog.code,
                    "name": card.name,
                    "description": card.describe,
                    "price": card.price,
                    "stock": card.stock,
                    "image": card.cover_images[0].img.url
                    if card.cover_images
                    else None,
                }
                for card in products
            ]
        )
