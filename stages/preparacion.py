"""Etapa de preparacion, limpieza de datos con pandas y reconstruccion de trayectorias."""

import numpy as np
import pandas as pd

from models.experimento import Experimento
from models.observacion import Observacion
from models.trayectoria import Trayectoria
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


class PreparacionTrayectorias(EtapaPipeline[list[Experimento], list[Experimento]]):
    """Valida datos con series de pandas y reconstruye trayectorias."""

    def ejecutar(self, experimentos: list[Experimento], contexto: ContextoPipeline) -> list[Experimento]:
        """Prepara las observaciones, dataframes y trayectorias de cada experimento."""
        for experimento in experimentos:
            df_validos, observaciones_validas, reporte = self._validar_con_pandas(experimento)
            experimento.df_observaciones = df_validos
            experimento.observaciones = observaciones_validas
            experimento.reporte_validacion = reporte

            organizadas = self._organizar_observaciones(observaciones_validas)
            experimento.trayectorias = self._reconstruir_trayectorias(organizadas)
            print(
                f"{experimento.nombre}: {len(experimento.trayectorias)} trayectorias "
                f"(validos={len(df_validos)}, excluidos={reporte['filas_excluidas']})"
            )
        return experimentos

    def _validar_con_pandas(
        self, experimento: Experimento
    ) -> tuple[pd.DataFrame, list[Observacion], dict[str, object]]:
        """Arma un dataframe con los datos, filtra filas malas y guarda cuantas se sacaron."""
        registros = [
            {
                "experimento": experimento.nombre,
                "id_peaton": obs.id_peaton,
                "frame": obs.frame,
                "x": obs.x,
                "y": obs.y,
                "z": obs.z,
            }
            for obs in experimento.observaciones
        ]
        if not registros:
            df_vacio = pd.DataFrame(columns=["experimento", "id_peaton", "frame", "x", "y", "z", "tiempo_s"])
            return df_vacio, [], {"filas_iniciales": 0, "filas_excluidas": 0, "motivos": {}}

        # creamos el dataframe inicial
        df = pd.DataFrame(registros)
        filas_iniciales = len(df)

        # creamos las series para revisar nulos, infinitos, id y frame
        serie_nulos = df[["id_peaton", "frame", "x", "y", "z"]].isna().any(axis=1)
        serie_infinitos = ~np.isfinite(df[["x", "y", "z"]].to_numpy()).all(axis=1)
        serie_id_invalido = df["id_peaton"] <= 0
        serie_frame_invalido = df["frame"] < 0

        # filtramos las filas malas y arreglamos los indices
        mascara_invalida = serie_nulos | serie_infinitos | serie_id_invalido | serie_frame_invalido
        df_1 = df.loc[~mascara_invalida].copy()
        df_1 = df_1.sort_values(["id_peaton", "frame"], kind="mergesort").reset_index(drop=True)

        # sacamos filas repetidas del mismo peaton y frame
        mascara_duplicados = df_1.duplicated(subset=["id_peaton", "frame"], keep="first")
        cantidad_duplicados = int(mascara_duplicados.sum())
        df_1 = df_1.loc[~mascara_duplicados].copy()

        # contamos cuantas observaciones tiene cada peaton y dejamos los que tienen mas de 1
        serie_personas = df_1.groupby("id_peaton")["frame"].count()
        ids_suficientes = serie_personas.loc[serie_personas > 1].index
        cantidad_insuficientes = int((serie_personas <= 1).sum())
        df_validos = df_1.loc[df_1["id_peaton"].isin(ids_suficientes)].copy().reset_index(drop=True)

        # verificamos la geometria del corredor
        largo = float(experimento.parametros.get("corridor length [m]", 18.0))
        ancho = float(experimento.parametros.get("corridor width [m]", 5.0))
        x_min, x_max = -largo / 2.0, largo / 2.0
        y_min, y_max = 0.0, ancho
        df_validos["en_corredor"] = (
            (df_validos["x"] >= x_min)
            & (df_validos["x"] <= x_max)
            & (df_validos["y"] >= y_min)
            & (df_validos["y"] <= y_max)
        )

        # agregamos el tiempo en segundos y la diferencia de frames
        fps = float(experimento.fps or 16.0)
        serie_frames = df_validos["frame"]
        df_validos["tiempo_s"] = (serie_frames - serie_frames.min()) / fps if len(df_validos) > 0 else 0.0
        df_validos["delta_frame"] = df_validos.groupby("id_peaton")["frame"].diff()
        frames_faltantes = int((df_validos["delta_frame"].dropna() > 1).sum())

        # guardamos el conteo de filas que se sacaron
        reporte = {
            "filas_iniciales": filas_iniciales,
            "filas_validas": len(df_validos),
            "filas_excluidas": filas_iniciales - len(df_validos),
            "motivos": {
                "nulos_o_no_finitos": int((serie_nulos | serie_infinitos).sum()),
                "id_o_frame_invalido": int((serie_id_invalido | serie_frame_invalido).sum()),
                "duplicados_id_frame": cantidad_duplicados,
                "trayectorias_1_observacion": cantidad_insuficientes,
                "saltos_frames_faltantes": frames_faltantes,
            },
            "geometria_corredor": {
                "x_min": x_min,
                "x_max": x_max,
                "y_min": y_min,
                "y_max": y_max,
                "fps": fps,
            },
        }

        observaciones_validas = [
            Observacion(
                int(fila.id_peaton),
                int(fila.frame),
                float(fila.x),
                float(fila.y),
                float(fila.z),
            )
            for fila in df_validos.itertuples(index=False)
        ]
        return df_validos, observaciones_validas, reporte

    def _organizar_observaciones(self, observaciones: list[Observacion]) -> dict[int, list[Observacion]]:
        """Agrupa las observaciones por id de peaton y las ordena por frame."""
        organizadas: dict[int, list[Observacion]] = {}
        for observacion in observaciones:
            organizadas.setdefault(observacion.id_peaton, []).append(observacion)
        for id_peaton in organizadas:
            organizadas[id_peaton].sort(key=lambda dato: dato.frame)
        return organizadas

    def _reconstruir_trayectorias(self, organizadas: dict[int, list[Observacion]]) -> list[Trayectoria]:
        """Arma la lista de trayectorias con peatones que tienen mas de una observacion."""
        return [
            Trayectoria(id_peaton, datos)
            for id_peaton, datos in organizadas.items()
            if len(datos) > 1
        ]
