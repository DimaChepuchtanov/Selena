from enum import Enum


class Schema(Enum):
    CATALOG = "catalog"
    IDENTITY = "identity"


def get_schema(schema: Schema, table: str) -> str:
    return f'"{schema.value}"."{table}"'
