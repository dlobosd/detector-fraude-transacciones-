"""Pruebas del motor de reglas con casos armados a mano."""
import pandas as pd
import pytest

from fraude.reglas import aplicar_reglas, haversine_km


def _tx(i, ts, monto, tarjeta="T1", canal="presencial", disp="POS", cat="supermercado",
        lat=-33.45, lon=-70.66, pais="CL"):
    return dict(tx_id=f"X{i}", tarjeta_id=tarjeta, ts=ts, monto_clp=monto, categoria=cat, canal=canal,
                dispositivo_id=disp, pais=pais, lat=lat, lon=lon)


def _correr(filas):
    return aplicar_reglas(pd.DataFrame(filas)).set_index("tx_id")


def test_haversine_santiago_concepcion():
    assert haversine_km(-33.45, -70.66, -36.83, -73.05) == pytest.approx(433, abs=10)


def test_velocidad_cinco_compras_en_diez_minutos():
    filas = [_tx(i, f"2026-08-01 10:0{i}:00", 1_000) for i in range(5)]
    r = _correr(filas)
    assert r.loc["X4", "r1_velocidad"] == 1
    assert r.loc["X3", "r1_velocidad"] == 0  # la cuarta todavía no cumple


def test_card_testing_micro_montos_y_luego_compra_grande():
    filas = [_tx(i, f"2026-08-01 10:0{i}:00", 900, canal="online", disp="D1") for i in range(3)]
    filas.append(_tx(9, "2026-08-01 10:20:00", 400_000, canal="online", disp="D1"))
    assert _correr(filas).loc["X9", "r2_card_testing"] == 1


def test_viaje_imposible_santiago_a_madrid_en_una_hora():
    filas = [_tx(1, "2026-08-01 10:00:00", 20_000),
             _tx(2, "2026-08-01 11:00:00", 20_000, lat=40.42, lon=-3.70, pais="ES")]
    r = _correr(filas)
    assert r.loc["X2", "r3_viaje_imposible"] == 1
    assert r.loc["X1", "r3_viaje_imposible"] == 0


def test_viaje_posible_no_alerta():
    # Santiago → Concepción en 8 horas es perfectamente posible en bus.
    filas = [_tx(1, "2026-08-01 08:00:00", 20_000),
             _tx(2, "2026-08-01 16:00:00", 20_000, lat=-36.83, lon=-73.05)]
    assert _correr(filas).loc["X2", "r3_viaje_imposible"] == 0


def test_dispositivo_nuevo_monto_alto():
    filas = [_tx(1, "2026-08-01 10:00:00", 15_000, canal="online", disp="D1"),
             _tx(2, "2026-08-02 03:00:00", 500_000, canal="online", disp="DX9", cat="gift_cards")]
    r = _correr(filas)
    assert r.loc["X2", "r4_dispositivo_nuevo"] == 1
    assert r.loc["X2", "r6_madrugada_alto_riesgo"] == 1
    assert r.loc["X2", "n_reglas"] >= 2


def test_reglas_son_por_tarjeta():
    # Cinco compras en 10 minutos repartidas en cinco tarjetas distintas no son "velocidad".
    filas = [_tx(i, f"2026-08-01 10:0{i}:00", 1_000, tarjeta=f"T{i}") for i in range(5)]
    assert _correr(filas)["r1_velocidad"].sum() == 0
