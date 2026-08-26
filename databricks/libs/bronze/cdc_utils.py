from __future__ import annotations

import re
from typing import Dict, Optional

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


def sanitize_column_name(column_name: str) -> str:
    """Normaliza un nombre de columna para que sea válido en Delta/SQL."""
    if column_name is None:
        return "column"

    candidate = str(column_name).strip()
    candidate = re.sub(r"[^A-Za-z0-9_]+", "_", candidate)
    candidate = re.sub(r"_+", "_", candidate).strip("_")

    if not candidate:
        candidate = "column"
    if candidate[0].isdigit():
        candidate = f"col_{candidate}"

    return candidate


def sanitize_dataframe_columns(df: DataFrame) -> DataFrame:
    """Renombra columnas para evitar caracteres inválidos en Delta."""
    renamed_columns = {}
    seen = set()

    for original_name in df.columns:
        safe_name = sanitize_column_name(original_name)
        final_name = safe_name
        index = 2
        while final_name in seen:
            final_name = f"{safe_name}_{index}"
            index += 1
        seen.add(final_name)
        renamed_columns[original_name] = final_name

    if renamed_columns:
        for original_name, safe_name in renamed_columns.items():
            if original_name != safe_name:
                df = df.withColumnRenamed(original_name, safe_name)

    return df


def ensure_catalog_and_schema(
    spark: SparkSession,
    catalog_name: str = "main",
    schema_name: str = "bronze"
) -> str:
    """Valida que el catálogo y schema existan. No crea nada."""

    catalogs = {
        row.catalog
        for row in spark.sql("SHOW CATALOGS").collect()
    }

    if catalog_name not in catalogs:
        print(f"Create manually: catalog '{catalog_name}'")
        return f"{catalog_name}.{schema_name}"

    schemas = {
        row.databaseName
        for row in spark.sql(
            f"SHOW SCHEMAS IN `{catalog_name}`"
        ).collect()
    }

    if schema_name not in schemas:
        print(f"Create manually: schema '{catalog_name}.{schema_name}'")

    return f"{catalog_name}.{schema_name}"


def read_raw_source(
    spark: SparkSession,
    file_path: str,
    file_format: str = "csv",
    header: bool = True,
    delimiter: str = ",",
    infer_schema: bool = False,
    has_header: Optional[bool] = None,
) -> DataFrame:
    """Lee un archivo raw de landing.

    Nota:
    - Si la ruta es un directorio o pattern de archivos, se puede usar Auto Loader.
    - Para `Workspace`/`/dbfs` se usa lectura Spark estándar.
    """
    if has_header is not None:
        header = has_header

    if file_format.lower() == "csv":
        df = (
            spark.read.format("csv")
            .option("header", str(header).lower())
            .option("delimiter", delimiter)
            .option("inferSchema", str(infer_schema).lower())
            .option("multiLine", "true")
            .option("escape", '"')
            .load(file_path)
        )
        return df

    if file_format.lower() in {"parquet", "delta"}:
        return spark.read.format(file_format).load(file_path)

    raise ValueError(f"Formato no soportado: {file_format}")


def read_raw_source_autoloader(
    spark: SparkSession,
    source_path: str,
    table_name: str,
    file_format: str = "csv",
    header: bool = True,
    delimiter: str = ",",
    checkpoint_path: str = "/tmp/checkpoint",
    schema_location: Optional[str] = None,
) -> DataFrame:
    """Lector genérico con Auto Loader para paths de directorio o patrón."""
    stream_reader = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", file_format.lower())
        .option("cloudFiles.schemaLocation", schema_location or f"{checkpoint_path}/schema/{table_name}")
        .option("header", str(header).lower())
        .option("delimiter", delimiter)
    )

    if file_format.lower() == "csv":
        stream_reader = stream_reader.option("multiLine", "true")

    return stream_reader.load(source_path)


def list_csv_files_in_folder(spark: SparkSession, folder_path: str) -> list:
    """Lista los archivos .csv de una carpeta usando el DataFrameReader (compatible con shared clusters)."""
    pattern = folder_path.rstrip("/") + "/*.csv"
    try:
        paths_df = spark.read.format("binaryFile").load(pattern)
    except Exception as exc:
        raise ValueError(f"No se pudo listar la carpeta: {folder_path}") from exc

    return sorted(row["path"] for row in paths_df.select("path").collect())


