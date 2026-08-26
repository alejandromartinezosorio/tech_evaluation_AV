from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pyspark.sql import SparkSession

from databricks.libs.bronze.cdc_utils import (
    add_ingestion_metadata,
    normalize_columns_to_string,
    sanitize_column_name,
)


def test_sanitize_column_name_handles_invalid_delta_characters():
    assert sanitize_column_name("Antigua and Barbuda") == "Antigua_and_Barbuda"
    assert sanitize_column_name("Micronesia (country)") == "Micronesia_country"
    assert sanitize_column_name("Cote d'Ivoire") == "Cote_d_Ivoire"


def test_normalize_columns_to_string_sanitizes_delta_columns():
    spark = SparkSession.builder.master("local[1]").appName("cdc-utils-test").getOrCreate()
    try:
        df = spark.createDataFrame([("A", 1)], ["Antigua and Barbuda", "Cote d'Ivoire"])
        safe_df = normalize_columns_to_string(df)
        assert safe_df.columns == ["Antigua_and_Barbuda", "Cote_d_Ivoire"]
    finally:
        spark.stop()


def test_add_ingestion_metadata_works_without_metadata_column():
    spark = SparkSession.builder.master("local[1]").appName("cdc-utils-test").getOrCreate()
    try:
        df = spark.createDataFrame([("A",)], ["location"])
        enriched_df = add_ingestion_metadata(
            df,
            "/landing/vaccines/locations.csv",
        )

        row = enriched_df.select("_source_file_name", "_source_path").first()
        assert row["_source_file_name"] == "locations.csv"
        assert row["_source_path"] == "/landing/vaccines/locations.csv"
    finally:
        spark.stop()


def test_add_ingestion_metadata_uses_file_name_from_file_reader(tmp_path):
    spark = SparkSession.builder.master("local[1]").appName("cdc-utils-test").getOrCreate()
    try:
        source_file = tmp_path / "locations.csv"
        source_file.write_text("location\nA\n", encoding="utf-8")
        df = spark.read.option("header", "true").csv(str(source_file))

        enriched_df = add_ingestion_metadata(df, str(source_file))

        assert enriched_df.select("_source_file_name").first()[0] == "locations.csv"
    finally:
        spark.stop()


def test_add_ingestion_metadata_preserves_existing_file_name():
    spark = SparkSession.builder.master("local[1]").appName("cdc-utils-test").getOrCreate()
    try:
        df = spark.createDataFrame(
            [("A", "locations.csv")],
            ["location", "_source_file_name"],
        )
        enriched_df = add_ingestion_metadata(df, "/landing/vaccines")

        assert enriched_df.select("_source_file_name").first()[0] == "locations.csv"
    finally:
        spark.stop()


def test_add_ingestion_metadata_uses_file_name_for_merged_rows():
    spark = SparkSession.builder.master("local[1]").appName("cdc-utils-test").getOrCreate()
    try:
        df = spark.createDataFrame(
            [("A", "first.csv"), ("B", "second.csv")],
            ["location", "_source_file_name"],
        )

        enriched_df = add_ingestion_metadata(df, "/landing/vaccines")

        assert {
            row["_source_file_name"]
            for row in enriched_df.select("_source_file_name").collect()
        } == {"first.csv", "second.csv"}
    finally:
        spark.stop()
