"""Modelos de detección: Isolation Forest (no supervisado) y Gradient Boosting (supervisado)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest

from .features import FEATURES, FEATURES_NUM

CORTE_TEMPORAL = pd.Timestamp("2026-09-30")  # entrena con agosto-septiembre, evalúa con octubre


def split_temporal(df: pd.DataFrame, corte: pd.Timestamp = CORTE_TEMPORAL):
    """Separa por fecha, no al azar: el modelo se evalúa sobre un mes que nunca vio,
    como pasaría en producción. Un split aleatorio mezclaría transacciones de un mismo
    episodio de fraude entre entrenamiento y prueba e inflaría los resultados."""
    return df[df["ts"] < corte].copy(), df[df["ts"] >= corte].copy()


def entrenar_isolation_forest(train: pd.DataFrame, seed: int = 42) -> IsolationForest:
    """Detecta lo 'raro' sin mirar etiquetas. Útil cuando aún no hay fraudes confirmados."""
    modelo = IsolationForest(n_estimators=300, max_samples=4096, random_state=seed, n_jobs=-1)
    modelo.fit(train[FEATURES_NUM])
    return modelo


def score_isolation_forest(modelo: IsolationForest, df: pd.DataFrame) -> np.ndarray:
    return -modelo.score_samples(df[FEATURES_NUM])  # mayor = más anómalo


def entrenar_gradient_boosting(train: pd.DataFrame, seed: int = 42) -> HistGradientBoostingClassifier:
    """Aprende de fraudes ya confirmados. El fraude es <1 % de los datos, así que se
    repondera la clase positiva para que el modelo no aprenda a decir siempre 'legítimo'."""
    modelo = HistGradientBoostingClassifier(
        max_iter=400, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
        class_weight="balanced", categorical_features="from_dtype",
        early_stopping=True, validation_fraction=0.15, n_iter_no_change=30, random_state=seed,
    )
    modelo.fit(train[FEATURES], train["es_fraude"])
    return modelo


def score_gradient_boosting(modelo: HistGradientBoostingClassifier, df: pd.DataFrame) -> np.ndarray:
    return modelo.predict_proba(df[FEATURES])[:, 1]
