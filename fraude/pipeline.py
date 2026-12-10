"""Pipeline completo: datos → reglas SQL → features → modelos → evaluación → reportes.

Uso:
    python -m fraude.pipeline                 # dataset completo (3.000 clientes, ~375 mil tx)
    python -m fraude.pipeline --clientes 400  # versión rápida (la usa el CI)
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.inspection import permutation_importance  # noqa: E402
from sklearn.metrics import precision_recall_curve  # noqa: E402

from .evaluar import alertas_por_presupuesto, deteccion_por_tipo, metricas  # noqa: E402
from .features import FEATURES, construir_features  # noqa: E402
from .generar_datos import generar  # noqa: E402
from .modelo import (entrenar_gradient_boosting, entrenar_isolation_forest,  # noqa: E402
                     score_gradient_boosting, score_isolation_forest, split_temporal)
from .reglas import REGLAS, aplicar_reglas  # noqa: E402

PRESUPUESTO = 0.005  # el equipo revisa el 0,5 % de las transacciones
COLORES = {"Reglas SQL": "#257de0", "Isolation Forest": "#f47230", "Gradient Boosting": "#00a888"}
TEXTO, TEXTO_2, GRILLA = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRILLA, "axes.labelcolor": TEXTO_2,
    "xtick.color": TEXTO_2, "ytick.color": TEXTO_2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left", "figure.dpi": 150,
})


NOMBRES_TIPO = {"account_takeover": "Robo de cuenta", "card_testing": "Card testing",
                "clonacion": "Clonación", "compra_atipica": "Compra atípica"}


def _n(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def _pct(x: float) -> str:
    return f"{x:.1%}".replace(".", ",")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clientes", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--reportes", default="reports")
    a = ap.parse_args()
    rep = Path(a.reportes)
    (rep / "figuras").mkdir(parents=True, exist_ok=True)
    Path("data").mkdir(exist_ok=True)

    print("1/5 Generando transacciones sintéticas…")
    tx = generar(a.clientes, seed=a.seed)
    tx.to_csv("data/transacciones.csv", index=False)

    print("2/5 Ejecutando reglas SQL y construyendo variables…")
    reglas = aplicar_reglas(tx)
    df = construir_features(tx).merge(reglas.drop(columns="velocidad_kmh"), on="tx_id")
    train, test = split_temporal(df)

    print("3/5 Entrenando modelos (split temporal)…")
    iforest = entrenar_isolation_forest(train, a.seed)
    gbm = entrenar_gradient_boosting(train, a.seed)

    scores = {
        # Las reglas ordenan por cantidad de reglas activadas y, a igualdad, por monto.
        "Reglas SQL": test["n_reglas"].to_numpy() + test["monto_log"].to_numpy() / 100,
        "Isolation Forest": score_isolation_forest(iforest, test),
        "Gradient Boosting": score_gradient_boosting(gbm, test),
    }

    print("4/5 Evaluando…")
    filas, por_tipo = [], {}
    alerta_reglas = test["n_reglas"].to_numpy() > 0
    filas.append({"Método": "Reglas SQL (todas sus alertas)", **metricas(test, scores["Reglas SQL"], alerta_reglas)})
    for nombre, s in scores.items():
        alerta = alertas_por_presupuesto(s, PRESUPUESTO)
        filas.append({"Método": f"{nombre} (top {_pct(PRESUPUESTO)})", **metricas(test, s, alerta)})
        por_tipo[nombre] = deteccion_por_tipo(test, alerta)
    tabla = pd.DataFrame(filas)

    # Precisión de cada regla por separado (en todo el período).
    det_reglas = pd.DataFrame([{
        "Regla": r, "Alertas": int(df[r].sum()),
        "Precisión": df.loc[df[r] == 1, "es_fraude"].mean() if df[r].any() else 0.0,
        "Recall (tx)": df.loc[df["es_fraude"] == 1, r].mean(),
    } for r in REGLAS])

    # Importancia por permutación: cuánto cae el PR-AUC al desordenar cada variable.
    muestra = pd.concat([test[test.es_fraude == 1],
                         test[test.es_fraude == 0].sample(min(20_000, (test.es_fraude == 0).sum()), random_state=1)])
    imp = permutation_importance(gbm, muestra[FEATURES], muestra["es_fraude"], scoring="average_precision",
                                 n_repeats=5, random_state=a.seed, n_jobs=-1)
    importancia = pd.Series(imp.importances_mean, index=FEATURES).sort_values(ascending=False)

    print("5/5 Escribiendo reportes…")
    _graficos(test, scores, por_tipo, importancia, rep / "figuras")
    _reporte_md(tx, train, test, tabla, det_reglas, por_tipo, importancia, rep / "metricas.md")

    # Alertas para el dashboard (Power BI / Excel): top del modelo + todo lo que marcan las reglas.
    test = test.assign(score_modelo=scores["Gradient Boosting"].round(4),
                       alerta_modelo=alertas_por_presupuesto(scores["Gradient Boosting"], PRESUPUESTO).astype(int))
    cols = ["tx_id", "ts", "tarjeta_id", "monto_clp", "categoria", "canal", "ciudad", "pais",
            "score_modelo", "alerta_modelo", "n_reglas", "reglas_activadas", "es_fraude", "tipo_fraude"]
    alertas = test[(test.alerta_modelo == 1) | (test.n_reglas > 0)][cols].sort_values("score_modelo", ascending=False)
    alertas.to_csv(rep / "alertas_octubre.csv", index=False)
    print(tabla.to_string(index=False))
    print(f"\nReportes en {rep}/")


def _graficos(test, scores, por_tipo, importancia, carpeta: Path) -> None:
    y = test["es_fraude"].to_numpy()

    # 1. Curvas precisión-recall
    fig, ax = plt.subplots(figsize=(7, 4.6))
    for nombre, s in scores.items():
        p, r, _ = precision_recall_curve(y, s)
        ax.plot(r, p, lw=2, color=COLORES[nombre], label=nombre)
    ax.axhline(y.mean(), color=TEXTO_2, lw=1, ls="--")
    ax.text(0.01, y.mean() + 0.02, f"Azar ({_pct(y.mean())} de fraude)", ha="left", color=TEXTO_2, fontsize=8)
    ax.set(xlabel="Recall (fraudes detectados)", ylabel="Precisión (alertas correctas)", xlim=(0, 1), ylim=(0, 1.02))
    ax.set_title("Precisión vs. recall en octubre (datos no vistos)")
    ax.grid(color=GRILLA, lw=0.6)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0.3, 0.22))
    fig.tight_layout()
    fig.savefig(carpeta / "curvas_precision_recall.png")
    plt.close(fig)

    # 2. Episodios detectados por tipo de fraude
    tipos = sorted(set().union(*[s.index for s in por_tipo.values()]))
    x = np.arange(len(tipos))
    w = 0.26
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    for i, (nombre, serie) in enumerate(por_tipo.items()):
        vals = serie.reindex(tipos).fillna(0).to_numpy()
        bars = ax.bar(x + (i - 1) * w, vals, w - 0.03, color=COLORES[nombre], label=nombre)
        for b_, v in zip(bars, vals):
            ax.text(b_.get_x() + b_.get_width() / 2, v + 0.015, f"{v:.0%}", ha="center", fontsize=7.5, color=TEXTO)
    ax.set_xticks(x, [NOMBRES_TIPO.get(t, t) for t in tipos])
    ax.set_ylim(0, 1.12)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title(f"Episodios detectados por tipo (revisando el {_pct(PRESUPUESTO)} de las tx)")
    ax.grid(axis="y", color=GRILLA, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    fig.tight_layout()
    fig.savefig(carpeta / "deteccion_por_tipo.png")
    plt.close(fig)

    # 3. Monto protegido según el tamaño del equipo de revisión
    presupuestos = [0.001, 0.0025, 0.005, 0.01, 0.02]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for nombre, s in scores.items():
        vals = [metricas(test, s, alertas_por_presupuesto(s, b))["Monto protegido"] for b in presupuestos]
        ax.plot([b * 100 for b in presupuestos], vals, marker="o", ms=5, lw=2, color=COLORES[nombre], label=nombre)
    ax.set(xlabel="% de transacciones revisadas", ylabel="Monto de fraude protegido", ylim=(0, 1.05))
    ax.set_xticks([b * 100 for b in presupuestos], [_pct(b) for b in presupuestos])
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title("Plata protegida vs. carga de revisión")
    ax.grid(color=GRILLA, lw=0.6)
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(carpeta / "monto_protegido.png")
    plt.close(fig)

    # 4. Importancia de variables
    top = importancia.head(12)[::-1]
    fig, ax = plt.subplots(figsize=(7, 4.6))
    ax.barh(top.index, top.values, color=COLORES["Gradient Boosting"], height=0.62)
    ax.set_title("Variables que más pesan en el modelo")
    ax.set_xlabel("Caída del PR-AUC al desordenar la variable")
    ax.grid(axis="x", color=GRILLA, lw=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(carpeta / "importancia_variables.png")
    plt.close(fig)


def _reporte_md(tx, train, test, tabla, det_reglas, por_tipo, importancia, ruta: Path) -> None:
    def fmt(t: pd.DataFrame) -> str:
        t = t.copy()
        for c in t.columns:
            if c in ("PR-AUC",):
                t[c] = t[c].map(lambda v: f"{v:.3f}".replace(".", ","))
            elif t[c].dtype.kind == "f":
                t[c] = t[c].map(_pct)
        return t.to_markdown(index=False)

    tipos = pd.DataFrame(por_tipo).map(_pct)
    tipos.index = [NOMBRES_TIPO.get(i, i) for i in tipos.index]
    md = f"""# Resultados