def merge_csv_folder_to_dataframe(
    spark: SparkSession,
    folder_path: str,
    delimiter: str = ",",
    header: bool = True,
) -> DataFrame:
    """UDF: lee todos los .csv de una carpeta y los une en un único DataFrame.

    Los esquemas pueden variar entre archivos; se combinan por nombre de columna,
    completando con nulos las columnas que no existan en algún archivo.
    """
    csv_files = list_csv_files_in_folder(spark, folder_path)
    if not csv_files:
        raise ValueError(f"No se encontraron archivos CSV en {folder_path}")

    dataframes = []
    for file_path in csv_files:
        file_name = re.search(r"([^/\\]+)$", file_path.rstrip("/\\"))
        dataframes.append(
            read_raw_source(
            spark=spark,
            file_path=file_path,
            file_format="csv",
            header=header,
            delimiter=delimiter,
            infer_schema=False,
            ).withColumn(
                "_source_file_name",
                F.lit(file_name.group(1) if file_name else file_path),
            )
        )

    merged_df = dataframes[0]
    for df in dataframes[1:]:
        merged_df = merged_df.unionByName(df, allowMissingColumns=True)

    return merged_df


# Registro de UDFs disponibles para el notebook genérico.
# Cada UDF recibe (spark, folder_path, delimiter, header) y retorna un DataFrame.
UDF_REGISTRY = {
    "merge_csv_folder": merge_csv_folder_to_dataframe,
}


def get_udf(udf_name: Optional[str]):
    """Retorna la función UDF registrada bajo `udf_name`, o None si no aplica."""
    if not udf_name:
        return None
    if udf_name not in UDF_REGISTRY:
        raise ValueError(f"UDF no reconocida: {udf_name}. Disponibles: {list(UDF_REGISTRY)}")
    return UDF_REGISTRY[udf_name]


def normalize_columns_to_string(df: DataFrame) -> DataFrame:
    """Convierte todas las columnas a string para Bronze y limpia nombres inválidos para Delta."""
    df = sanitize_dataframe_columns(df)
    for column_name in df.columns:
        df = df.withColumn(column_name, F.col(column_name).cast("string"))
    return df


def add_ingestion_metadata(df: DataFrame, source_path: str) -> DataFrame:
    """Añade metadatos de ingestión y conserva el archivo de origen."""
    source_file_name = re.search(r"([^/\\]+)$", source_path.rstrip("/\\"))
    fallback_file_name = source_file_name.group(1) if source_file_name else source_path

    if "_source_file_name" in df.columns:
        source_file_column = F.when(
            F.col("_source_file_name").isNotNull()
            & (F.col("_source_file_name") != ""),
            F.col("_source_file_name"),
        ).otherwise(F.lit(fallback_file_name))
    else:
        source_file_column = F.lit(fallback_file_name)

    return (
        df.withColumn("_ingested_at", F.current_timestamp())
        .withColumn("_source_path", F.lit(source_path))
        .withColumn("_source_file_name", source_file_column)
    )


def write_delta_table(
    df: DataFrame,
    table_full_name: str,
    load_mode: str = "full",
    description: str = "",
    column_descriptions: Optional[Dict[str, str]] = None,
    enable_cdf: bool = True,
) -> None:
    """Escritura Delta con soporte para full o incremental.

    full -> overwrite
    incremental -> append
    """
    mode = "overwrite" if load_mode.lower() == "full" else "append"

    sanitized_df = sanitize_dataframe_columns(df)
    writer = (
        sanitized_df.write.format("delta")
        .mode(mode)
        .option("mergeSchema", "true")
        .option("overwriteSchema", "true")
    )

    if enable_cdf:
        writer = writer.option("delta.enableChangeDataFeed", "true")

    writer.saveAsTable(table_full_name)

    if description:
        from .metadata_utils import apply_table_and_column_metadata

        safe_column_descriptions = {
            sanitize_column_name(key): value
            for key, value in (column_descriptions or {}).items()
        }

        apply_table_and_column_metadata(
            spark=df.sparkSession,
            table_name=table_full_name,
            table_description=description,
            column_descriptions=safe_column_descriptions,
        )
