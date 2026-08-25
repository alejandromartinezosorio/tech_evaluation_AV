# Databricks notebook source
# MAGIC %md
# MAGIC # Landing -> Bronze (genérico)
# MAGIC # Este notebook recibe una ruta de archivo raw, el nombre de tabla y la descripción
# MAGIC # para cargarlo en la capa Bronze manteniendo todas las columnas como string.

# IMPORTS
import sys
from pyspark.sql import functions as F

LIBS_PATH = "/Workspace/Shared/Scafolding/libs"
for candidate in [LIBS_PATH, "/Workspace/Shared/Scafolding"]:
    if candidate and candidate not in sys.path:
        sys.path.insert(0, candidate)

try:
    from bronze.cdc_utils import (
        add_ingestion_metadata,
        ensure_catalog_and_schema,
        normalize_columns_to_string,
        read_raw_source,
        write_delta_table,
    )
    from bronze.metadata_utils import parse_column_descriptions
except Exception:
    try:
        from cdc_utils import (
            add_ingestion_metadata,
            ensure_catalog_and_schema,
            normalize_columns_to_string,
            read_raw_source,
            write_delta_table,
        )
        from metadata_utils import parse_column_descriptions
    except Exception as exc:
        raise ImportError(
            "No se pudieron importar las utilidades desde /Workspace/Shared/Scafolding/libs."
        ) from exc

# PARAMETROS
try:
    dbutils.widgets.text("landing_file_path", "")
    dbutils.widgets.text("table_name", "")
    dbutils.widgets.text("catalog_name", "main")
    dbutils.widgets.text("schema_name", "bronze")
    dbutils.widgets.text("table_description", "Bronze raw table")
    dbutils.widgets.text("column_descriptions", "{}")
    dbutils.widgets.text("load_mode", "full")
    dbutils.widgets.text("checkpoint_path", "/tmp/checkpoint")
    dbutils.widgets.text("source_system", "COVID19")
    dbutils.widgets.text("file_format", "csv")
    dbutils.widgets.text("delimiter", ",")
    dbutils.widgets.text("header", "true")
except Exception:
    pass

landing_file_path = dbutils.widgets.get("landing_file_path") if "dbutils" in globals() else ""
table_name = dbutils.widgets.get("table_name") if "dbutils" in globals() else ""
catalog_name = dbutils.widgets.get("catalog_name") if "dbutils" in globals() else "main"
schema_name = dbutils.widgets.get("schema_name") if "dbutils" in globals() else "bronze"
table_description = dbutils.widgets.get("table_description") if "dbutils" in globals() else "Bronze raw table"
column_descriptions_raw = dbutils.widgets.get("column_descriptions") if "dbutils" in globals() else "{}"
load_mode = dbutils.widgets.get("load_mode") if "dbutils" in globals() else "full"
checkpoint_path = dbutils.widgets.get("checkpoint_path") if "dbutils" in globals() else "/tmp/checkpoint"
source_system = dbutils.widgets.get("source_system") if "dbutils" in globals() else "COVID19"
file_format = dbutils.widgets.get("file_format") if "dbutils" in globals() else "csv"
delimiter = dbutils.widgets.get("delimiter") if "dbutils" in globals() else ","
header = (dbutils.widgets.get("header") if "dbutils" in globals() else "true").lower() == "true"

if not landing_file_path and "LANDING_FILE_PATH" in globals():
    landing_file_path = LANDING_FILE_PATH
if not table_name and "TABLE_NAME" in globals():
    table_name = TABLE_NAME

if not landing_file_path:
    raise ValueError("Es obligatorio indicar landing_file_path")

if not table_name:
    raise ValueError("Es obligatorio indicar table_name")

# EJECUCION
schema_name_fq = ensure_catalog_and_schema(spark, catalog_name, schema_name)
full_table_name = f"`{catalog_name}`.`{schema_name}`.`{table_name}`"
column_descriptions = parse_column_descriptions(column_descriptions_raw)

raw_df = read_raw_source(
    spark=spark,
    file_path=landing_file_path,
    file_format=file_format,
    header=header,
    delimiter=delimiter,
    infer_schema=False,
)

bronze_df = normalize_columns_to_string(raw_df)
bronze_df = add_ingestion_metadata(bronze_df, landing_file_path)

if source_system:
    bronze_df = bronze_df.withColumn("_source_system", F.lit(source_system))

write_delta_table(
    df=bronze_df,
    table_full_name=full_table_name,
    load_mode=load_mode,
    description=table_description,
    column_descriptions=column_descriptions,
    enable_cdf=True,
)

print(f"Bronze table created: {full_table_name}")
