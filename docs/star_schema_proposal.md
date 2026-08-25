# Propuesta de modelo estrella para `raw_files/test`

## 1. Objetivo y alcance

Este documento propone el modelo dimensional que debe construirse a partir de los archivos descritos en [data_dictionary_raw_files_test.md](data_dictionary_raw_files_test.md). El modelo integra tres dominios: casos y muertes, pruebas diagnósticas y vacunación.

La propuesta tiene dos salidas:

1. **Hecho integrado requerido:** generar `raw_files/test/Output/ResultSets.xlsx` con el conjunto de variables esperado en el archivo entregado, pero materializado como registros analíticos por ubicación y fecha.
2. **Hecho adicional de decisión:** construir un hecho de vacunación con cobertura, avance y variaciones para comparar países/territorios y apoyar priorización de acciones.

`Output/ResultSets.xlsx` actualmente contiene un catálogo de variables, no un hecho. El proceso de transformación deberá conservar ese archivo como referencia o reemplazarlo por una versión con una hoja de metadatos y una hoja de datos, según el contrato final de la prueba. Los CSV dentro de `Input` permanecen sin cambios.

## 2. Principios de diseño

- Las dimensiones usan claves sustitutas enteras (`*_key`); los identificadores de origen se conservan como atributos.
- Las fechas se convierten de texto `YYYY-MM-DD` a `date` y se relacionan con `dim_date`.
- Un valor vacío del origen se carga como `NULL`, nunca como cero.
- Casos, pruebas y vacunación se mantienen como hechos separados cuando tienen granos distintos.
- Las métricas acumuladas no se suman a través del tiempo. Las métricas diarias/semanales y sus reglas de agregación se registran en `dim_metric`.
- Países, territorios, regiones y `World` se distinguen en `dim_location` para evitar doble conteo.
- Cada fila de hecho debe conservar una referencia a la fuente y a la carga para auditoría.

