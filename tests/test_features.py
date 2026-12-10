"""Pruebas de las variables: que no miren el futuro y que midan lo que dicen."""
import pandas as pd

from fraude.evaluar import alertas_por_presupuesto
from fraude.features import FEATURES, construir_features
from fraude.generar_datos import generar


def _base(n=4):
    return pd.DataFrame([dict(
        tx_id=f"X{i}", ts=pd.Timestamp("2026-08-01 10:00") + pd.Timedelta(days=i), cliente_id="C1",
        tarjeta_id="T1", monto_clp=10_000, comercio_id="M1", categoria="supermercado", canal="presencial",
        dispositivo_id="POS", ciudad="Santiago", pais="CL", lat=-33.45, lon=-70.66, es_fraude=0,
    ) for i in range(n)])


def test_sin_fuga_de_datos():
    """Cambiar una transacción futura no debe alterar las variables de las anteriores."""
    df = _base()
    a = construir_features(df)
    df.loc[3, ["monto_clp", "lat", "lon", "comercio_id"]] = [9_000_000, 40.4, -3.7, "M_NUEVO"]
    b = construir_features(df)
    cols = [c for c in FEATURES if c != "categoria"]
    pd.testing.assert_frame_equal(a.loc[:2, cols], b.loc[:2, cols])


def test_comercio_nuevo_y_monto_atipico():
    df = _base(5)
    df.loc[4, ["comercio_id", "monto_clp"]] = ["M2", 500_000]
    f = construir_features(df)
    assert f.loc[4, "comercio_nuevo"] == 1
    assert f.loc[1, "comercio_nuevo"] == 0
    assert f.loc[4, "monto_vs_hist"] > 3


def test_velocidad_de_desplazamiento():
    df = _base(2)
    df.loc[1, ["ts", "lat", "lon"]] = [pd.Timestamp("2026-08-01 11:00"), 40.42, -3.70]
    f = construir_features(df)
    assert f.loc[1, "velocidad_kmh"] > 5_000


def test_generador_reproducible_y_con_fraude():
    a, b = generar(60, prop_victimas=0.3, seed=7), generar(60, prop_victimas=0.3, seed=7)
    pd.testing.assert_frame_equal(a, b)
    assert a["es_fraude"].sum() > 0
    assert set(a.loc[a.es_fraude == 1, "tipo_fraude"]) <= {
        "card_testing", "account_takeover", "clonacion", "compra_atipica"}


def test_presupuesto_de_alertas():
    import numpy as np
    alerta = alertas_por_presupuesto(np.arange(1000, dtype=float), 0.01)
    assert alerta.sum() == 10 and alerta[-10:].all()
