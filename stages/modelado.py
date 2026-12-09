"""Etapa de espaciamiento a vecinos cercanos (K=10) y ajuste de modelos con SciPy."""

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit
from scipy.spatial import cKDTree

from models.experimento import Experimento
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


K_VECINOS = 10


def modelo_lineal(s: np.ndarray, a: float, b: float) -> np.ndarray:
    """Formula del modelo lineal: v(s) = a + b * s."""
    return a + b * s


def modelo_weidmann(s: np.ndarray, v0: float, t_sep: float, l_peaton: float) -> np.ndarray:
    """Formula de Weidmann: v(s) = v0 * (1 - exp((l - s) / (v0 * T)))."""
    exponente = np.clip((l_peaton - s) / np.maximum(v0 * t_sep, 1e-6), -50.0, 50.0)
    return v0 * (1.0 - np.exp(exponente))


class ModeladoPeatonal(EtapaPipeline[list[Experimento], list[Experimento]]):
    """Calcula el espaciamiento medio K=10 y ajusta los modelos lineal y de Weidmann."""

    def ejecutar(self, experimentos: list[Experimento], contexto: ContextoPipeline) -> list[Experimento]:
        """Calcula vecinos cercanos y ajusta los modelos para cada experimento."""
        for experimento in experimentos:
            df_pares = self._calcular_espaciamiento_k10(experimento)
            experimento.df_espaciamiento = df_pares
            if len(df_pares) >= 20:
                experimento.resultados_modelado = self._ajustar_y_evaluar(df_pares)
            else:
                experimento.resultados_modelado = {}
        return experimentos

    def _calcular_espaciamiento_k10(self, experimento: Experimento) -> pd.DataFrame:
        """Busca los 10 vecinos mas cercanos en cada frame y saca su distancia promedio."""
        df_tramos = experimento.df_tramos
        df_obs = experimento.df_observaciones
        if df_tramos is None or df_tramos.empty or df_obs is None or df_obs.empty:
            return pd.DataFrame()

        # filtramos solo los peatones dentro del corredor
        largo = float(experimento.parametros.get("corridor length [m]", 18.0))
        ancho = float(experimento.parametros.get("corridor width [m]", 5.0))
        x_min, x_max = -largo / 2.0, largo / 2.0
        y_min, y_max = 0.0, ancho

        obs_dentro = df_obs.loc[
            (df_obs["x"] >= x_min)
            & (df_obs["x"] <= x_max)
            & (df_obs["y"] >= y_min)
            & (df_obs["y"] <= y_max)
        ].copy()

        # agrupamos por frame para buscar los 10 vecinos mas cercanos
        registros_s: list[dict[str, float]] = []
        for frame, grupo in obs_dentro.groupby("frame"):
            if len(grupo) <= K_VECINOS:
                continue
            coords = grupo[["x", "y"]].to_numpy(dtype=float)
            ids = grupo["id_peaton"].to_numpy(dtype=int)
            arbol = cKDTree(coords)
            distancias, _ = arbol.query(coords, k=K_VECINOS + 1)

            # sacamos el promedio sin contar la columna 0 (que es el mismo peaton)
            s_medio = np.mean(distancias[:, 1:], axis=1)
            for id_p, s_val in zip(ids, s_medio):
                registros_s.append(
                    {
                        "frame": int(frame),
                        "id_peaton": int(id_p),
                        "espaciamiento_s10_m": float(s_val),
                    }
                )

        if not registros_s:
            return pd.DataFrame()

        # juntamos el espaciamiento con la velocidad del mismo peaton y frame
        df_s = pd.DataFrame(registros_s)
        df_unido = pd.merge(df_tramos, df_s, on=["frame", "id_peaton"], how="inner")
        df_unido = df_unido.loc[
            np.isfinite(df_unido["espaciamiento_s10_m"]) & np.isfinite(df_unido["velocidad_m_s"])
        ].sort_values(["frame", "id_peaton"]).reset_index(drop=True)
        return df_unido

    def _ajustar_y_evaluar(self, df_pares: pd.DataFrame) -> dict[str, object]:
        """Ajusta ambos modelos con curve_fit y evalua en un bloque de prueba."""
        # separamos el 75% inicial para ajustar y el 25% final para probar
        corte_frame = df_pares["frame"].quantile(0.75)
        df_train = df_pares.loc[df_pares["frame"] <= corte_frame].copy()
        df_test = df_pares.loc[df_pares["frame"] > corte_frame].copy()
        if len(df_test) < 5:
            df_train = df_pares.copy()
            df_test = df_pares.copy()

        s_train = df_train["espaciamiento_s10_m"].to_numpy(dtype=float)
        v_train = df_train["velocidad_m_s"].to_numpy(dtype=float)
        s_test = df_test["espaciamiento_s10_m"].to_numpy(dtype=float)
        v_test = df_test["velocidad_m_s"].to_numpy(dtype=float)

        # ajustamos el modelo lineal
        popt_lin, pcov_lin = curve_fit(modelo_lineal, s_train, v_train, p0=[0.2, 0.4], maxfev=10000)
        se_lin = np.sqrt(np.diag(pcov_lin)) if np.all(np.isfinite(pcov_lin)) else np.array([np.nan, np.nan])
        pred_lin_train = modelo_lineal(s_train, *popt_lin)
        pred_lin_test = modelo_lineal(s_test, *popt_lin)

        # ajustamos el modelo de Weidmann con limites razonables
        p0_weid = [float(np.clip(np.percentile(v_train, 95), 0.5, 2.5)), 0.8, 0.4]
        bounds_weid = ([0.2, 0.05, 0.05], [3.5, 5.0, 2.0])
        try:
            popt_weid, pcov_weid = curve_fit(
                modelo_weidmann,
                s_train,
                v_train,
                p0=p0_weid,
                bounds=bounds_weid,
                maxfev=20000,
            )
            se_weid = np.sqrt(np.diag(pcov_weid)) if np.all(np.isfinite(pcov_weid)) else np.full(3, np.nan)
        except Exception:
            popt_weid = np.array(p0_weid, dtype=float)
            se_weid = np.full(3, np.nan)

        pred_weid_train = modelo_weidmann(s_train, *popt_weid)
        pred_weid_test = modelo_weidmann(s_test, *popt_weid)

        # guardamos predicciones y residuos en el dataframe
        df_pares["pred_lineal_m_s"] = modelo_lineal(df_pares["espaciamiento_s10_m"].to_numpy(), *popt_lin)
        df_pares["residuo_lineal_m_s"] = df_pares["velocidad_m_s"] - df_pares["pred_lineal_m_s"]
        df_pares["pred_weidmann_m_s"] = modelo_weidmann(df_pares["espaciamiento_s10_m"].to_numpy(), *popt_weid)
        df_pares["residuo_weidmann_m_s"] = df_pares["velocidad_m_s"] - df_pares["pred_weidmann_m_s"]

        return {
            "estrategia_validacion": "Bloque temporal: 75% inicial ajuste, 25% final prueba",
            "n_train": int(len(df_train)),
            "n_test": int(len(df_test)),
            "lineal": {
                "a": float(popt_lin[0]),
                "b": float(popt_lin[1]),
                "se_a": float(se_lin[0]),
                "se_b": float(se_lin[1]),
                "ic95_a": (float(popt_lin[0] - 1.96 * se_lin[0]), float(popt_lin[0] + 1.96 * se_lin[0])),
                "ic95_b": (float(popt_lin[1] - 1.96 * se_lin[1]), float(popt_lin[1] + 1.96 * se_lin[1])),
                **self._metricas(v_train, pred_lin_train, prefijo="train_"),
                **self._metricas(v_test, pred_lin_test, prefijo="test_"),
            },
            "weidmann": {
                "v0": float(popt_weid[0]),
                "T": float(popt_weid[1]),
                "l": float(popt_weid[2]),
                "se_v0": float(se_weid[0]),
                "se_T": float(se_weid[1]),
                "se_l": float(se_weid[2]),
                "ic95_v0": (float(popt_weid[0] - 1.96 * se_weid[0]), float(popt_weid[0] + 1.96 * se_weid[0])),
                "ic95_T": (float(popt_weid[1] - 1.96 * se_weid[1]), float(popt_weid[1] + 1.96 * se_weid[1])),
                "ic95_l": (float(popt_weid[2] - 1.96 * se_weid[2]), float(popt_weid[2] + 1.96 * se_weid[2])),
                **self._metricas(v_train, pred_weid_train, prefijo="train_"),
                **self._metricas(v_test, pred_weid_test, prefijo="test_"),
            },
        }

    def _metricas(self, y_real: np.ndarray, y_pred: np.ndarray, prefijo: str = "") -> dict[str, float]:
        """Calcula MSE, RMSE y R2."""
        residuos = y_real - y_pred
        mse = float(np.mean(residuos ** 2))
        rmse = float(np.sqrt(mse))
        ss_tot = float(np.sum((y_real - np.mean(y_real)) ** 2))
        r2 = float(1.0 - np.sum(residuos ** 2) / ss_tot) if ss_tot > 1e-10 else float("nan")
        return {
            f"{prefijo}mse": mse,
            f"{prefijo}rmse": rmse,
            f"{prefijo}r2": r2,
        }
