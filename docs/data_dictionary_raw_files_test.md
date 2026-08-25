# Diccionario de datos: `raw_files/test`

## 1. Propósito y ubicación

Este documento describe los archivos entregados en `raw_files/test`, sus estructuras, granularidad, calidad observable y consideraciones para construir posteriormente un datamart o modelo estrella de COVID-19.

La documentación se ubica en `docs/` para separar el conocimiento del modelo y los contratos de datos de los archivos crudos. `raw_files/test/Input` conserva los insumos originales; `raw_files/test/Output` conserva el resultado entregado en Excel. No se modifican ni renombran los archivos fuente.

**Fecha de revisión:** 2026-08-25  
**Formato observado:** CSV UTF-8 con encabezado y un archivo XLSX  
**Alcance:** `raw_files/test/Input` y `raw_files/test/Output`

> Las cantidades y rangos de este documento son un perfilado del contenido actual. No deben interpretarse como una fecha de actualización automática ni como garantía de que todos los indicadores estén completos para todas las ubicaciones.

## 2. Inventario

| Zona | Familia | Archivos | Filas observadas | Granularidad física |
|---|---|---:|---:|---|
| `Input/cases_JHU` | Casos y muertes JHU | 11 CSV | 467 por archivo | Una fila por fecha; una columna por ubicación |
| `Input/testing` | Pruebas COVID-19 | 2 CSV | 47.202 y 126 | Una fila por entidad-fecha / una fila por entidad con última fuente |
| `Input/vaccines` | Catálogos y vacunación | 2 CSV | 195 y 3.296 | Ubicación / ubicación-fecha-fabricante |
| `Input/vaccines/vaccines_country_data` | Vacunación por país | 196 CSV | 9.089 en total | Una fila por ubicación-fecha; algunas filas combinan vacunas |
| `Output` | Metadatos del resultado | 1 XLSX | 25 filas físicas | Catálogo de variables del resultado |

Los CSV de vacunas por país tienen el mismo encabezado:

`location`, `date`, `vaccine`, `source_url`, `total_vaccinations`, `people_vaccinated`, `people_fully_vaccinated`.

En conjunto contienen 196 ubicaciones, 9.089 registros, 49 valores de `vaccine` y fechas entre `2020-12-14` y `2021-05-02`. El archivo con menos registros tiene 1 fila y el de mayor tamaño tiene 140 filas. Los nombres de los archivos corresponden a países o territorios y no deben usarse como clave primaria: la columna `location` es la identidad declarada por el propio dataset.

## 3. Convenciones y tipos inferidos

- Las fechas están representadas como texto ISO `YYYY-MM-DD`; en el modelo deben convertirse a `date` y relacionarse con una dimensión calendario.
- Los indicadores de conteo y tasas están serializados en CSV como números decimales o enteros. En el modelo deben tiparse como `decimal`/`integer` según su semántica, preservando nulos.
- Las celdas vacías representan valores faltantes. No deben transformarse automáticamente en cero: cero significa una medición explícita y vacío significa que la fuente no reportó el valor.
- Los textos de procedencia (`Source URL`, `source_url`, nombres de fuentes y notas) deben conservarse para trazabilidad, preferiblemente en dimensiones o una tabla de auditoría.
- Las métricas acumuladas, diarias, semanales y per cápita tienen semánticas diferentes; no deben sumarse indiscriminadamente.
- El perfilado infiere tipos por los valores observados. Se requiere validación de negocio antes de publicar el esquema productivo.

## 4. Dataset de casos y muertes JHU

### 4.1 Archivos entregados

Todos están en `Input/cases_JHU/` y tienen 467 filas, 200 columnas: `date` más 199 ubicaciones/agregados geográficos. El período de fechas observado es `2020-01-22` a `2021-05-02`.

| Archivo | Indicador | Unidad / semántica |
|---|---|---|
| `new_cases_per_million.csv` | Casos nuevos | Casos nuevos por millón de habitantes |
| `total_cases.csv` | Casos totales | Conteo acumulado |
| `total_cases_per_million.csv` | Casos totales | Acumulado por millón |
| `weekly_cases.csv` | Casos semanales | Conteo semanal |
| `weekly_cases_per_million.csv` | Casos semanales | Casos semanales por millón |
| `new_deaths.csv` | Muertes nuevas | Conteo absoluto por fecha |
| `new_deaths_per_million.csv` | Muertes nuevas | Muertes nuevas por millón |
| `total_deaths.csv` | Muertes totales | Conteo acumulado |
| `total_deaths_per_million.csv` | Muertes totales | Acumulado por millón |
| `weekly_deaths.csv` | Muertes semanales | Conteo semanal |
| `weekly_deaths_per_million.csv` | Muertes semanales | Muertes semanales por millón |

