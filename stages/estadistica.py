"""Etapa de estadistica descriptiva, valores atipicos y suavizado con media movil."""

import numpy as np
import pandas as pd

from models.experimento import Experimento
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


VENTANA_SUAVIZADO_K = 5


class AnalisisEstadistico(EtapaPipeline[list[Experimento], list[Experimento]]):
    """Calcula estadisticas de velocidad, marca valores atipicos y aplica media movil."""

    def __init__(self, ventana_k: int = VENTANA_SUAVIZADO_K) -> None:
        self.ventana_k = max(1, int(ventana_k))

    def ejecutar(self, experimentos: list[Experimento], contexto: ContextoPipeline) -> list[Experimento]:
        """Calcula las estadisticas, atipicos y velocidad suavizada de cada experimento."""
        for experimento in experimentos:
            df = experimento.df_tramos
            if df is None or df.empty:
                experimento.estadisticas_velocidad = {}
                experimento.df_atipicos = pd.DataFrame()
                continue

            # sacamos la serie de velocidades y calculamos cuartiles e IQR
            serie_vel = df["velocidad_m_s"].dropna()
            q1 = float(serie_vel.quantile(0.25))
            q3 = float(serie_vel.quantile(0.75))
            iqr = q3 - q1
            limite_inf = q1 - 1.5 * iqr
            limite_sup = q3 + 1.5 * iqr

            # guardamos todos los indicadores estadisticos
            experimento.estadisticas_velocidad = {
                "n_tramos": int(len(serie_vel)),
                "media_m_s": float(serie_vel.mean()),
                "mediana_m_s": float(serie_vel.median()),
                "minimo_m_s": float(serie_vel.min()),
                "maximo_m_s": float(serie_vel.max()),
                "varianza_m2_s2": float(serie_vel.var(ddof=1)) if len(serie_vel) > 1 else 0.0,
                "desviacion_estandar_m_s": float(serie_vel.std(ddof=1)) if len(serie_vel) > 1 else 0.0,
                "q1_m_s": q1,
                "q3_m_s": q3,
                "iqr_m_s": iqr,
                "percentil_10_m_s": float(serie_vel.quantile(0.10)),
                "percentil_90_m_s": float(serie_vel.quantile(0.90)),
                "limite_inferior_iqr_m_s": limite_inf,
                "limite_superior_iqr_m_s": limite_sup,
            }

            # marcamos los valores atipicos con la regla 1.5 * IQR (sin borrarlos)
            mascara_atipica = (df["velocidad_m_s"] < limite_inf) | (df["velocidad_m_s"] > limite_sup)
            df_1 = df.copy()
            df_1["es_atipico_iqr"] = mascara_atipica
            df_1["tipo_atipico"] = np.where(
                df_1["velocidad_m_s"] > limite_sup,
                "alto_extremo",
                np.where(df_1["velocidad_m_s"] < limite_inf, "bajo_extremo", "normal"),
            )

            # ordenamos por peaton y frame, y sacamos la media movil por separado
            df_1 = df_1.sort_values(["id_peaton", "frame"]).reset_index(drop=True)
            df_1["velocidad_suavizada_m_s"] = (
                df_1.groupby("id_peaton")["velocidad_m_s"]
                .transform(lambda serie: serie.rolling(window=self.ventana_k, min_periods=1).mean())
            )
            df_1["ventana_k"] = self.ventana_k

            experimento.df_tramos = df_1
            experimento.df_atipicos = df_1.loc[df_1["es_atipico_iqr"]].copy()
            experimento.estadisticas_velocidad["cantidad_atipicos"] = int(len(experimento.df_atipicos))
            experimento.estadisticas_velocidad["porcentaje_atipicos"] = (
                100.0 * len(experimento.df_atipicos) / len(df_1) if len(df_1) > 0 else 0.0
            )
        return experimentos