> Generado automáticamente por `python -m fraude.pipeline`. Datos sintéticos.

- Transacciones: **{_n(len(tx))}** ({_n(int(tx.es_fraude.sum()))} fraudulentas, {_pct(tx.es_fraude.mean())})
- Entrenamiento: agosto–septiembre ({_n(len(train))} tx) · Prueba: octubre ({_n(len(test))} tx, \
{int(test.es_fraude.sum())} fraudulentas en {test.loc[test.es_fraude == 1, 'episodio_id'].nunique()} episodios)
- Presupuesto de revisión: **{_pct(PRESUPUESTO)}** de las transacciones (≈ {int(len(test) * PRESUPUESTO)} alertas en el mes)

## Comparación de métodos (octubre)

{fmt(tabla)}

**Cómo leerla:** *Precisión* = alertas que eran fraude. *Episodios detectados* = ataques con al menos
una alerta. *Monto protegido* = fraude que se evita si la tarjeta se bloquea en la primera alerta.

## Detección por tipo de fraude (episodios con al menos una alerta)

{tipos.to_markdown()}

## Reglas por separado (todo el período)

{fmt(det_reglas)}

## Variables más importantes del modelo

{importancia.head(10).map(lambda v: f"{v:.3f}".replace(".", ",")).to_frame("Caída de PR-AUC").to_markdown()}

![Curvas](figuras/curvas_precision_recall.png)
![Por tipo](figuras/deteccion_por_tipo.png)
![Monto protegido](figuras/monto_protegido.png)
![Importancia](figuras/importancia_variables.png)
"""
    ruta.write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
