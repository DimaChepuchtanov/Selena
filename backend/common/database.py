from enum import Enum


class Schema(Enum):
    CATALOG = "product"
    IDENTITY = "identity"


def get_schema(schema: Schema, table: str) -> str:
    """Возвращает имя таблицы с явной схемой PostgreSQL для Django ORM."""
    return f'"{schema.value}"."{table}"'
