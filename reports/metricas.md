# Resultados

> Generado automáticamente por `python -m fraude.pipeline`. Datos sintéticos.

- Transacciones: **376.178** (1.041 fraudulentas, 0,3%)
- Entrenamiento: agosto–septiembre (250.746 tx) · Prueba: octubre (125.432 tx, 319 fraudulentas en 81 episodios)
- Presupuesto de revisión: **0,5%** de las transacciones (≈ 627 alertas en el mes)

## Comparación de métodos (octubre)

| Método                         |   PR-AUC |   Alertas | Precisión   | Recall (tx)   | Episodios detectados   | Monto protegido   |
|:-------------------------------|---------:|----------:|:------------|:--------------|:-----------------------|:------------------|
| Reglas SQL (todas sus alertas) |    0,261 |      2198 | 9,2%        | 63,6%         | 86,4%                  | 96,2%             |
| Reglas SQL (top 0,5%)          |    0,261 |       627 | 13,4%       | 26,3%         | 58,0%                  | 85,2%             |
| Isolation Forest (top 0,5%)    |    0,764 |       627 | 42,4%       | 83,4%         | 75,3%                  | 94,2%             |
| Gradient Boosting (top 0,5%)   |    0,929 |       627 | 47,8%       | 94,0%         | 86,4%                  | 96,9%             |

**Cómo leerla:** *Precisión* = alertas que eran fraude. *Episodios detectados* = ataques con al menos
una alerta. *Monto protegido* = fraude que se evita si la tarjeta se bloquea en la primera alerta.

## Detección por tipo de fraude (episodios con al menos una alerta)

|                | Reglas SQL   | Isolation Forest   | Gradient Boosting   |
|:---------------|:-------------|:-------------------|:--------------------|
| Robo de cuenta | 100,0%       | 100,0%             | 100,0%              |
| Card testing   | 84,2%        | 100,0%             | 100,0%              |
| Clonación      | 21,4%        | 92,9%              | 100,0%              |
| Compra atípica | 0,0%         | 5,0%               | 45,0%               |

## Reglas por separado (todo el período)

| Regla                    |   Alertas | Precisión   | Recall (tx)   |
|:-------------------------|----------:|:------------|:--------------|
| r1_velocidad             |       256 | 99,6%       | 24,5%         |
| r2_card_testing          |        24 | 100,0%      | 2,3%          |
| r3_viaje_imposible       |       186 | 30,6%       | 5,5%          |
| r4_dispositivo_nuevo     |       190 | 45,8%       | 8,4%          |
| r5_monto_atipico         |      5891 | 4,8%        | 27,1%         |
| r6_madrugada_alto_riesgo |       331 | 51,7%       | 16,4%         |

## Variables más importantes del modelo

|                        |   Caída de PR-AUC |
|:-----------------------|------------------:|
| n_comercios_nuevos_1h  |             0,043 |
| categoria              |             0,040 |
| monto_log              |             0,023 |
| pais_extranjero        |             0,021 |
| dispositivo_nuevo      |             0,020 |
| hora                   |             0,015 |
| log_seg_desde_anterior |             0,013 |
| n_tx_24h               |             0,007 |
| comercio_nuevo         |             0,006 |
| monto_vs_hist          |             0,004 |

![Curvas](figuras/curvas_precision_recall.png)
![Por tipo](figuras/deteccion_por_tipo.png)
![Monto protegido](figuras/monto_protegido.png)
![Importancia](figuras/importancia_variables.png)
