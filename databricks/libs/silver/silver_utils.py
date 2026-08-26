from __future__ import annotations

import json
from typing import Dict, Optional

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


_ALLOWED_TYPES = {
    "date",
    "timestamp",
    "boolean",
    "byte",
    "short",
    "int",
    "integer",
    "long",
    "bigint",
    "float",
    "double",
    "decimal",
}

_AUDIT_STRING_COLUMNS = {"source_path", "source_file_name", "source_system"}


def _parse_json_object(value: str, parameter_name: str) -> Dict[str, str]:
    try:
        parsed = json.loads(value or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"{parameter_name} debe ser un JSON válido") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{parameter_name} debe ser un objeto JSON")
    return {str(key): str(item) for key, item in parsed.items()}


def _table_name(catalog_name: str, schema_name: str, table_name: str) -> str:
    return ".".join(
        f"`{part.replace('`', '``')}`"
        for part in (catalog_name, schema_name, table_name)
    )


def read_bronze_table(
    spark: SparkSession,
    catalog_name: str,
    schema_name: str,
    table_name: str,
    use_cdf: bool = False,
    starting_version: Optional[int] = None,
    ending_version: Optional[int] = None,
) -> DataFrame:
    """Lee una tabla Bronze completa o sus cambios mediante Delta CDF."""
    if use_cdf and starting_version is None:
        raise ValueError("starting_version es obligatorio cuando use_cdf=true")

    reader = spark.read.format("delta")
    if use_cdf:
        reader = reader.option("readChangeFeed", "true").option(
            "startingVersion", str(starting_version)
        )
        if ending_version is not None:
            reader = reader.option("endingVersion", str(ending_version))

    return reader.table(_table_name(catalog_name, schema_name, table_name))


def cast_columns_from_json(df: DataFrame, column_types_json: str) -> DataFrame:
    """Aplica los tipos indicados en un JSON; las columnas omitidas quedan string."""
    column_types = _parse_json_object(column_types_json, "column_types")

    missing_columns = sorted(set(column_types) - set(df.columns))
    if missing_columns:
        raise ValueError(f"Columnas no encontradas en Bronze: {missing_columns}")

    for column_name, data_type in column_types.items():
        normalized_type = str(data_type).strip().lower()
        if normalized_type not in _ALLOWED_TYPES:
            raise ValueError(
                f"Tipo no soportado para {column_name}: {data_type}. "
                f"Tipos permitidos: {sorted(_ALLOWED_TYPES)}"
            )
        df = df.withColumn(column_name, F.col(column_name).cast(normalized_type))

    return df


def infer_column_types(df: DataFrame) -> Dict[str, str]:
    """Infiere tipos seguros para columnas Bronze almacenadas como string."""
    type_checks = []
    for column_name in df.columns:
        if column_name in _AUDIT_STRING_COLUMNS:
            continue
        value = F.trim(F.col(column_name).cast("string"))
        non_empty = value.isNotNull() & (value != "")
        type_checks.extend(
            [
                F.sum(F.when(non_empty, 1).otherwise(0)).alias(f"{column_name}__count"),
                F.sum(
                    F.when(~non_empty, 0)
                    .when(value.rlike(r"^[-+]?\d+$"), 0)
                    .otherwise(1)
                ).alias(f"{column_name}__not_int"),
                F.sum(
                    F.when(~non_empty, 0)
                    .when(value.rlike(r"^[-+]?(\d+\.\d+|\d+\.?\d*)$"), 0)
                    .otherwise(1)
                ).alias(f"{column_name}__not_double"),
                F.sum(
                    F.when(~non_empty, 0)
                    .when(value.rlike(r"^\d{4}-\d{2}-\d{2}$"), 0)
                    .otherwise(1)
                ).alias(f"{column_name}__not_date"),
                F.sum(
                    F.when(~non_empty, 0)
                    .when(value.rlike(r"^\d{4}-\d{2}-\d{2}T.*$"), 0)
                    .otherwise(1)
                ).alias(f"{column_name}__not_timestamp"),
                F.sum(
                    F.when(~non_empty, 0)
                    .when(value.rlike(r"^(?i:true|false)$"), 0)
                    .otherwise(1)
                ).alias(f"{column_name}__not_boolean"),
            ]
        )

    if not type_checks:
        return {}

    profile = df.agg(*type_checks).first().asDict()
    inferred = {}
    for column_name in df.columns:
        if column_name in _AUDIT_STRING_COLUMNS:
            continue
        count = profile.get(f"{column_name}__count") or 0
        if not count:
            continue
        if profile[f"{column_name}__not_timestamp"] == 0:
            inferred[column_name] = "timestamp"
        elif profile[f"{column_name}__not_date"] == 0:
            inferred[column_name] = "date"
        elif profile[f"{column_name}__not_boolean"] == 0:
            inferred[column_name] = "boolean"
        elif profile[f"{column_name}__not_int"] == 0:
            inferred[column_name] = "bigint"
        elif profile[f"{column_name}__not_double"] == 0:
            inferred[column_name] = "double"
    return inferred


