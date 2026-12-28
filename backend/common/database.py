from enum import Enum


class Schema(Enum):
    CATALOG = "catalog"


def get_schema(schema: Schema, table: str) -> str:
    return f'"{schema.value}"."{table}"'