El inventario observado incluye 11 archivos. No se entregó `new_cases.csv`; sí existe `new_cases_per_million.csv`. La cifra de filas/columnas aplica a cada archivo existente. Los encabezados tienen la forma `date`, `World`, `Afghanistan`, `Africa`, ..., `Zimbabwe`; el conjunto exacto de ubicaciones puede verificarse leyendo el encabezado, pues las columnas geográficas incluyen países, regiones y agregados.

### 4.2 Granularidad, claves y transformación recomendada

- **Grano actual:** una fila por fecha y una columna por ubicación.
- **Clave lógica después de normalizar:** `date` + `location` + `metric`.
- **Transformación necesaria:** despivotar las columnas de ubicación y unificar los 12 archivos en una tabla larga.
- **Dimensiones candidatas:** `dim_date`, `dim_location`, `dim_metric` y, si se conserva el origen, `dim_source`.
- **Hechos candidatos:** una tabla `fact_covid_epidemiology` con medidas de casos y muertes. La unidad (`absolute` o `per_million`) y la periodicidad (`daily` o `weekly`) deben ser atributos de la métrica, no columnas ambiguas.
- **Precaución:** `World`, `Africa` y otros agregados no son países. Deben marcarse con un tipo de ubicación para impedir doble conteo.

## 5. Dataset de testing

### 5.1 `Input/testing/covid-testing-all-observations.csv`

**Filas:** 47.202. **Columnas:** 14. Es una serie histórica larga con entidad, fecha, procedencia y métricas de pruebas.

| Columna | Tipo lógico | Descripción / observación |
|---|---|---|
| `Entity` | texto | Entidad reportante; incluye descriptores como `Albania - tests performed`, por lo que no siempre es solo el nombre de un país. |
| `ISO code` | texto | Código ISO de tres letras; 123 valores distintos y sin nulos observados. |
| `Date` | fecha | Fecha de observación, texto ISO; 486 fechas distintas observadas. |
| `Source URL` | texto/URL | Fuente puntual de la observación; 5.722 nulos. |
| `Source label` | texto | Nombre de fuente puntual; 5.527 nulos. |
| `Notes` | texto | Notas metodológicas o de revisión; 41.734 nulos. |
| `Daily change in cumulative total` | decimal | Cambio diario del acumulado; puede ser negativo por revisiones. Rango observado aproximado `-732995` a `32022800`. |
| `Cumulative total` | decimal | Total acumulado de pruebas o personas probadas, según la entidad/fuente. |
| `Cumulative total per thousand` | decimal | Acumulado por mil habitantes. |
| `Daily change in cumulative total per thousand` | decimal | Cambio diario del acumulado por mil. |
| `7-day smoothed daily change` | decimal | Cambio diario suavizado con ventana de siete días. |
| `7-day smoothed daily change per thousand` | decimal | Métrica suavizada por mil habitantes. |
| `Short-term positive rate` | decimal | Tasa positiva de corto plazo; el rango observado es aproximadamente `0` a `0,742`. |
| `Short-term tests per case` | decimal | Pruebas por caso en el corto plazo; no es un conteo acumulable. |

**Nulos observados:** las métricas tienen faltantes, especialmente al inicio de las series. La procedencia textual también es incompleta. `Cumulative total` y `Cumulative total per thousand` tienen 7.432 nulos cada una; `Daily change in cumulative total` y su versión por mil tienen 7.147 cada una.

**Grano recomendado:** `iso_code` + `date` + tipo de entidad/medición. Antes de cargar, se debe separar la semántica contenida en `Entity` (por ejemplo, pruebas realizadas frente a personas probadas) y evitar usar `Entity` como una dimensión geográfica sin limpieza.

### 5.2 `Input/testing/covid-testing-latest-data-source-details.csv`

**Filas:** 126. **Columnas:** 19. Es un catálogo de la observación más reciente disponible por entidad, complementado con documentación de fuente.

