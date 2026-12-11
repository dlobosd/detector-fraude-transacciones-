# Detector de fraude en transacciones con tarjeta

![CI](https://github.com/dlobosd/detector-fraude-transacciones/actions/workflows/ci.yml/badge.svg)

Sistema de detección de fraude que compara lo que usaría un equipo de prevención de un banco:
**reglas de negocio en SQL**, un modelo **no supervisado** (Isolation Forest) y un modelo
**supervisado** (Gradient Boosting). Todo se evalúa como en la operación real: con un mes que
el modelo nunca vio y con un límite de alertas que el equipo alcanza a revisar.

> Los datos son **100 % sintéticos**, generados por el propio proyecto. No contienen información
> de personas reales.

## Resultados

Octubre (datos no vistos): 125.432 transacciones, 319 fraudulentas en 81 ataques. El equipo
revisa el **0,5 %** de las transacciones (≈ 627 alertas en el mes).

| Método | Precisión de las alertas | Fraudes detectados (tx) | Ataques detectados | Monto protegido* |
|---|---|---|---|---|
| Reglas SQL (mismo presupuesto) | 13,4 % | 26,3 % | 58,0 % | 85,2 % |
| Isolation Forest | 42,4 % | 83,4 % | 75,3 % | 94,2 % |
| **Gradient Boosting** | **47,8 %** | **94,0 %** | **86,4 %** | **96,9 %** |

\* Fraude que se evita si la tarjeta se bloquea en la primera alerta del ataque.

![Detección por tipo](reports/figuras/deteccion_por_tipo.png)

**Lo que muestran:**
- Las reglas son muy precisas para patrones obvios (5 compras en 10 minutos = 99,6 % de
  precisión), pero no cubren lo que no se previó: detectan solo el 21 % de las clonaciones.
- El modelo supervisado aprende combinaciones (comercios nuevos + micro-montos + madrugada +
  país extranjero) que ninguna regla aislada captura.
- La **compra atípica aislada** sigue siendo difícil (45 %): una sola compra grande de un cliente
  real se parece mucho a un fraude de una sola compra. Es el tipo de caso que requiere
  contactar al cliente.

Reporte completo con todas las tablas: [`reports/metricas.md`](reports/metricas.md).

## Cómo funciona

```
generar_datos.py ─► transacciones.csv ─┬─► sql/reglas.sql (SQLite) ──► 6 reglas por transacción
                                       └─► features.py ─► 19 variables ─┬─► Isolation Forest
                                                                        └─► Gradient Boosting
                                         evaluar.py ◄── split temporal (ago–sep / oct)
                                             └─► métricas, gráficos y alertas_octubre.csv
```

### 1. Datos sintéticos (`fraude/generar_datos.py`)
3.000 clientes en 10 ciudades de Chile durante 90 días (~376 mil transacciones). Cada cliente
tiene su ciudad, comercios frecuentes, nivel de gasto, horario y dispositivo. Se inyectan cuatro
patrones de fraude:

| Patrón | Cómo se ve |
|---|---|
| **Card testing** | Ráfaga de micro-compras online para probar la tarjeta y luego compras grandes |
| **Robo de cuenta** (account takeover) | Dispositivo nuevo, de madrugada, montos altos en gift cards o billeteras digitales |
| **Clonación** | Compra presencial en otra ciudad o país al poco rato de una compra real ("viaje imposible") |
| **Compra atípica** | Una sola compra online muy por sobre el gasto habitual |

Para que el problema no sea trivial también hay **comportamiento legítimo que parece fraude**:
viajes reales, cambio de celular, compras grandes ocasionales y cobros online que salen de la
ciudad de origen mientras el cliente está de viaje.

### 2. Reglas en SQL (`sql/reglas.sql`)
Seis reglas escritas con funciones de ventana de SQL (`COUNT … OVER RANGE`, `LAG`, `ROW_NUMBER`):
velocidad, card testing, viaje imposible (distancia haversine / tiempo > 800 km/h), dispositivo
nuevo con monto alto, monto atípico y madrugada en categorías de riesgo.

### 3. Variables (`fraude/features.py`)
19 variables por transacción: cantidad de compras en 10 min / 1 h / 24 h, micro-montos y
comercios nuevos en la última hora, monto comparado con el historial del cliente, distancia y
velocidad desde la compra anterior, dispositivo / comercio / ciudad nuevos, país, hora y canal.

### 4. Modelos (`fraude/modelo.py`)
- **Isolation Forest:** detecta lo "raro" sin usar etiquetas. Sirve cuando aún no hay fraudes confirmados.
- **Gradient Boosting** (`HistGradientBoostingClassifier`): aprende de fraudes confirmados, con
  la clase fraude reponderada porque es solo el 0,3 % de los datos.

## Revisar una alerta

El archivo `reports/alertas_octubre.csv` es una salida de evaluación para este conjunto sintético.
[`docs/guia_revision_alertas.md`](docs/guia_revision_alertas.md) explica qué significa cada campo,
cómo priorizar una revisión y qué cosas conviene confirmar antes de escalar un caso.

En particular, `score_modelo` sirve para **ordenar y priorizar** transacciones: no es una
probabilidad calibrada de fraude. Y `es_fraude` / `tipo_fraude` son etiquetas conocidas del
simulador para evaluar el experimento; no existirían al momento de investigar una transacción real.

## Decisiones de diseño

- **Sin fuga de datos.** Cada variable usa solo información disponible hasta la transacción, así que el
  modelo podría correr en tiempo real. Hay un test que lo verifica (`test_sin_fuga_de_datos`).
- **Split temporal, no aleatorio.** Se entrena con agosto–septiembre y se evalúa con octubre. Un
  split al azar mezclaría compras de un mismo ataque entre entrenamiento y prueba e inflaría los
  resultados.
- **No se usa accuracy.** Con 0,3 % de fraude, decir "todo es legítimo" da 99,7 % de accuracy.
  Se usa PR-AUC, precisión y recall.
- **Presupuesto de alertas.** Un equipo de fraude no puede revisar todo; se comparan los métodos
  revisando la misma cantidad de casos.
- **Métricas de negocio.** Además de métricas por transacción, se mide cuántos ataques se detectan
  y cuánta plata se protegería bajo el supuesto de bloquear la tarjeta en la primera alerta.

## Limitaciones

- Los datos sintéticos son más "limpios" que los reales: los resultados son optimistas. Con datos
  reales hay etiquetas que llegan tarde (contracargos semanas después), fraude que cambia con
  el tiempo y muchos más falsos positivos.
- Una tarjeta por cliente y sin datos de comercio (MCC real), IP ni huella de dispositivo.
- El monto protegido es una estimación del simulador: supone que bloquear la tarjeta detiene el
  resto del episodio y no descuenta efectos de fricción, reclamos ni costos operacionales.

## Cómo ejecutarlo

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt

python -m fraude.pipeline                 # todo: datos, reglas, modelos y reportes (~40 s)
python -m fraude.pipeline --clientes 400  # versión rápida
pytest -q                                # 12 pruebas
```

Salidas: `reports/metricas.md`, `reports/figuras/*.png` y `reports/alertas_octubre.csv`
(alertas con score del modelo y reglas activadas, lista para cargar en Power BI o Excel).

## Estructura

```
fraude/
  generar_datos.py   simulador de transacciones y fraude
  reglas.py          ejecuta sql/reglas.sql sobre SQLite
  features.py        ingeniería de variables sin fuga de datos
  modelo.py          Isolation Forest y Gradient Boosting, split temporal
  evaluar.py         métricas por presupuesto de alertas y por ataque
  pipeline.py        orquesta todo y genera reportes
sql/reglas.sql       motor de reglas con funciones de ventana
tests/               pruebas de reglas, variables y generador
.github/workflows/   CI: pruebas + pipeline en cada push
```

## Próximos pasos

- Dashboard de alertas en Power BI a partir de `alertas_octubre.csv`.
- Agrupar alertas por tarjeta: con muy pocas alertas, el modelo gasta varias en el mismo ataque de card testing.
- Explicar cada alerta con SHAP para que el analista vea por qué se marcó.
- Probar con un dataset público (PaySim o Credit Card Fraud de Kaggle).

## Licencia

MIT
