# Modelo estrella COVID-19 para analítica operacional

## 1. Objetivo y límites

Este modelo convierte las 16 tablas Silver exportadas en un modelo dimensional Kimball para analizar riesgo sanitario por país o territorio, fecha y fuente.

La información disponible permite apoyar decisiones de una aerolínea como Avianca sobre:

- priorización de destinos según casos, muertes, pruebas y vacunación;
- seguimiento de tendencias y cambios semanales;
- comparación de capacidad diagnóstica y positividad;
- monitoreo de cobertura y velocidad de vacunación;
- trazabilidad de las fuentes usadas para una decisión.

No existen datos de vuelos, aeropuertos, rutas, pasajeros, restricciones oficiales ni demanda. Por tanto, el modelo no afirma explicar ocupación o cierres de rutas. Esos datos podrían incorporarse después mediante una dimensión de aeropuerto/ruta y un hecho operacional separado.

## 2. Evidencia de los datos Silver

La carpeta `slv_exported_data/slv_exported_data` contiene 16 tablas:

| Dominio | Tablas Silver | Grano observado |
|---|---|---|
| Epidemiología | `new_cases_per_million`, `new_deaths`, `new_deaths_per_million`, `total_cases`, `total_cases_per_million`, `total_deaths`, `total_deaths_per_million`, `weekly_cases`, `weekly_cases_per_million`, `weekly_deaths`, `weekly_deaths_per_million` | Fecha en filas y ubicaciones en columnas; debe despivotarse. |
| Testing | `covid-testing-all-observations` | Entidad/ISO + fecha; `Entity` contiene el tipo de medición. |
| Testing | `covid-testing-latest-data-source-details` | Última observación por entidad y metadatos descriptivos. |
| Vacunación | `locations` | Una fila por ubicación, con catálogo de vacunas y fecha de última observación. |
| Vacunación | `vaccinations-by-manufacturer` | Ubicación + fecha + vacuna/fabricante. |
| Vacunación | `vaccines_country_data` | Ubicación + fecha + lista de vacunas reportadas. |

Los metadatos `ingested_at`, `source_path`, `source_file_name` y `source_system` se conservan para auditoría, pero no forman parte de la clave de negocio.

## 3. Preguntas de negocio

### Riesgo de destinos

1. ¿Qué países atendidos por Avianca tienen mayor incidencia de casos o muertes por millón durante una semana?
2. ¿Qué destinos muestran una tendencia creciente durante dos o más semanas?
3. ¿Qué países tienen simultáneamente alta positividad y baja capacidad de pruebas?
4. ¿Qué destinos alcanzan hitos de vacunación antes o después del resto de la red?
5. ¿Cuál es la brecha entre personas vacunadas y completamente vacunadas por destino?
6. ¿Qué países presentan revisiones negativas o reinicios en acumulados que requieren validación antes de una decisión?
7. ¿Qué fuentes y fechas de extracción respaldan cada indicador publicado?

Estas preguntas pueden combinarse con datos futuros de rutas, aeropuertos, pasajeros y restricciones sin cambiar las dimensiones conformadas de fecha, ubicación, métrica y fuente.