| Columna | Tipo lógico | Descripción |
|---|---|---|
| `ISO code`, `Entity`, `Date` | texto, texto, fecha | Identidad de la entidad y fecha de la última observación. |
| `Source URL`, `Source label`, `Notes` | texto | Fuente y notas de la observación más reciente; pueden ser nulos. |
| `Number of observations` | entero | Cantidad de observaciones que sustentan la serie. |
| `Cumulative total`, `Cumulative total per thousand` | decimal | Acumulados y normalización por población. |
| `Daily change in cumulative total`, `Daily change in cumulative total per thousand` | decimal | Cambios diarios absolutos y por mil. |
| `7-day smoothed daily change`, `7-day smoothed daily change per thousand` | decimal | Cambios suavizados absolutos y por mil. |
| `Short-term positive rate`, `Short-term tests per case` | decimal | Indicadores de positividad y pruebas por caso. |
| `General source label`, `General source URL` | texto/URL | Fuente general de la serie. |
| `Short description`, `Detailed description` | texto | Definición y contexto metodológico del indicador. |

Este archivo no reemplaza la historia: debe tratarse como una dimensión/catálogo de cobertura y procedencia o como snapshot de control de calidad.

## 6. Datasets de vacunación

### 6.1 `Input/vaccines/locations.csv`

**Filas:** 195. **Columnas:** 6. Catálogo de ubicaciones y cobertura de fuentes.

| Columna | Tipo lógico | Descripción |
|---|---|---|
| `location` | texto | País o territorio; 195 valores distintos observados. |
| `iso_code` | texto | Código ISO; 195 valores distintos observados. |
| `vaccines` | texto | Lista concatenada de vacunas reportadas, no una dimensión normalizada. |
| `last_observation_date` | fecha | Última fecha disponible según el catálogo. |
| `source_name` | texto | Nombre de la fuente de datos. |
| `source_website` | texto/URL | Sitio web de la fuente. |

`vaccines` debe separarse en una tabla de relación ubicación-vacuna durante la preparación. La clave natural útil es `iso_code`, pero debe validarse contra el catálogo de ubicaciones de casos/testing.

### 6.2 `Input/vaccines/vaccinations-by-manufacturer.csv`

**Filas:** 3.296. **Columnas:** 4. **Grano:** ubicación + fecha + fabricante/vacuna.

| Columna | Tipo lógico | Descripción |
|---|---|---|
| `location` | texto | País o territorio; 10 ubicaciones observadas. |
| `date` | fecha | Fecha de la medición; 130 fechas observadas. |
| `vaccine` | texto | Fabricante o vacuna; 5 valores observados. |
| `total_vaccinations` | entero/decimal | Total acumulado de dosis administradas para la vacuna. Rango observado `0` a `130252671`. |

La medida es acumulada y no debe sumarse a través del tiempo. Para obtener dosis nuevas se requiere calcular una diferencia ordenada por ubicación, vacuna y fecha, tratando revisiones y reinicios como casos de calidad.

### 6.3 Archivos `vaccines_country_data/*.csv`

**Cantidad:** 196 archivos. **Filas totales:** 9.089. **Grano declarado:** ubicación + fecha, con una lista de vacunas reportadas en cada observación.

| Columna | Tipo lógico | Descripción |
|---|---|---|
| `location` | texto | País/territorio; una sola ubicación por archivo y 196 ubicaciones en total. |
| `date` | fecha | Fecha de la observación. |
| `vaccine` | texto | Una o varias vacunas concatenadas por comas; 49 valores de texto observados. |
| `source_url` | texto/URL | Fuente de la observación. |
| `total_vaccinations` | entero/decimal | Dosis totales acumuladas. |
| `people_vaccinated` | entero/decimal | Personas con al menos una dosis, según la fuente. |
| `people_fully_vaccinated` | entero/decimal | Personas con esquema completo, según la fuente. |

**Nulos observados en el conjunto:** `total_vaccinations`: 76; `people_vaccinated`: 719; `people_fully_vaccinated`: 1.779. El campo `people_fully_vaccinated` está completamente vacío en algunos países, por lo que no debe imputarse como cero.

La lista `vaccine` requiere normalización si se desea analizar fabricantes individualmente. El archivo por país y `vaccinations-by-manufacturer.csv` pueden tener coberturas y reglas de reporte distintas; no deben combinarse sin una regla de precedencia documentada.