def cast_columns(
    df: DataFrame,
    infer_types: bool = False,
    column_types_json: str = "{}",
) -> DataFrame:
    """Infiere tipos y aplica overrides explícitos de column_types."""
    explicit_types = _parse_json_object(column_types_json, "column_types")
    inferred_types = infer_column_types(df) if infer_types else {}
    merged_types = {**inferred_types, **explicit_types}
    return cast_columns_from_json(df, json.dumps(merged_types))


def apply_quality_rules(
    df: DataFrame,
    dedup_columns_json: str = "[]",
    required_columns_json: str = "[]",
    quality_action: str = "drop",
) -> DataFrame:
    """Marca calidad, elimina duplicados y gestiona registros inválidos."""
    try:
        dedup_columns = json.loads(dedup_columns_json or "[]")
        required_columns = json.loads(required_columns_json or "[]")
    except json.JSONDecodeError as exc:
        raise ValueError("dedup_columns y required_columns deben ser JSON válido") from exc

    if not isinstance(dedup_columns, list) or not isinstance(required_columns, list):
        raise ValueError("dedup_columns y required_columns deben ser listas JSON")
    unknown_columns = (set(dedup_columns) | set(required_columns)) - set(df.columns)
    if unknown_columns:
        raise ValueError(f"Columnas de calidad no encontradas: {sorted(unknown_columns)}")
    if quality_action not in {"drop", "keep"}:
        raise ValueError("quality_action debe ser drop o keep")

    quality_error = F.lit("")
    for column_name in required_columns:
        invalid = F.col(column_name).isNull() | (F.trim(F.col(column_name).cast("string")) == "")
        quality_error = F.when(invalid, F.concat_ws(";", quality_error, F.lit(f"{column_name}:required"))).otherwise(quality_error)

    result = (
        df.withColumn("_dq_error_reason", F.regexp_replace(quality_error, r"^;", ""))
        .withColumn("_dq_is_valid", F.col("_dq_error_reason") == "")
    )
    result = result.dropDuplicates(dedup_columns or None)
    if quality_action == "drop":
        result = result.filter(F.col("_dq_is_valid"))
    return result


def write_silver_table(
    df: DataFrame,
    catalog_name: str,
    schema_name: str,
    table_name: str,
    load_mode: str = "full",
    enable_cdf: bool = True,
) -> None:
    """Escribe Silver en Delta como overwrite (full) o append (incremental/CDF)."""
    mode = "overwrite" if load_mode.lower() == "full" else "append"
    writer = (
        df.write.format("delta")
        .mode(mode)
        .option("mergeSchema", "true")
        .option("overwriteSchema", "true")
    )
    if enable_cdf:
        writer = writer.option("delta.enableChangeDataFeed", "true")
    writer.saveAsTable(_table_name(catalog_name, schema_name, table_name))
