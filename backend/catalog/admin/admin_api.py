from __future__ import annotations

from collections.abc import Mapping
from functools import partial
from uuid import UUID

from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Catalog, Product, ProductImage
from identity.models import User
from orders.models import OrderItem

from .admin_serializers import (
    AdminProductSerializer,
    CatalogSerializer,
    ImageInfoSerializer,
    ProductFilterSerializer,
    ProductWriteSerializer,
    UploadImageSerializer,
)


def _delete_file_after_commit(image: ProductImage) -> None:
    if image.img:
        transaction.on_commit(partial(image.img.delete, save=False), robust=True)


def _select_cover(
    product_id: UUID, image: ProductImage | None = None
) -> ProductImage | None:
    """Под блокировкой товара сохраняет выбор или восстанавливает обложку старой галереи."""
    if image is None:
        image = ProductImage.gallery().filter(product_id=product_id).first()
    if image is None or not image.is_primary:
        ProductImage.objects.filter(product_id=product_id, is_primary=True).update(
            is_primary=False
        )
        if image is not None:
            image.is_primary = True
            image.save(update_fields=["is_primary"])
    return image


class IsSelenaAdmin(BasePermission):
    message = "Доступ разрешён только пользователям с ролью администратора."

    def has_permission(self, request, view):
        """Разрешает управление каталогом только авторизованным администраторам."""
        user = request.user
        return isinstance(user, User) and user.is_authenticated and user.is_admin


class AdminAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsSelenaAdmin]


class AdminMe(AdminAPIView):
    def get(self, request):
        """Возвращает логин, код и название роли текущего администратора."""
        user = request.user
        return Response(
            {
                "login": user.login,
                "role": user.get_role_display(),
                "role_code": user.role,
            }
        )


class CatalogCollection(AdminAPIView):
    def get(self, request):
        qs = Catalog.objects.annotate(product_count=Count("product")).order_by("-code")
        return Response(CatalogSerializer(qs, many=True).data)

    def post(self, request):
        return Response({"detail": "Каталоги фиксированы."}, status=409)


class CatalogItem(AdminAPIView):
    def patch(self, request, catalog_id):
        get_object_or_404(Catalog, pk=catalog_id)
        return Response({"detail": "Каталоги нельзя переименовывать."}, status=409)

    def delete(self, request, catalog_id):
        get_object_or_404(Catalog, pk=catalog_id)
        return Response({"detail": "Каталоги нельзя удалять."}, status=409)


class ProductCollection(AdminAPIView):
    def get(self, request):
        filters = ProductFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        qs = (
            Product.objects.select_related("catalog")
            .prefetch_related("images")
            .order_by("-created_at", "pk")
        )
        if "catalog" in filters.validated_data:
            qs = qs.filter(catalog_id=filters.validated_data["catalog"])
        return Response(AdminProductSerializer(qs, many=True).data)

    def post(self, request):
        serializer = ProductWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        return Response(AdminProductSerializer(product).data, status=201)


class ProductItem(AdminAPIView):
    def get(self, request, product_id):
        product = get_object_or_404(
            Product.objects.select_related("catalog"), pk=product_id
        )
        return Response(AdminProductSerializer(product).data)

    @transaction.atomic
    def patch(self, request, product_id):
        product = get_object_or_404(Product.objects.select_for_update(), pk=product_id)
        serializer = ProductWriteSerializer(product, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        return Response(AdminProductSerializer(product).data)

    @transaction.atomic
    def delete(self, request, product_id):
        product = get_object_or_404(Product.objects.select_for_update(), pk=product_id)
        if OrderItem.objects.filter(
            product=product, order__stock_reserved=True
        ).exists():
            return Response(
                {
                    "detail": "Товар зарезервирован в заказе. Снимите его с публикации вместо удаления."
                },
                status=409,
            )
        for photo in product.images.all():
            _delete_file_after_commit(photo)
        product.delete()
        return Response(status=204)


class ProductImages(AdminAPIView):
    def post(self, request, product_id):
        serializer = UploadImageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            product = get_object_or_404(
                Product.objects.select_for_update(), pk=product_id
            )
            cover = _select_cover(product_id)
            image = ProductImage.objects.create(
                product=product,
                img=serializer.validated_data["image"],
                is_primary=cover is None,
            )
        return Response(ImageInfoSerializer(image).data, status=201)


class ProductImageItem(AdminAPIView):
    def patch(self, request, product_id, image_id):
        with transaction.atomic():
            get_object_or_404(Product.objects.select_for_update(), pk=product_id)
            image = get_object_or_404(
                ProductImage.gallery(), pk=image_id, product_id=product_id
            )
            if (
                not isinstance(request.data, Mapping)
                or request.data.get("is_primary") is not True
            ):
                return Response(
                    {"is_primary": ["Передайте true для выбора обложки."]}, status=400
                )
            _select_cover(product_id, image)
        return Response(ImageInfoSerializer(image).data)

    def delete(self, request, product_id, image_id):
        with transaction.atomic():
            get_object_or_404(Product.objects.select_for_update(), pk=product_id)
            image = get_object_or_404(ProductImage, pk=image_id, product_id=product_id)
            _delete_file_after_commit(image)
            image.delete()
            _select_cover(product_id)
        return Response(status=204)