## 7. Salida entregada: `Output/ResultSets.xlsx`

El libro tiene una hoja llamada `ResultSet`. La hoja funciona como catálogo de variables del resultado: 23 variables listadas en las filas 4 a 26, con columnas `Num`, `Variable` y `Source`. No es un fact table con registros por fecha y ubicación.

| Fuente indicada | Variables |
|---|---|
| `Cases JHU` | `Country_ iso_code`, ` continent`, ` location`, ` date`, ` total_cases`, ` new_cases`, ` total_deaths`, ` new_deaths`, ` total_cases_per_million`, ` new_cases_per_million`, ` total_deaths_per_million`, ` new_deaths_per_million` |
| `testing` | `total_tests`, ` new_tests`, ` total_tests_per_thousand`, ` new_tests_per_thousand`, ` positive_rate`, ` tests_per_case` |
| `vaccines` | ` vaccine`, ` total_vaccinations`, ` people_vaccinated`, ` people_fully_vaccinated`, ` new_vaccinations` |

Los espacios iniciales visibles en algunos nombres (` continent`, ` location`, etc.) deben eliminarse en una capa de staging o, preferiblemente, mapearse a nombres canónicos sin alterar el archivo original. La salida evidencia la intención de integrar tres dominios, pero no documenta por sí sola las reglas de unión, imputación, deduplicación o cálculo de las variables derivadas.

## 8. Propuesta inicial de modelo estrella

La estructura objetivo debería conservar el grano de cada dominio y evitar una única tabla ancha con métricas de naturaleza diferente:

- `dim_date`: fecha, año, mes, semana, trimestre y atributos de calendario.
- `dim_location`: clave sustituta, `iso_code`, nombre canónico, continente y tipo (`country`, `territory`, `region`, `world`).
- `dim_metric`: dominio, nombre, unidad, periodicidad, si es acumulada, definición y regla de agregación.
- `dim_vaccine`: nombre canónico del fabricante/vacuna y alias observados.
- `dim_source`: URL, nombre de fuente, tipo de fuente y fecha de captura.
- `fact_epidemiology`: fecha + ubicación + métrica de casos/muertes.
- `fact_testing`: fecha + ubicación + métrica de pruebas.
- `fact_vaccination`: fecha + ubicación + vacuna + métricas de dosis/personas.
- `fact_data_quality` (opcional): cobertura, nulos, revisiones, fuente y reglas aplicadas por carga.

### Reglas de integración que deben resolverse

1. Normalizar los archivos anchos JHU mediante un despivot.
2. Homologar `Entity`, `location` e `ISO code`; `Entity` de testing puede incluir el tipo de medición en el nombre.
3. Separar listas concatenadas de vacunas en una relación normalizada.
4. Mantener `NULL` distinto de cero.
5. Marcar acumulados y evitar sumarlos; derivar nuevas dosis/casos solo con una regla explícita y auditable.
6. Tratar países, territorios y agregados regionales como miembros distintos de `dim_location`.
7. Definir la precedencia entre archivos de vacunación por país y por fabricante.
8. Conservar URL, notas y descripción para trazabilidad de cada indicador.
9. Registrar la fecha de extracción y la versión de cada fuente en el proceso de carga.
10. Validar unicidad del grano esperado antes de publicar cada hecho.

## 9. Riesgos y controles de calidad iniciales

- **Completitud temporal:** los dominios no cubren exactamente el mismo período; deben compararse por ubicación y fecha antes de cruzar métricas.
- **Revisiones:** existen cambios diarios negativos en testing; no deben marcarse automáticamente como errores.
- **Semántica de unidad:** `tests performed`, `people tested`, pruebas por mil y positividad no son intercambiables.
- **Duplicidad aparente:** una observación puede combinar varios fabricantes en `vaccine`; separar texto por comas solo después de verificar la semántica de la fuente.
- **Agregación:** las columnas de JHU incluyen `World`, regiones y países; excluir agregados al calcular totales globales desde países.
- **Nombres:** conservar el valor original y crear un nombre canónico, en lugar de sobreescribir el identificador de origen.
- **Salida incompleta:** `ResultSets.xlsx` lista variables esperadas como `continent`, `total_tests` y `new_vaccinations`, aunque esos campos no aparecen con esos nombres en todos los CSV suministrados. Deben documentarse las transformaciones que los producen y su disponibilidad real antes del modelo físico.
