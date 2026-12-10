"""Métricas pensadas para un equipo de fraude, no solo para un modelo.

- La exactitud (accuracy) no sirve: con 0,3 % de fraude, decir "todo es legítimo" da 99,7 %.
- Un equipo de prevención tiene capacidad limitada para revisar alertas, así que se compara a
  igual presupuesto de alertas (por ejemplo, revisar el 0,5 % de las transacciones).
- Lo que importa al banco es cuántos casos se detectan y cuánta plata se protege: si la tarjeta
  se bloquea en la primera alerta, todo el fraude posterior del episodio se evita.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score


def alertas_por_presupuesto(score: np.ndarray, presupuesto: float) -> np.ndarray:
    """Marca como alerta el top `presupuesto` (fracción) de transacciones según el score."""
    k = max(1, int(round(len(score) * presupuesto)))
    orden = np.argsort(-score, kind="stable")
    alerta = np.zeros(len(score), dtype=bool)
    alerta[orden[:k]] = True
    return alerta


def metricas(df: pd.DataFrame, score: np.ndarray, alerta: np.ndarray) -> dict:
    y = df["es_fraude"].to_numpy()
    fraude = df[y == 1].assign(alerta=alerta[y == 1])
    # Monto protegido: por episodio, todo lo que ocurre desde la primera alerta (inclusive).
    protegido = 0.0
    for _, ep in fraude.sort_values("ts").groupby("episodio_id"):
        if ep["alerta"].any():
            t_primera = ep.loc[ep["alerta"], "ts"].min()
            protegido += ep.loc[ep["ts"] >= t_primera, "monto_clp"].sum()
    n_ep = fraude["episodio_id"].nunique()
    return {
        "PR-AUC": average_precision_score(y, score),
        "Alertas": int(alerta.sum()),
        "Precisión": y[alerta].mean() if alerta.any() else 0.0,
        "Recall (tx)": alerta[y == 1].mean(),
        "Episodios detectados": fraude.groupby("episodio_id")["alerta"].any().mean() if n_ep else 0.0,
        "Monto protegido": protegido / fraude["monto_clp"].sum() if len(fraude) else 0.0,
    }


def deteccion_por_tipo(df: pd.DataFrame, alerta: np.ndarray) -> pd.Series:
    """Proporción de episodios de cada tipo con al menos una alerta."""
    f = df.assign(alerta=alerta)[df["es_fraude"] == 1]
    return f.groupby(["tipo_fraude", "episodio_id"])["alerta"].any().groupby("tipo_fraude").mean()
