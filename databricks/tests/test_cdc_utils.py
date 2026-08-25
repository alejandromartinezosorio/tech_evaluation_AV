from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pyspark.sql import SparkSession

from databricks.libs.bronze.cdc_utils import normalize_columns_to_string, sanitize_column_name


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