## 4. Arquitectura dimensional

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_EPIDEMIOLOGY : date_key
    DIM_LOCATION ||--o{ FACT_EPIDEMIOLOGY : location_key
    DIM_METRIC ||--o{ FACT_EPIDEMIOLOGY : metric_key
    DIM_SOURCE ||--o{ FACT_EPIDEMIOLOGY : source_key

    DIM_DATE ||--o{ FACT_TESTING : date_key
    DIM_LOCATION ||--o{ FACT_TESTING : location_key
    DIM_TESTING_ENTITY ||--o{ FACT_TESTING : testing_entity_key
    DIM_METRIC ||--o{ FACT_TESTING : metric_key
    DIM_SOURCE ||--o{ FACT_TESTING : source_key

    DIM_DATE ||--o{ FACT_VACCINATION : date_key
    DIM_LOCATION ||--o{ FACT_VACCINATION : location_key
    DIM_VACCINE ||--o{ FACT_VACCINATION : vaccine_key
    DIM_SOURCE ||--o{ FACT_VACCINATION : source_key

    DIM_DATE ||--o{ FACT_RESULTSET : date_key
    DIM_LOCATION ||--o{ FACT_RESULTSET : location_key
    DIM_SOURCE ||--o{ FACT_RESULTSET : source_key
```

`FACT_EPIDEMIOLOGY` representa las 11 tablas epidemiológicas en formato largo. `FACT_TESTING` representa la historia y el snapshot de testing. `FACT_VACCINATION` representa ambas fuentes de vacunación. `FACT_RESULTSET` es un hecho de consumo derivado, no una copia adicional de los hechos fuente.

Todas las tablas de hechos tienen claves foráneas hacia dimensiones. Todas las dimensiones tienen al menos un hecho relacionado; no se crean dimensiones aisladas.

## 5. Dimensiones conformadas

### 5.1 `dim_date`

**Grano:** una fila por fecha calendario. **Clave:** `date_key` con formato `YYYYMMDD`.

Columnas principales: `date_key`, `calendar_date`, `year`, `quarter`, `month`, `week_of_year`, `day_of_week`, `is_month_end`.

Se relaciona con los cuatro hechos.

### 5.2 `dim_location`

**Grano:** una ubicación canónica. **Clave:** `location_key`.

Columnas principales: `iso_code`, `location_name`, `source_location_name`, `location_type`, `continent_name`, `is_aggregate`, `valid_from`, `valid_to`, `is_current`.

`location_type` distingue `country`, `territory`, `region` y `world`. `World`, `Africa`, `Europe` y otros agregados no deben sumarse junto con sus países.

La dimensión se conforma con las columnas geográficas JHU, `ISO_code` y `Entity` de testing, y `location`/`iso_code` de vacunas y `locations`. Se relaciona con los cuatro hechos.

### 5.3 `dim_metric`

**Grano:** una definición de métrica. **Clave:** `metric_key`.

Columnas: `metric_code`, `metric_name`, `domain`, `unit`, `periodicity`, `is_cumulative`, `aggregation_rule`, `definition`.

Ejemplos:

| Métrica | Dominio | Unidad | Regla |
|---|---|---|---|
| `total_cases` | epidemiology | count | last_value/max |
| `new_deaths` | epidemiology | count | sum |
| `weekly_cases_per_million` | epidemiology | per_million | sum |
| `cumulative_total` | testing | count | last_value/max |
| `short_term_positive_rate` | testing | rate | average |
| `total_vaccinations` | vaccination | count | last_value/max |

Se relaciona con `FACT_EPIDEMIOLOGY` y `FACT_TESTING`.

### 5.4 `dim_vaccine`

**Grano:** una vacuna o valor combinado reportado. **Clave:** `vaccine_key`.

Columnas: `vaccine_name`, `source_vaccine_value`, `manufacturer_name`, `is_combined_value`, `normalization_status`.

Los textos como `Pfizer/BioNTech, Sinovac` no se duplican en dos filas si el total no está desagregado. Se conserva una categoría combinada para evitar inflar las dosis. Se relaciona con `FACT_VACCINATION`.

### 5.5 `dim_testing_entity`

**Grano:** tipo de entidad de testing reportada. **Clave:** `testing_entity_key`.

Columnas: `entity_type_code`, `entity_type_name`, `source_entity_pattern`.

Ejemplos: `tests_performed`, `people_tested`, `unknown`. Esta dimensión es necesaria porque `Entity` contiene tanto el país como la semántica de la medición. Se relaciona con `FACT_TESTING`.

### 5.6 `dim_source`

**Grano:** fuente y contexto de extracción. **Clave:** `source_key`.

Columnas: `source_system`, `source_name`, `source_url`, `source_file`, `source_path`, `extraction_datetime`, `source_notes`.

Se relaciona con los cuatro hechos y permite responder qué fuente respalda cada cifra.

## 6. Hechos

### 6.1 `fact_epidemiology`

**Grano:** una fila por `location_key` + `date_key` + `metric_key` + `source_key`.

Columnas: `fact_epidemiology_key`, claves foráneas, `metric_value`, `load_datetime`, `data_quality_status`.

Las 11 tablas anchas JHU se despivotan. La tabla de origen se identifica en `dim_metric` y `dim_source`. Las columnas de ubicación pasan a ser filas; por ejemplo, `new_deaths` para Colombia en una fecha se convierte en una observación con una métrica y una ubicación.

No se suman acumulados (`total_*`) a través del tiempo. Las métricas por millón no se mezclan con conteos absolutos.

### 6.2 `fact_testing`

**Grano:** `location_key` + `date_key` + `testing_entity_key` + `metric_key` + `source_key`.

Se alimenta de `covid-testing-all-observations`. `covid-testing-latest-data-source-details` se carga como snapshot de control, conservando `Number_of_observations`, URLs y descripciones.

Medidas: acumulado, cambio diario, cambio suavizado, valores por mil, `positive_rate` y `tests_per_case`.

Los cambios negativos en acumulados se marcan como revisión; no se eliminan automáticamente.

### 6.3 `fact_vaccination`

**Grano:** `location_key` + `date_key` + `vaccine_key` + `source_key`.

Se alimenta de `vaccinations-by-manufacturer` y `vaccines_country_data`. Una columna `vaccination_source_type` distingue fabricante frente a reporte país. No se mezclan ambos datasets sin una regla de precedencia.

Medidas: `total_vaccinations`, `people_vaccinated`, `people_fully_vaccinated`, `new_vaccinations` derivado mediante `lag` ordenado, y `dose_completion_gap`.

Las coberturas porcentuales requieren población de referencia confiable. Como esa población no está en las tablas entregadas, se dejan nulas hasta incorporar una fuente demográfica validada.

### 6.4 `fact_resultset`

**Grano:** una fila por `location_key` + `date_key`.

Es una tabla de consumo derivada de los tres hechos anteriores. No debe almacenar métricas de varios fabricantes como si fueran una sola observación ni repetir casos por cada vacuna.

Contiene las variables integradas del catálogo `ResultSets.xlsx` cuando estén disponibles: casos, muertes, testing y un resumen no aditivo de vacunación. Cada métrica debe conservar `source_key` o una tabla de linaje cuando una fila combine más de una fuente.

`new_cases` no se presenta como observada porque no existe `new_cases.csv`; solo puede calcularse como diferencia auditada de `total_cases`. `new_vaccinations` también es derivada y debe marcar revisiones o reinicios.

## 7. Uso de las 16 tablas

| Tabla Silver | Uso en el modelo |
|---|---|
| 11 tablas JHU de casos/muertes | Filas de `fact_epidemiology`, con `dim_metric`, `dim_date`, `dim_location` y `dim_source`. |
| `covid-testing-all-observations` | Hecho histórico `fact_testing`. |
| `covid-testing-latest-data-source-details` | Snapshot de última observación/control en `fact_testing` y atributos de `dim_source`. |
| `locations` | Conformación de `dim_location`, catálogo de vacunas y procedencia. |
| `vaccinations-by-manufacturer` | `fact_vaccination` con detalle por vacuna/fabricante. |
| `vaccines_country_data` | `fact_vaccination` con reporte país y valores combinados preservados. |

Así todas las tablas participan en un hecho o en una dimensión; ninguna queda como staging sin propósito analítico.

## 8. Reglas Kimball y calidad

- Cada hecho declara un grano único y una clave natural verificable.
- Las claves sustitutas se usan para dimensiones; los códigos ISO y nombres originales se conservan como atributos.
- Las dimensiones conformadas se reutilizan entre hechos.
- Los valores faltantes permanecen `NULL`; no se convierten en cero.
- Se validan duplicados por la clave natural antes de publicar.
- Las fechas inválidas, claves geográficas no conformadas y tipos de entidad desconocidos se marcan para revisión.
- Los acumulados usan `last_value` o `max`, no `sum` temporal.
- Los agregados `World` y regiones se excluyen de sumas construidas desde países.
- Las vacunas combinadas no se replican por fabricante.
- Toda fila conserva archivo, ruta, sistema fuente y momento de carga.
- CDF se usa para transportar cambios; la aplicación de `insert`, `update_preimage`, `update_postimage` y `delete` debe respetar el grano natural del hecho.

## 9. Extensión futura para Avianca

Para responder preguntas de red y operación se pueden añadir, sin romper este modelo:

- `dim_airport` y `dim_route`;
- `dim_country_risk_policy` para restricciones y requisitos de entrada;
- `fact_flight_operation` con vuelo, ruta, fecha, capacidad, pasajeros y cancelaciones;
- `fact_route_risk` como snapshot calculado por ruta y fecha.

Esas tablas permitirían relacionar el riesgo sanitario de `fact_resultset` con la red real de Avianca. Con los datos actuales, la unidad geográfica correcta es país/territorio, no aeropuerto o ruta.
