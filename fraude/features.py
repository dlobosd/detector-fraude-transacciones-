"""Ingeniería de variables por tarjeta.

Regla de oro: cada variable usa solo información disponible hasta el momento de la
transacción (nada del futuro), para que el modelo pueda usarse en tiempo real y la
evaluación no esté inflada por fuga de datos (data leakage).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MICRO_MONTO = 5_000

FEATURES_NUM = [
    "monto_log", "monto_vs_hist", "n_hist",
    "n_tx_10min", "n_tx_1h", "n_tx_24h", "monto_1h", "n_micro_1h", "n_comercios_nuevos_1h",
    "log_seg_desde_anterior", "dist_km_anterior", "velocidad_kmh",
    "comercio_nuevo", "dispositivo_nuevo", "ciudad_nueva", "pais_extranjero",
    "hora", "madrugada", "es_online",
]
FEATURES = FEATURES_NUM + ["categoria"]


def _haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def _rolling(df: pd.DataFrame, col: str, ventana: str, fn: str) -> np.ndarray:
    """Agregado móvil por tarjeta en una ventana de tiempo hacia atrás (incluye la transacción actual)."""
    r = df.set_index("ts").groupby("tarjeta_id", sort=False)[col].rolling(ventana)
    return getattr(r, fn)().to_numpy()


def construir_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ts"] = pd.to_datetime(df["ts"])
    df = df.sort_values(["tarjeta_id", "ts", "tx_id"]).reset_index(drop=True)
    g = df.groupby("tarjeta_id", sort=False)

    # Monto vs. historial propio del cliente (media de log-montos anteriores).
    df["monto_log"] = np.log1p(df["monto_clp"])
    prev_mean = g["monto_log"].transform(lambda s: s.shift().expanding().mean())
    df["n_hist"] = g.cumcount()
    df["monto_vs_hist"] = (df["monto_log"] - prev_mean).fillna(0.0)

    # Primera vez que la tarjeta ve este comercio / dispositivo / ciudad.
    df["comercio_nuevo"] = (df.groupby(["tarjeta_id", "comercio_id"]).cumcount() == 0).astype(int)
    df["dispositivo_nuevo"] = ((df.groupby(["tarjeta_id", "dispositivo_id"]).cumcount() == 0)
                               & (df["dispositivo_id"] != "POS") & (df["n_hist"] > 0)).astype(int)
    df["ciudad_nueva"] = ((df.groupby(["tarjeta_id", "ciudad"]).cumcount() == 0) & (df["n_hist"] > 0)).astype(int)
    # Las primeras compras de cada tarjeta no son "nuevas" en un sentido sospechoso.
    df.loc[df["n_hist"] == 0, "comercio_nuevo"] = 0

    # Velocidad de uso (ventanas móviles por tarjeta).
    df["uno"] = 1
    df["es_micro"] = (df["monto_clp"] < MICRO_MONTO).astype(int)
    df["n_tx_10min"] = _rolling(df, "uno", "10min", "sum")
    df["n_tx_1h"] = _rolling(df, "uno", "1h", "sum")
    df["n_tx_24h"] = _rolling(df, "uno", "24h", "sum")
    df["monto_1h"] = np.log1p(_rolling(df, "monto_clp", "1h", "sum"))
    df["n_micro_1h"] = _rolling(df, "es_micro", "1h", "sum") - df["es_micro"]
    df["n_comercios_nuevos_1h"] = _rolling(df, "comercio_nuevo", "1h", "sum")

    # Tiempo y distancia desde la transacción anterior → velocidad de desplazamiento.
    seg = (df["ts"] - g["ts"].shift()).dt.total_seconds()
    dist = _haversine_km(g["lat"].shift(), g["lon"].shift(), df["lat"], df["lon"])
    df["log_seg_desde_anterior"] = np.log1p(seg.fillna(30 * 86400))
    df["dist_km_anterior"] = dist.fillna(0.0)
    df["velocidad_kmh"] = (df["dist_km_anterior"] / np.maximum(seg.fillna(1e9) / 3600, 0.25)).clip(upper=20_000)

    df["pais_extranjero"] = (df["pais"] != "CL").astype(int)
    df["hora"] = df["ts"].dt.hour
    df["madrugada"] = df["hora"].between(0, 5).astype(int)
    df["es_online"] = (df["canal"] == "online").astype(int)
    df["categoria"] = df["categoria"].astype("category")
    return df.drop(columns=["uno", "es_micro"])
