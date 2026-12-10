-- Motor de reglas de fraude (SQLite).
-- Cada regla replica un criterio típico de un equipo de prevención de fraude.
-- Todas las ventanas miran solo hacia atrás: una alerta se puede emitir en el momento
-- de la transacción, sin conocer el futuro.
--
-- Requiere la tabla `tx` (ver fraude/reglas.py) con ts_epoch en segundos y la función
-- haversine_km(lat1, lon1, lat2, lon2) registrada desde Python.

WITH base AS (
    SELECT
        tx_id, tarjeta_id, ts_epoch, monto_clp, categoria, canal, dispositivo_id, pais, lat, lon,
        CAST(strftime('%H', ts) AS INTEGER) AS hora,

        -- Velocidad: transacciones de la misma tarjeta en los últimos 10 minutos.
        COUNT(*) OVER w10m AS n_tx_10min,

        -- Micro-montos (< $5.000) en los últimos 30 minutos, sin contar la transacción actual.
        SUM(CASE WHEN monto_clp < 5000 THEN 1 ELSE 0 END) OVER w30m
            - CASE WHEN monto_clp < 5000 THEN 1 ELSE 0 END AS n_micro_30min,

        -- Transacción anterior de la tarjeta (para viaje imposible).
        LAG(ts_epoch) OVER wcard AS ts_prev,
        LAG(lat)      OVER wcard AS lat_prev,
        LAG(lon)      OVER wcard AS lon_prev,

        -- Historial del cliente antes de esta transacción.
        AVG(monto_clp) OVER whist AS monto_prom_hist,
        COUNT(*)       OVER whist AS n_hist,

        -- ¿Es la primera vez que la tarjeta usa este dispositivo?
        ROW_NUMBER() OVER (PARTITION BY tarjeta_id, dispositivo_id ORDER BY ts_epoch) AS uso_dispositivo
    FROM tx
    WINDOW
        wcard AS (PARTITION BY tarjeta_id ORDER BY ts_epoch),
        w10m  AS (PARTITION BY tarjeta_id ORDER BY ts_epoch RANGE BETWEEN 600 PRECEDING AND CURRENT ROW),
        w30m  AS (PARTITION BY tarjeta_id ORDER BY ts_epoch RANGE BETWEEN 1800 PRECEDING AND CURRENT ROW),
        whist AS (PARTITION BY tarjeta_id ORDER BY ts_epoch ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
),
calc AS (
    SELECT *,
        CASE WHEN ts_prev IS NULL THEN NULL
             ELSE haversine_km(lat_prev, lon_prev, lat, lon)
                  / MAX((ts_epoch - ts_prev) / 3600.0, 0.25)   -- mínimo 15 min para no dividir por ~0
        END AS velocidad_kmh
    FROM base
)
SELECT
    tx_id,
    -- R1 Velocidad: 5 o más compras en 10 minutos.
    (n_tx_10min >= 5)                                                         AS r1_velocidad,
    -- R2 Card testing: compra >= $150.000 precedida por 3+ micro-montos en 30 minutos.
    (monto_clp >= 150000 AND n_micro_30min >= 3)                              AS r2_card_testing,
    -- R3 Viaje imposible: desplazamiento a más de 800 km/h desde la compra anterior.
    (COALESCE(velocidad_kmh, 0) > 800)                                        AS r3_viaje_imposible,
    -- R4 Dispositivo nuevo con monto alto en canal online.
    (canal = 'online' AND dispositivo_id <> 'POS' AND uso_dispositivo = 1
        AND n_hist > 0 AND monto_clp >= 200000)                               AS r4_dispositivo_nuevo,
    -- R5 Monto atípico: más de 8 veces el promedio histórico (con al menos 10 compras previas).
    (n_hist >= 10 AND monto_clp > 8 * monto_prom_hist AND monto_clp >= 100000) AS r5_monto_atipico,
    -- R6 Madrugada + categoría de alto riesgo, online, monto relevante.
    (hora BETWEEN 0 AND 5 AND canal = 'online'
        AND categoria IN ('gift_cards', 'billeteras_digitales')
        AND monto_clp >= 100000)                                              AS r6_madrugada_alto_riesgo,
    ROUND(velocidad_kmh, 1) AS velocidad_kmh
FROM calc;
