"""Generador de transacciones sintéticas de tarjetas con fraude etiquetado.

Simula clientes chilenos con hábitos propios (ciudad, comercios frecuentes, montos,
horarios, dispositivos) y les inyecta cuatro patrones de fraude conocidos:

- card_testing:      ráfaga de micro-compras online para probar la tarjeta y luego compras grandes.
- account_takeover:  robo de credenciales: dispositivo nuevo, de madrugada, montos altos en
                     gift cards / billeteras digitales.
- clonacion:         uso presencial en otra ciudad o país al poco rato de una compra legítima
                     ("viaje imposible").
- compra_atipica:    una sola compra online muy por sobre el gasto habitual del cliente.

También agrega "ruido legítimo" que se parece al fraude (viajes reales, cambio de celular,
compras grandes ocasionales, cobros online desde la ciudad de origen durante un viaje) para
que el problema no sea trivial y las reglas tengan falsos positivos, como en la realidad.

Los datos son 100 % sintéticos: no hay información de personas reales.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

INICIO = pd.Timestamp("2026-08-01")
DIAS = 90

# Ciudad: (lat, lon, país, peso como ciudad de residencia)
CIUDADES = {
    "Santiago": (-33.45, -70.66, "CL", 0.55),
    "Valparaíso": (-33.05, -71.62, "CL", 0.08),
    "Concepción": (-36.83, -73.05, "CL", 0.08),
    "La Serena": (-29.90, -71.25, "CL", 0.05),
    "Antofagasta": (-23.65, -70.40, "CL", 0.05),
    "Temuco": (-38.74, -72.60, "CL", 0.05),
    "Rancagua": (-34.17, -70.74, "CL", 0.05),
    "Puerto Montt": (-41.47, -72.94, "CL", 0.04),
    "Iquique": (-20.21, -70.15, "CL", 0.03),
    "Punta Arenas": (-53.16, -70.91, "CL", 0.02),
    "Buenos Aires": (-34.60, -58.38, "AR", 0.0),
    "Lima": (-12.05, -77.04, "PE", 0.0),
    "Miami": (25.76, -80.19, "US", 0.0),
    "Madrid": (40.42, -3.70, "ES", 0.0),
    "São Paulo": (-23.55, -46.63, "BR", 0.0),
}
NACIONALES = [c for c, v in CIUDADES.items() if v[2] == "CL"]
EXTRANJERAS = [c for c, v in CIUDADES.items() if v[2] != "CL"]

# Categoría: (monto mediano CLP, dispersión log-normal, prob. de ser online, peso en gasto legítimo)
CATEGORIAS = {
    "supermercado": (25_000, 0.7, 0.10, 0.22),
    "restaurante": (18_000, 0.6, 0.05, 0.15),
    "transporte": (3_500, 0.6, 0.60, 0.14),
    "combustible": (35_000, 0.4, 0.00, 0.08),
    "farmacia": (12_000, 0.7, 0.10, 0.07),
    "retail_vestuario": (40_000, 0.8, 0.30, 0.10),
    "electronica": (150_000, 0.9, 0.40, 0.03),
    "servicios_digitales": (8_000, 0.6, 1.00, 0.12),
    "viajes": (180_000, 0.8, 1.00, 0.02),
    "gift_cards": (40_000, 0.6, 1.00, 0.02),
    "billeteras_digitales": (50_000, 0.8, 1.00, 0.05),
}
CAT_NOMBRES = list(CATEGORIAS)
CAT_PESOS = np.array([v[3] for v in CATEGORIAS.values()])
CAT_PESOS = CAT_PESOS / CAT_PESOS.sum()
COMERCIOS_POR_CIUDAD_CAT = 25


def _id_comercio(ciudad: str, cat: str, n: int) -> str:
    return f"M{list(CIUDADES).index(ciudad):02d}{CAT_NOMBRES.index(cat):02d}{n:03d}"


@dataclass
class Perfil:
    cliente: str
    tarjeta: str
    ciudad: str
    tasa_diaria: float
    escala_monto: float
    favoritos: dict  # categoría -> lista de comercios frecuentes
    dispositivos: list
    noctambulo: bool


def _perfil(i: int, rng: np.random.Generator) -> Perfil:
    ciudades = NACIONALES
    pesos = np.array([CIUDADES[c][3] for c in ciudades])
    ciudad = rng.choice(ciudades, p=pesos / pesos.sum())
    favoritos = {
        cat: [_id_comercio(ciudad, cat, int(n)) for n in rng.choice(COMERCIOS_POR_CIUDAD_CAT, 3, replace=False)]
        for cat in CAT_NOMBRES
    }
    return Perfil(
        cliente=f"C{i:05d}",
        tarjeta=f"T{i:05d}",
        ciudad=ciudad,
        tasa_diaria=float(rng.gamma(2.0, 0.6)) + 0.2,
        escala_monto=float(rng.lognormal(0, 0.45)),
        favoritos=favoritos,
        dispositivos=[f"D{i:05d}a"],
        noctambulo=bool(rng.random() < 0.08),
    )


def _hora(rng: np.random.Generator, noctambulo: bool, n: int) -> np.ndarray:
    """Hora del día (fraccional). La mayoría compra entre 8 y 22 h."""
    centro = 20.0 if noctambulo else 14.5
    horas = rng.normal(centro, 3.8, n)
    return np.mod(horas, 24)


def _ubicacion(ciudad: str, rng: np.random.Generator) -> tuple[float, float]:
    lat, lon = CIUDADES[ciudad][:2]
    return lat + rng.normal(0, 0.03), lon + rng.normal(0, 0.03)


def _fila(p: Perfil, ts, cat, comercio, monto, canal, disp, ciudad, rng, fraude=0, tipo="", episodio=""):
    lat, lon = _ubicacion(ciudad, rng)
    return dict(
        ts=ts, cliente_id=p.cliente, tarjeta_id=p.tarjeta, monto_clp=int(round(monto, -1)),
        comercio_id=comercio, categoria=cat, canal=canal, dispositivo_id=disp,
        ciudad=ciudad, pais=CIUDADES[ciudad][2], lat=round(lat, 4), lon=round(lon, 4),
        es_fraude=fraude, tipo_fraude=tipo, episodio_id=episodio,
    )


def _monto(cat: str, escala: float, rng: np.random.Generator) -> float:
    mediana, sigma, _, _ = CATEGORIAS[cat]
    return max(500.0, rng.lognormal(np.log(mediana * escala), sigma))


def _transacciones_legitimas(p: Perfil, rng: np.random.Generator) -> list[dict]:
    filas = []
    n = rng.poisson(p.tasa_diaria * DIAS)
    dias = np.sort(rng.uniform(0, DIAS, n).astype(int))
    horas = _hora(rng, p.noctambulo, n)
    ts = INICIO + pd.to_timedelta(dias, "D") + pd.to_timedelta(horas, "h")

    # Viaje legítimo (10 % de clientes): unos días en otra ciudad, a veces en el extranjero.
    viaje = None
    if rng.random() < 0.10:
        destino = rng.choice(EXTRANJERAS) if rng.random() < 0.3 else rng.choice([c for c in NACIONALES if c != p.ciudad])
        ini = INICIO + pd.Timedelta(days=int(rng.integers(5, DIAS - 12)))
        viaje = (ini, ini + pd.Timedelta(days=int(rng.integers(3, 10))), destino)

    # Cambio de celular legítimo (10 % de clientes).
    cambio_cel = INICIO + pd.Timedelta(days=int(rng.integers(10, DIAS))) if rng.random() < 0.10 else None
    if cambio_cel is not None:
        p.dispositivos.append(p.dispositivos[0][:-1] + "b")

    for t in ts:
        cat = rng.choice(CAT_NOMBRES, p=CAT_PESOS)
        online = rng.random() < CATEGORIAS[cat][2]
        ciudad = p.ciudad
        en_viaje = viaje is not None and viaje[0] <= t <= viaje[1]
        if en_viaje:
            # Durante un viaje, los cobros online recurrentes siguen "saliendo" de la ciudad de origen.
            ciudad = p.ciudad if (online and rng.random() < 0.25) else viaje[2]
        if en_viaje and ciudad != p.ciudad:
            comercio = _id_comercio(ciudad, cat, int(rng.integers(COMERCIOS_POR_CIUDAD_CAT)))
        elif rng.random() < 0.8:
            comercio = rng.choice(p.favoritos[cat])
        else:
            comercio = _id_comercio(p.ciudad, cat, int(rng.integers(COMERCIOS_POR_CIUDAD_CAT)))
        monto = _monto(cat, p.escala_monto, rng)
        if rng.random() < 0.02:  # compra grande ocasional (un televisor, un pasaje)
            monto *= rng.uniform(3, 8)
        disp = "POS"
        if online:
            disp = p.dispositivos[-1] if (cambio_cel is not None and t >= cambio_cel) else p.dispositivos[0]
        filas.append(_fila(p, t, cat, comercio, monto, "online" if online else "presencial", disp, ciudad, rng))
    return filas


def _episodio_fraude(p: Perfil, tipo: str, episodio: str, legit: list[dict], rng: np.random.Generator) -> list[dict]:
    filas = []
    disp_fraude = f"DX{rng.integers(10**6):06d}"
    t0 = INICIO + pd.Timedelta(days=float(rng.uniform(6, DIAS - 1)))
    nuevo = lambda cat, ciudad: _id_comercio(ciudad, cat, int(rng.integers(COMERCIOS_POR_CIUDAD_CAT)))  # noqa: E731

    if tipo == "card_testing":
        ciudad = rng.choice(EXTRANJERAS) if rng.random() < 0.6 else "Santiago"
        t = t0
        for _ in range(int(rng.integers(4, 13))):
            t += pd.Timedelta(seconds=float(rng.uniform(20, 150)))
            cat = rng.choice(["servicios_digitales", "gift_cards"])
            filas.append(_fila(p, t, cat, nuevo(cat, ciudad), rng.uniform(500, 3_000), "online",
                               disp_fraude, ciudad, rng, 1, tipo, episodio))
        for _ in range(int(rng.integers(1, 3))):
            t += pd.Timedelta(minutes=float(rng.uniform(5, 90)))
            cat = rng.choice(["electronica", "gift_cards", "billeteras_digitales"])
            filas.append(_fila(p, t, cat, nuevo(cat, ciudad), rng.uniform(150_000, 900_000), "online",
                               disp_fraude, ciudad, rng, 1, tipo, episodio))

    elif tipo == "account_takeover":
        ciudad = rng.choice(EXTRANJERAS) if rng.random() < 0.5 else "Santiago"
        t = t0.normalize() + pd.Timedelta(hours=float(rng.uniform(0.5, 5.5)))
        for _ in range(int(rng.integers(1, 5))):
            cat = rng.choice(["gift_cards", "billeteras_digitales", "electronica"], p=[0.4, 0.4, 0.2])
            filas.append(_fila(p, t, cat, nuevo(cat, ciudad), rng.uniform(250_000, 2_000_000), "online",
                               disp_fraude, ciudad, rng, 1, tipo, episodio))
            t += pd.Timedelta(minutes=float(rng.uniform(3, 60)))

    elif tipo == "clonacion":
        # Se ancla a una compra presencial legítima real y aparece lejos al poco rato.
        presenciales = [f for f in legit if f["canal"] == "presencial" and f["ts"] > INICIO + pd.Timedelta(days=6)]
        if presenciales:
            t0 = presenciales[int(rng.integers(len(presenciales)))]["ts"]
        lejos = [c for c in CIUDADES if c != p.ciudad and c not in ("Rancagua", "Valparaíso")]
        ciudad = rng.choice(lejos)
        t = t0 + pd.Timedelta(minutes=float(rng.uniform(20, 180)))
        for _ in range(int(rng.integers(2, 7))):
            cat = rng.choice(["electronica", "retail_vestuario", "combustible", "supermercado"])
            filas.append(_fila(p, t, cat, nuevo(cat, ciudad), _monto(cat, 1.0, rng) * rng.uniform(1.5, 4),
                               "presencial", "POS", ciudad, rng, 1, tipo, episodio))
            t += pd.Timedelta(minutes=float(rng.uniform(10, 240)))

    elif tipo == "compra_atipica":
        cat = rng.choice(["electronica", "viajes", "retail_vestuario"])
        disp = disp_fraude if rng.random() < 0.5 else p.dispositivos[0]
        gasto_tipico = np.median([f["monto_clp"] for f in legit]) if legit else 20_000
        filas.append(_fila(p, t0, cat, nuevo(cat, p.ciudad), gasto_tipico * rng.uniform(6, 20), "online",
                           disp, p.ciudad, rng, 1, tipo, episodio))
    return filas


TIPOS_FRAUDE = ["card_testing", "account_takeover", "clonacion", "compra_atipica"]
PESOS_FRAUDE = [0.30, 0.25, 0.25, 0.20]


def generar(n_clientes: int = 3000, prop_victimas: float = 0.08, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    filas: list[dict] = []
    n_ep = 0
    for i in range(n_clientes):
        p = _perfil(i, rng)
        legit = _transacciones_legitimas(p, rng)
        filas.extend(legit)
        if rng.random() < prop_victimas:
            n_ep += 1
            tipo = rng.choice(TIPOS_FRAUDE, p=PESOS_FRAUDE)
            filas.extend(_episodio_fraude(p, tipo, f"E{n_ep:04d}", legit, rng))

    df = pd.DataFrame(filas).sort_values(["ts", "tarjeta_id"]).reset_index(drop=True)
    df["ts"] = df["ts"].dt.floor("s")
    df.insert(0, "tx_id", [f"TX{i:07d}" for i in range(len(df))])
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--clientes", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--salida", default="data/transacciones.csv")
    a = ap.parse_args()
    df = generar(a.clientes, seed=a.seed)
    Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.salida, index=False)
    print(f"{len(df):,} transacciones · {df.es_fraude.sum():,} fraudulentas "
          f"({df.es_fraude.mean():.2%}) · {df.episodio_id.replace('', np.nan).nunique()} episodios → {a.salida}")


if __name__ == "__main__":
    main()
