"""Входные данные и ответы панели управления каталогом."""

from typing import TYPE_CHECKING, Any, ClassVar

from django.db import IntegrityError, transaction
from django.db.models import Sum, Value
from django.db.models.functions import Lower
from rest_framework import serializers

from catalog.models import Catalog, Product, ProductImage
from orders.models import OrderItem

if TYPE_CHECKING:
    # DRF объявляет базовый Meta только в файлах типов.
    class _SerializerMeta(serializers.ModelSerializer.Meta):
        model: ClassVar[type[Any]]
else:
    _SerializerMeta = object

MAX_PRODUCT_INTEGER = 2**31 - 1
MAX_IMAGE_BYTES = 10 * 1024 * 1024
IMAGE_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
DUPLICATE_NAME = "Карточка с таким названием уже существует."


class CatalogSerializer(serializers.ModelSerializer[Catalog]):
    product_count = serializers.IntegerField(read_only=True)

    class Meta(_SerializerMeta):
        model = Catalog
        fields = ("id", "name", "code", "product_count")


class ProductFilterSerializer(serializers.Serializer):
    catalog = serializers.IntegerField(min_value=1, max_value=2**63 - 1, required=False)


class CharacteristicSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    value = serializers.CharField(max_length=300)

    def validate(self, attrs):
        # PATCH заменяет список целиком, поэтому каждая строка должна быть полной.
        if "name" not in attrs or "value" not in attrs:
            raise serializers.ValidationError(
                "Укажите название и значение характеристики."
            )
        return attrs


class ProductWriteSerializer(serializers.Serializer[Product]):
    name = serializers.CharField(max_length=200)
    describe = serializers.CharField(allow_blank=True, required=False, default="")
    characteristics = serializers.ListSerializer(
        child=CharacteristicSerializer(), required=False, max_length=30
    )
    price = serializers.IntegerField(min_value=0, max_value=MAX_PRODUCT_INTEGER)
    stock = serializers.IntegerField(min_value=0, max_value=MAX_PRODUCT_INTEGER)
    weight_g = serializers.IntegerField(min_value=0, max_value=30000, required=False)
    length_cm = serializers.IntegerField(min_value=0, max_value=200, required=False)
    width_cm = serializers.IntegerField(min_value=0, max_value=200, required=False)
    height_cm = serializers.IntegerField(min_value=0, max_value=200, required=False)
    catalog = serializers.PrimaryKeyRelatedField(
        queryset=Catalog.objects.all(), pk_field=serializers.IntegerField()
    )
    is_published = serializers.BooleanField(default=False, required=False)

    def validate_characteristics(self, value):
        names = [item["name"].casefold() for item in value]
        if len(names) != len(set(names)):
            raise serializers.ValidationError(
                "Названия характеристик не должны повторяться."
            )
        return value

    def validate_stock(self, value: int) -> int:
        """При отмене заказов зарезервированные единицы вернутся на склад."""
        if self.instance is not None and value > self.instance.stock:
            reserved = OrderItem.objects.filter(
                product=self.instance, order__stock_reserved=True
            ).aggregate(total=Sum("quantity", default=0))["total"]
            if value + reserved > MAX_PRODUCT_INTEGER:
                raise serializers.ValidationError(
                    "Остаток с учётом резервов слишком велик."
                )
        return value

    def validate_name(self, value: str) -> str:
        """Сравнивает названия тем же выражением, что и уникальный индекс PostgreSQL."""
        matches = Product.objects.alias(normalized_name=Lower("name")).filter(
            normalized_name=Lower(Value(value))
        )
        if self.instance is not None:
            matches = matches.exclude(pk=self.instance.pk)
        if matches.exists():
            raise serializers.ValidationError(DUPLICATE_NAME)
        return value

    def save(self, **kwargs) -> Product:
        """Возвращает ошибку имени, если параллельный запрос первым сохранил товар."""
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError as error:
            diag = getattr(error.__cause__, "diag", None)
            if (
                getattr(diag, "constraint_name", None)
                != "catalog_product_name_ci_unique"
            ):
                raise
            raise serializers.ValidationError({"name": [DUPLICATE_NAME]}) from error

    def create(self, validated_data):
        """Создаёт товар из проверенных полей редактора."""
        return Product.objects.create(**validated_data)

    def update(self, instance, validated_data):
        """Обновляет только переданные поля товара."""
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save(update_fields=list(validated_data.keys()))
        return instance


class ImageInfoSerializer(serializers.ModelSerializer[ProductImage]):
    url = serializers.SerializerMethodField()

    class Meta(_SerializerMeta):
        model = ProductImage
        fields = ("id", "url", "is_primary")

    def get_url(self, obj):
        """Возвращает адрес фотографии в настроенном хранилище."""
        return obj.img.url if obj.img else None


class AdminProductSerializer(serializers.ModelSerializer[Product]):
    catalog_name = serializers.CharField(source="catalog.name", read_only=True)
    catalog_code = serializers.CharField(source="catalog.code", read_only=True)
    images = serializers.SerializerMethodField()

    class Meta(_SerializerMeta):
        model = Product
        fields = (
            "uuid",
            "name",
            "describe",
            "price",
            "stock",
            "catalog",
            "catalog_name",
            "catalog_code",
            "is_published",
            "created_at",
            "images",
            "weight_g",
            "length_cm",
            "width_cm",
            "height_cm",
            "characteristics",
        )

    def get_images(self, obj):
        """Располагает обложку в начале уже загруженной галереи."""
        photos = sorted(
            (photo for photo in obj.images.all() if photo.img),
            key=lambda photo: (not photo.is_primary, photo.pk),
        )
        return ImageInfoSerializer(photos, many=True).data


class UploadImageSerializer(serializers.Serializer):
    image = serializers.ImageField()

    def validate_image(self, file):
        """Проверяет размер и выбирает расширение по формату, определённому Pillow."""
        if file.size > MAX_IMAGE_BYTES:
            raise serializers.ValidationError(
                "Максимальный размер изображения — 10 МБ."
            )
        extension = IMAGE_EXTENSIONS.get(file.image.format)
        if not extension:
            raise serializers.ValidationError("Допустимы только JPG, PNG и WebP.")
        file.name = f"image.{extension}"
        return file
