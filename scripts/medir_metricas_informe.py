"""Mide métricas adicionales del pipeline para el informe sin modificar results/ base."""

from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from pipeline.contexto import ContextoPipeline
from stages import (
    AnalisisEstadistico,
    AnalisisIndividual,
    CargaExperimentos,
    ModeladoPeatonal,
    PreparacionTrayectorias,
)


def main() -> None:
    contexto = ContextoPipeline(Path("data"), Path("results"))
    exps = CargaExperimentos().ejecutar(None, contexto)
    exps = PreparacionTrayectorias().ejecutar(exps, contexto)

    ind = AnalisisIndividual()
    exps = ind.ejecutar(exps, contexto)
    df_bench = ind.ultimo_benchmark

    exps = AnalisisEstadistico(ventana_k=5).ejecutar(exps, contexto)
    exps = ModeladoPeatonal().ejecutar(exps, contexto)

    filas_extra = []
    for exp in exps:
        df_t = exp.df_tramos
        df_p = exp.df_espaciamiento

        # 1. Aceleración tangencial
        acc = df_t["aceleracion_tangencial_m_s2"].dropna()

        # 2. Comparación de ventanas de suavizado k = 3, 5, 15
        stds_k = {}
        for k in (3, 5, 15):
            suav = df_t.groupby("id_peaton")["velocidad_m_s"].transform(
                lambda s: s.rolling(window=k, min_periods=1).mean()
            )
            stds_k[f"std_suav_k{k}"] = float(suav.std(ddof=1))

        # 3. Espaciamiento medio s10 y correlación de Spearman (s10 vs v)
        s_mean = float(df_p["espaciamiento_s10_m"].mean())
        s_med = float(df_p["espaciamiento_s10_m"].median())
        rho_sp, p_sp = spearmanr(df_p["espaciamiento_s10_m"], df_p["velocidad_m_s"])

        # 4. Varianza de velocidad en train (75%) vs test (25%)
        corte = df_p["frame"].quantile(0.75)
        v_tr = df_p.loc[df_p["frame"] <= corte, "velocidad_m_s"]
        v_te = df_p.loc[df_p["frame"] > corte, "velocidad_m_s"]

        filas_extra.append({
            "experimento": exp.nombre,
            "acc_media_m_s2": float(acc.mean()),
            "acc_std_m_s2": float(acc.std(ddof=1)),
            "acc_p95_abs_m_s2": float(np.percentile(np.abs(acc), 95)),
            "std_cruda": float(df_t["velocidad_m_s"].std(ddof=1)),
            **stds_k,
            "s10_media_m": s_mean,
            "s10_mediana_m": s_med,
            "spearman_r": float(rho_sp),
            "spearman_p": float(p_sp),
            "var_v_train": float(v_tr.var(ddof=1)),
            "var_v_test": float(v_te.var(ddof=1)),
        })

    df_extra = pd.DataFrame(filas_extra)
    Path("results").mkdir(exist_ok=True)
    df_bench.to_csv("results/benchmark_tiempos.csv", index=False)
    df_extra.to_csv("results/metricas_extra_informe.csv", index=False)

    print("\n=== BENCHMARK LAB 1 vs NUMPY ===")
    print(df_bench.to_string(index=False))
    print("\n=== METRICAS EXTRA INFORME ===")
    print(df_extra.to_string(index=False))


if __name__ == "__main__":
    main()
