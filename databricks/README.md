# Estructura recomendada para Databricks

Esta estructura está preparada para un flujo de landing a Bronze donde cada archivo raw se convierte en una tabla Delta de tipo `string` sin transformaciones de negocio.

## Ruta de trabajo en Databricks

- Landing raw: `/Workspace/Shared/Landing/COVID19/2026/08/25/Input`
- Output / landing processed: `/Workspace/Shared/Landing/COVID19/2026/08/25/Output`
- Repositorio Databricks: `/Workspace/Shared/Databricks/COVID19`

## Estructura sugerida

```text
/Workspace/Shared/Databricks/COVID19/
├── notebooks/
│   ├── 01_landing_to_brz_generic.py
│   └── 02_landing_to_brz_example.py
├── libs/
│   └── bronze/
│       ├── __init__.py
│       ├── cdc_utils.py
│       └── metadata_utils.py
└── README.md
```

## Objetivo

- Leer archivos CSV desde landing.
- Normalizar todas las columnas a `string`.
- Guardar cada archivo como tabla Bronze independiente.
- Mantener soporte para carga full e incremental.
- Habilitar Change Data Feed (CDF) para auditoría y CDC.
- Registrar descripción de tabla y columnas para catálogo.

## Convención de nomenclatura

- Catalogo: `main`
- Schema: `bronze`
- Tabla: `bronze_<nombre_archivo_o_tabla>`

Ejemplo:

```text
main.bronze.bronze_total_cases
```

## Parámetros del notebook principal

- `landing_file_path`: ruta del archivo a ingerir
- `table_name`: nombre lógico de la tabla final
- `catalog_name`: catálogo de destino (por defecto `main`)
- `schema_name`: schema de destino (por defecto `bronze`)
- `table_description`: descripción de la tabla
- `column_descriptions`: JSON con descripción por columna
- `load_mode`: `full` o `incremental`
- `checkpoint_path`: ruta de checkpoint para autoloader o control de streaming
- `source_system`: sistema origen

## Reglas del diseño

1. No se usa RDD.
2. Todas las columnas se mantienen como `string` en Bronze.
3. No se aplican transformaciones de negocio ni agregaciones.
4. Los metadatos de tabla y columnas quedan en el catálogo.
5. Se soporta carga full y incremental con CDC.
6. La lectura usa `spark.read` con fallback a Auto Loader cuando el origen es compatible con archivos multiparte.