## 3. Arquitectura propuesta

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_RESULTSET : fecha
    DIM_LOCATION ||--o{ FACT_RESULTSET : ubicacion
    DIM_VACCINE ||--o{ FACT_RESULTSET : vacuna_opcional
    DIM_SOURCE ||--o{ FACT_RESULTSET : fuente

    DIM_DATE ||--o{ FACT_VACCINATION_DECISION : fecha
    DIM_LOCATION ||--o{ FACT_VACCINATION_DECISION : ubicacion
    DIM_VACCINE ||--o{ FACT_VACCINATION_DECISION : vacuna
    DIM_SOURCE ||--o{ FACT_VACCINATION_DECISION : fuente

    DIM_DATE ||--o{ FACT_EPIDEMIOLOGY : fecha
    DIM_LOCATION ||--o{ FACT_EPIDEMIOLOGY : ubicacion
    DIM_METRIC ||--o{ FACT_EPIDEMIOLOGY : metrica
    DIM_SOURCE ||--o{ FACT_EPIDEMIOLOGY : fuente

    DIM_DATE ||--o{ FACT_TESTING : fecha
    DIM_LOCATION ||--o{ FACT_TESTING : ubicacion
    DIM_METRIC ||--o{ FACT_TESTING : metrica
    DIM_SOURCE ||--o{ FACT_TESTING : fuente
```

`fact_epidemiology` y `fact_testing` son hechos de staging/curación recomendados. `fact_resultset` es la salida integrada exigida y `fact_vaccination_decision` es el hecho adicional para toma de decisiones.

## 4. Dimensiones conformadas

### 4.1 `dim_date`

**Grano:** una fila por fecha calendario. **Clave:** `date_key`.

| Columna | Tipo | Nulo | Descripción |
|---|---|---:|---|
| `date_key` | `integer` | No | Clave con formato `YYYYMMDD` o surrogate key equivalente. |
| `calendar_date` | `date` | No | Fecha calendario. |
| `year` | `smallint` | No | Año calendario. |
| `quarter` | `tinyint` | No | Trimestre, 1 a 4. |
| `month` | `tinyint` | No | Mes, 1 a 12. |
| `month_name` | `varchar(20)` | No | Nombre del mes. |
| `week_of_year` | `tinyint` | No | Semana ISO/calendario definida por el proyecto. |
| `day_of_week` | `tinyint` | No | Día de la semana. |
| `is_month_end` | `boolean` | No | Indicador de fin de mes. |

Rango mínimo inicial esperado: `2020-01-22` a `2021-05-02`, ampliable en futuras cargas.

### 4.2 `dim_location`

**Grano:** una fila por ubicación canónica. **Clave:** `location_key`. Es la dimensión más importante para cruzar JHU, testing y vacunas.

| Columna | Tipo | Nulo | Descripción |
|---|---|---:|---|
| `location_key` | `integer` | No | Clave sustituta. |
| `iso_code` | `char(3)` | Sí | Código ISO; conservar nulo para agregados sin ISO. |
| `location_name` | `varchar(150)` | No | Nombre canónico. |
| `source_location_name` | `varchar(150)` | Sí | Nombre original observado. |
| `location_type` | `varchar(20)` | No | `country`, `territory`, `region` o `world`. |
| `continent_name` | `varchar(50)` | Sí | Continente homologado. |
| `is_aggregate` | `boolean` | No | Verdadero para regiones y agregados como `World` o `Africa`. |
| `valid_from` | `date` | No | Inicio de vigencia del registro dimensional. |
| `valid_to` | `date` | Sí | Fin de vigencia; permite SCD tipo 2 si cambia la clasificación. |
| `is_current` | `boolean` | No | Registro vigente. |

**Regla:** no usar el nombre del archivo país como clave; usar `location` del contenido, mapear por `iso_code` cuando exista y guardar alias en `source_location_name`.

### 4.3 `dim_vaccine`

**Grano:** una vacuna o fabricante normalizado. **Clave:** `vaccine_key`.

| Columna | Tipo | Nulo | Descripción |
|---|---|---:|---|
| `vaccine_key` | `integer` | No | Clave sustituta. |
| `vaccine_name` | `varchar(120)` | No | Nombre canónico. |
| `source_vaccine_value` | `varchar(500)` | Sí | Texto original, que puede contener varias vacunas separadas por comas. |
| `manufacturer_name` | `varchar(120)` | Sí | Fabricante, si puede determinarse. |
| `is_combined_value` | `boolean` | No | Indica que el origen reportó una lista agregada. |
| `normalization_status` | `varchar(20)` | No | `normalized`, `combined`, `unknown`. |

No dividir automáticamente un valor combinado si la fuente no permite saber si la medida está desagregada. Cuando el origen solo informa una lista, cargar una categoría `combined/unknown` o usar una tabla puente de composición.

### 4.4 `dim_metric`

**Grano:** una definición de métrica. **Clave:** `metric_key`.

| Columna | Tipo | Nulo | Descripción |
|---|---|---:|---|
| `metric_key` | `integer` | No | Clave sustituta. |
| `metric_code` | `varchar(80)` | No | Código técnico, por ejemplo `total_cases`. |
| `metric_name` | `varchar(150)` | No | Nombre legible. |
| `domain` | `varchar(30)` | No | `epidemiology` o `testing`. |
| `unit` | `varchar(30)` | No | `count`, `per_million`, `per_thousand`, `rate` o `ratio`. |
| `periodicity` | `varchar(20)` | No | `daily`, `weekly`, `cumulative` o `snapshot`. |
| `is_cumulative` | `boolean` | No | Indica si el valor acumula períodos. |
| `aggregation_rule` | `varchar(30)` | No | `sum`, `max`, `last_value`, `average` o `non_additive`. |
| `definition` | `varchar(500)` | Sí | Definición de negocio. |

Ejemplos: `total_cases`, `new_cases`, `total_deaths`, `new_deaths`, sus equivalentes por millón, y las seis métricas de testing esperadas.

### 4.5 `dim_source`

**Grano:** una fuente identificable o combinación de fuente y URL. **Clave:** `source_key`.

| Columna | Tipo | Nulo | Descripción |
|---|---|---:|---|
| `source_key` | `integer` | No | Clave sustituta. |
| `source_system` | `varchar(30)` | No | `Cases JHU`, `testing` o `vaccines`. |
| `source_name` | `varchar(250)` | Sí | Nombre de fuente. |
| `source_url` | `varchar(2000)` | Sí | URL puntual o general. |
| `source_notes` | `text` | Sí | Nota metodológica. |
| `extraction_datetime` | `datetime` | No | Momento de extracción. |
| `source_file` | `varchar(300)` | No | Ruta relativa del archivo de origen. |

## 5. Hecho requerido: `fact_resultset`

### 5.1 Propósito y grano

Este hecho genera la salida integrada asociada con `raw_files/test/Output/ResultSets.xlsx`.

**Grano:** una fila por `location_key` + `date_key`.  
**Clave natural:** (`location_key`, `date_key`).  
**Clave primaria:** `resultset_key` o clave compuesta, según la tecnología.

Se elige `location-date`, no `location-date-vaccine`, porque agregar una dimensión vacuna al mismo grano duplicaría `total_cases`, `total_tests` y demás indicadores cuando existen varias vacunas. La vacuna se representa en este hecho como resumen textual (`vaccine`) y las métricas detalladas de vacunación viven en `fact_vaccination_decision`.

### 5.2 Columnas de salida

La siguiente tabla define las columnas esperadas en la hoja de datos de `ResultSets.xlsx`. Los nombres sin espacios iniciales son canónicos; se deben mapear desde los nombres del catálogo original.

| Columna | Tipo | Nulo | Origen / cálculo |
|---|---|---:|---|
| `resultset_key` | `bigint` | No | Clave técnica generada. |
| `country_iso_code` | `char(3)` | Sí | `dim_location.iso_code`; `NULL` para agregados sin ISO. |
| `continent` | `varchar(50)` | Sí | `dim_location.continent_name`. |
| `location` | `varchar(150)` | No | `dim_location.location_name`. |
| `date` | `date` | No | `dim_date.calendar_date`. |
| `total_cases` | `decimal(20,3)` | Sí | JHU `total_cases`; acumulado, no sumable en tiempo. |
| `new_cases` | `decimal(20,3)` | Sí | JHU `new_cases`; el archivo absoluto no está entregado, por lo que se deriva de `total_cases` solo con regla auditada o queda nulo. |
| `total_deaths` | `decimal(20,3)` | Sí | JHU `total_deaths`; acumulado. |
| `new_deaths` | `decimal(20,3)` | Sí | JHU `new_deaths`; conteo diario. |
| `total_cases_per_million` | `decimal(20,6)` | Sí | JHU `total_cases_per_million`. |
| `new_cases_per_million` | `decimal(20,6)` | Sí | JHU `new_cases_per_million`. |
| `total_deaths_per_million` | `decimal(20,6)` | Sí | JHU `total_deaths_per_million`. |
| `new_deaths_per_million` | `decimal(20,6)` | Sí | JHU `new_deaths_per_million`. |
| `total_tests` | `decimal(20,3)` | Sí | Testing `Cumulative total`, después de resolver si la entidad representa tests o personas tested. |
| `new_tests` | `decimal(20,3)` | Sí | Testing `Daily change in cumulative total`; puede ser negativo por revisiones. |
| `total_tests_per_thousand` | `decimal(20,6)` | Sí | Testing `Cumulative total per thousand`. |
| `new_tests_per_thousand` | `decimal(20,6)` | Sí | Testing `Daily change in cumulative total per thousand`. |
| `positive_rate` | `decimal(12,8)` | Sí | Testing `Short-term positive rate`. |
| `tests_per_case` | `decimal(20,6)` | Sí | Testing `Short-term tests per case`; ratio no sumable. |
| `vaccine` | `varchar(500)` | Sí | Resumen de vacunas reportadas para ubicación-fecha; no usar para sumar por fabricante. |
| `total_vaccinations` | `decimal(20,3)` | Sí | Fuente de vacunas seleccionada; acumulado. |
| `people_vaccinated` | `decimal(20,3)` | Sí | Personas con al menos una dosis. |
| `people_fully_vaccinated` | `decimal(20,3)` | Sí | Personas con esquema completo; vacío original permanece `NULL`. |
| `new_vaccinations` | `decimal(20,3)` | Sí | Diferencia ordenada de `total_vaccinations`; nulo si no puede calcularse de forma confiable. |
| `source_key` | `integer` | No | `dim_source`, para auditoría de la fila consolidada. |
| `load_datetime` | `datetime` | No | Momento de carga al datamart. |

### 5.3 Relación con `ResultSets.xlsx`

Se recomienda que el libro final tenga:

- `ResultSet`: las 23 columnas de negocio listadas en el catálogo original, una fila por ubicación-fecha.
- `DataDictionary`: nombre canónico, tipo, definición, origen, regla de cálculo y regla de agregación.
- `LoadAudit` (opcional): archivo fuente, fecha de carga, registros leídos, rechazados y nulos.

Los espacios iniciales del catálogo original, por ejemplo ` location` o ` continent`, no deben formar parte del esquema físico final. `new_cases` y `new_vaccinations` deben marcarse como derivados o faltantes según la evidencia real del origen, no presentarse como valores observados si fueron calculados.

## 6. Hecho adicional: `fact_vaccination_decision`

### 6.1 Justificación

Este hecho es relevante para decisiones porque permite medir velocidad de vacunación, cobertura poblacional y brechas entre primera dosis y esquema completo. Mantiene el detalle por vacuna cuando el origen lo soporta y evita perder información al consolidar `fact_resultset`.

### 6.2 Grano y relaciones

**Grano:** una fila por `location_key` + `date_key` + `vaccine_key` + `source_key`.  
**Clave natural:** (`location_key`, `date_key`, `vaccine_key`, `source_key`).  

Relaciones:

- `date_key` -> `dim_date.date_key`.
- `location_key` -> `dim_location.location_key`.
- `vaccine_key` -> `dim_vaccine.vaccine_key`.
- `source_key` -> `dim_source.source_key`.

Si la fuente solo reporta una lista de vacunas combinadas, usar una fila con `is_combined_value = true`; no replicar el total para cada vacuna de la lista.

### 6.3 Columnas

| Columna | Tipo | Nulo | Descripción |
|---|---|---:|---|
| `vaccination_fact_key` | `bigint` | No | Clave técnica. |
| `date_key` | `integer` | No | FK a `dim_date`. |
| `location_key` | `integer` | No | FK a `dim_location`. |
| `vaccine_key` | `integer` | No | FK a `dim_vaccine`; puede apuntar a categoría combinada. |
| `source_key` | `integer` | No | FK a `dim_source`. |
| `total_vaccinations` | `decimal(20,3)` | Sí | Dosis acumuladas reportadas. |
| `people_vaccinated` | `decimal(20,3)` | Sí | Personas con al menos una dosis. |
| `people_fully_vaccinated` | `decimal(20,3)` | Sí | Personas con esquema completo. |
| `new_vaccinations` | `decimal(20,3)` | Sí | Diferencia contra el registro anterior de igual ubicación-vacuna-fuente. |
| `vaccination_coverage_pct` | `decimal(9,6)` | Sí | Porcentaje de personas vacunadas si existe población de referencia confiable. |
| `full_vaccination_coverage_pct` | `decimal(9,6)` | Sí | Porcentaje de personas totalmente vacunadas. |
| `dose_completion_gap` | `decimal(20,3)` | Sí | `people_vaccinated - people_fully_vaccinated`, cuando ambos valores existen. |
| `days_since_previous_observation` | `integer` | Sí | Días desde la observación previa del mismo grano. |
| `is_revision_or_reset` | `boolean` | No | Marca disminuciones o reinicios que requieren revisión. |
| `data_quality_status` | `varchar(20)` | No | `valid`, `partial`, `missing`, `review`. |
| `load_datetime` | `datetime` | No | Momento de carga. |

Las columnas de cobertura requieren una dimensión o fuente poblacional validada. Como dicha población no está presente en los archivos revisados, no se debe inventar: inicialmente pueden permanecer `NULL` y el hecho puede usar `dose_completion_gap` y variación de dosis como indicadores disponibles.

## 7. Hechos de soporte y proceso de carga

Aunque las dos salidas requeridas son `fact_resultset` y `fact_vaccination_decision`, se recomienda conservar internamente:

- `fact_epidemiology`: grano ubicación-fecha-métrica; se alimenta despivotando los CSV JHU y evita perder la distinción entre conteo, tasa y periodicidad.
- `fact_testing`: grano ISO-fecha-tipo de entidad; se alimenta de `covid-testing-all-observations.csv`.
- `dim_testing_entity` o atributo `testing_measure_type`: separa `tests_performed` de `people_tested`, pues ambos aparecen embebidos en `Entity`.
- `fact_load_audit`: archivo, filas leídas, filas válidas, filas rechazadas, nulos y reglas aplicadas.

Flujo recomendado:

1. **Staging:** leer CSV sin alterar valores y capturar `source_file`, `extraction_datetime` y hash si está disponible.
2. **Normalización:** despivotar JHU, tipar fechas/números, homogeneizar nombres y separar listas de vacunas solo cuando sea semánticamente válido.
3. **Conformación:** resolver ubicaciones, métricas, vacunas y fuentes contra las dimensiones.
4. **Cálculos:** derivar `new_tests`/`new_vaccinations` solo con orden temporal y reglas de revisión; registrar el método.
5. **Carga de hechos:** cargar primero hechos de soporte y luego las dos salidas de consumo.
6. **Publicación:** escribir `ResultSets.xlsx` con la hoja de datos y metadatos, y validar su contrato.

## 8. Reglas de calidad y aceptación

- No duplicar la clave natural de ningún hecho.
- Rechazar o marcar fechas inválidas y valores no numéricos.
- Mantener los nulos observados; no convertirlos a cero.
- Verificar que `total_cases`, `total_deaths`, `total_tests` y `total_vaccinations` no se agreguen por fecha como si fueran flujos.
- Marcar cambios negativos en acumulados como revisión, no necesariamente como error.
- No sumar países para reconstruir `World` si ya existe el agregado JHU.
- Validar que una fila de `fact_resultset` no mezcle fuentes incompatibles ni duplique métricas por fabricantes.
- Comparar el número de variables publicadas con las 23 variables del catálogo original.
- Emitir un reporte de cobertura por dominio, ubicación y fecha.
- Verificar reconciliación: `new_vaccinations` debe coincidir con la diferencia entre acumulados salvo revisiones, reinicios o cambios de fuente documentados.

## 9. Decisiones pendientes antes de implementación

1. Definir la población de referencia para convertir vacunación en porcentaje.
2. Confirmar si el entregable espera reemplazar `ResultSets.xlsx` o agregar hojas al libro existente.
3. Validar si `new_cases` debe derivarse de `total_cases`, dado que el archivo absoluto no está disponible.
4. Confirmar la correspondencia entre `Entity` de testing y los nombres canónicos de `dim_location`.
5. Definir precedencia cuando una ubicación aparece tanto en archivos de vacunas por país como en `vaccinations-by-manufacturer.csv`.
6. Acordar los nombres físicos finales y el motor destino (`SQL`, Power BI, Python/pandas u otro).
