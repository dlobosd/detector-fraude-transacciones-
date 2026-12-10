"""Ejecuta el motor de reglas SQL (sql/reglas.sql) sobre las transacciones usando SQLite."""
from __future__ import annotations

import math
import sqlite3
from pathlib import Path

import pandas as pd

SQL_REGLAS = Path(__file__).resolve().parent.parent / "sql" / "reglas.sql"
REGLAS = [
    "r1_velocidad",
    "r2_card_testing",
    "r3_viaje_imposible",
    "r4_dispositivo_nuevo",
    "r5_monto_atipico",
    "r6_madrugada_alto_riesgo",
]


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    """Distancia en km entre dos puntos sobre la Tierra."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def aplicar_reglas(df: pd.DataFrame) -> pd.DataFrame:
    """Devuelve una fila por transacción con una columna 0/1 por regla y el total de reglas activadas."""
    con = sqlite3.connect(":memory:")
    con.create_function("haversine_km", 4, haversine_km, deterministic=True)
    cols = ["tx_id", "tarjeta_id", "ts", "monto_clp", "categoria", "canal", "dispositivo_id", "pais", "lat", "lon"]
    tx = df[cols].copy()
    tx["ts"] = pd.to_datetime(tx["ts"])
    tx["ts_epoch"] = (tx["ts"] - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)
    tx["ts"] = tx["ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    tx.to_sql("tx", con, index=False)
    con.execute("CREATE INDEX ix_tarjeta_ts ON tx (tarjeta_id, ts_epoch)")
    out = pd.read_sql_query(SQL_REGLAS.read_text(encoding="utf-8"), con)
    con.close()
    out[REGLAS] = out[REGLAS].astype(int)
    out["n_reglas"] = out[REGLAS].sum(axis=1)
    out["reglas_activadas"] = out[REGLAS].apply(
        lambda r: ", ".join(c.split("_", 1)[1] for c in REGLAS if r[c]), axis=1)
    return out
