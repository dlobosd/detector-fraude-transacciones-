# Guía breve para revisar alertas

Este proyecto genera transacciones **sintéticas** para comparar reglas y modelos. La guía está
pensada para leer el archivo de resultados y entender cómo se priorizaría una revisión. No es un
procedimiento bancario ni una recomendación para bloquear tarjetas reales.

## Qué significa cada campo

| Campo | Para qué sirve |
|---|---|
| `tx_id` | Identificador de la transacción dentro del simulador. |
| `ts` | Fecha y hora de la compra. Conviene mirar también las operaciones inmediatamente anteriores. |
| `tarjeta_id` | Permite juntar alertas de la misma tarjeta y revisar si forman una secuencia. |
| `monto_clp`, `categoria`, `canal` | Contexto básico de la compra: monto, tipo de comercio y si fue presencial u online. |
| `ciudad`, `pais` | Ubicación simulada del comercio. Una diferencia geográfica necesita contexto; por sí sola no confirma fraude. |
| `score_modelo` | Puntaje de ordenamiento de Gradient Boosting. Un puntaje más alto queda primero en la cola; **no equivale a un porcentaje de probabilidad**. |
| `alerta_modelo` | Vale 1 para el grupo que cabe dentro del presupuesto de revisión configurado (0,5 % en el ejemplo). |
| `n_reglas`, `reglas_activadas` | Cantidad y nombres de las reglas SQL que también marcaron la compra. Sirven para explicar señales concretas, no para declarar culpable una transacción. |
| `es_fraude`, `tipo_fraude` | Etiquetas del generador, disponibles porque se evalúa con una verdad conocida. **No son señales que un analista tendría durante una revisión real.** |

## Un recorrido razonable

1. **Ordenar y abrir el contexto.** Empezar por las alertas con puntaje más alto, pero agruparlas por tarjeta y hora para no revisar cada compra de un mismo episodio como si estuviera aislada.
2. **Reconstruir la secuencia.** Revisar monto, canal, ciudad/país, dispositivo nuevo si aparece en las variables y compras cercanas. Preguntarse qué cambió respecto del historial del cliente.
3. **Buscar una explicación legítima.** Viaje, cambio de equipo o compra fuera de rutina pueden explicar señales que parecen extrañas. Una alerta es una solicitud de revisión, no una decisión.
4. **Documentar el resultado.** Registrar qué evidencia apoyó o descartó la sospecha y si varias señales pertenecen al mismo episodio.
5. **Escalar según evidencia y política.** Contacto con el cliente, bloqueo o rechazo requieren validaciones y procedimientos del banco; este proyecto no implementa esas acciones.

## Cómo leer los resultados sin sobreinterpretarlos

- El corte temporal reserva octubre como un mes no visto durante el entrenamiento; eso es más realista que mezclar meses al azar, pero sigue siendo un único escenario sintético.
- El presupuesto del 0,5 % fija cuántas alertas entran en la cola. Cambiar el tamaño del equipo cambia precisión y recall.
- `Monto protegido` supone que la tarjeta se bloquea a partir de la primera alerta de un episodio y que se detienen las compras siguientes. Es una métrica hipotética del simulador, no un ahorro observado.
- Los datos fueron diseñados por el mismo proyecto, así que los patrones pueden resultar más sencillos que el fraude real. Antes de cualquier uso operativo habría que validar datos, calibración, deriva, privacidad, explicabilidad y costos de falsos positivos.

## Ejemplo ilustrativo

Una compra online de madrugada en un comercio nuevo puede activar más de una señal. La pregunta útil no es
"¿el modelo dice que es fraude?", sino: "¿qué otras compras ocurrieron cerca, qué parte de este contexto
es nueva para la tarjeta y qué explicación legítima todavía falta descartar?". El puntaje ayuda a decidir
qué mirar primero; la evidencia y el criterio humano determinan el siguiente paso.
