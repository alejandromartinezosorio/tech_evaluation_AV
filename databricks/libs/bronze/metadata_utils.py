from __future__ import annotations

from typing import Dict, Iterable


def parse_column_descriptions(raw_value: str) -> Dict[str, str]:
    """Convierte JSON string a diccionario columna -> descripcion."""
    if not raw_value or raw_value.strip() == "":
        return {}

    import json

    try:
        payload = json.loads(raw_value)
        if isinstance(payload, dict):
            return {str(k): str(v) for k, v in payload.items()}
    except Exception:
        pass

    return {}


def _escape_sql_string(value: str) -> str:
    return str(value).replace("'", "''")


def apply_table_and_column_metadata(
    spark,
    table_name: str,
    table_description: str,
    column_descriptions: Dict[str, str],
) -> None:
    """Aplica comentario en tabla y columnas para catálogo."""
    comment_table = _escape_sql_string(table_description)
    spark.sql(f"COMMENT ON TABLE {table_name} IS '{comment_table}'")

    for column_name, description in (column_descriptions or {}).items():
        cleaned = _escape_sql_string(description)
        try:
            spark.sql(
                f"ALTER TABLE {table_name} ALTER COLUMN `{column_name}` COMMENT '{cleaned}'"
            )
        except Exception:
            # Fallback seguro para entornos con limitaciones de comentario de columnas
            try:
                spark.sql(
                    f"COMMENT ON COLUMN {table_name}.{column_name} IS '{cleaned}'"
                )
            except Exception:
                pass
