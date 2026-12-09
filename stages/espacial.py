"""Etapa de analisis espacial, densidad, flujo especifico y mapa de ocupacion."""

import numpy as np

from models.experimento import Experimento
from models.trayectoria import Trayectoria
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


LONGITUD_CORREDOR_DEFAULT_M = 18.0
ANCHO_CORREDOR_DEFAULT_M = 5.0
CENTRO_CORREDOR_X_M = 0.0
INICIO_CORREDOR_Y_M = 0.0
CANTIDAD_ZONAS = 3
LINEA_FLUJO_X_M = 0.0


class AnalisisEspacial(EtapaPipeline[list[Experimento], list[Experimento]]):
    """Analiza zonas, grilla de ocupacion, densidad y flujo."""

    def ejecutar(self, experimentos: list[Experimento], contexto: ContextoPipeline) -> list[Experimento]:
        """Ejecuta los calculos espaciales de cada experimento."""
        for experimento in experimentos:
            experimento.resultados_zonas = self._analizar_zonas(experimento)
            experimento.resultados_colectivos.update(self._calcular_densidad(experimento))
            experimento.resultados_colectivos.update(self._calcular_flujo(experimento, contexto.fps))
            experimento.mapa_ocupacion = self._calcular_grilla_ocupacion(experimento)
        return experimentos

    def _obtener_geometria(self, experimento: Experimento) -> tuple[float, float, float, float, float, float]:
        """Saca las medidas del corredor desde los metadatos."""
        largo = float(experimento.parametros.get("corridor length [m]", LONGITUD_CORREDOR_DEFAULT_M))
        ancho = float(experimento.parametros.get("corridor width [m]", ANCHO_CORREDOR_DEFAULT_M))
        x_min = CENTRO_CORREDOR_X_M - largo / 2.0
        x_max = CENTRO_CORREDOR_X_M + largo / 2.0
        y_min = INICIO_CORREDOR_Y_M
        y_max = y_min + ancho
        return x_min, x_max, y_min, y_max, largo, ancho

    def _calcular_grilla_ocupacion(
        self, experimento: Experimento, nx: int = 36, ny: int = 10
    ) -> dict[str, object]:
        """Arma la grilla con numpy para ver frecuencia acumulada y densidad media."""
        x_min, x_max, y_min, y_max, largo, ancho = self._obtener_geometria(experimento)
        df = experimento.df_observaciones
        if df is None or df.empty:
            return {"frecuencia": np.zeros((ny, nx)), "densidad_media": np.zeros((ny, nx))}

        # filtramos observaciones dentro del corredor
        dentro = df.loc[
            (df["x"] >= x_min) & (df["x"] <= x_max) & (df["y"] >= y_min) & (df["y"] <= y_max)
        ]

        # contamos observaciones por celda con histogram2d
        conteo, bordes_x, bordes_y = np.histogram2d(
            dentro["x"].to_numpy(),
            dentro["y"].to_numpy(),
            bins=[nx, ny],
            range=[[x_min, x_max], [y_min, y_max]],
        )
        # transponemos para que Y quede en filas y X en columnas
        frecuencia = conteo.T
        n_frames = max(1, int(dentro["frame"].nunique()))
        area_celda = (largo / nx) * (ancho / ny)
        densidad_instantanea_media = frecuencia / (n_frames * area_celda)
        return {
            "frecuencia": frecuencia,
            "densidad_media": densidad_instantanea_media,
            "bordes_x": bordes_x,
            "bordes_y": bordes_y,
        }

    def _analizar_zonas(self, experimento: Experimento) -> dict[str, dict[str, float]]:
        """Calcula peatones, velocidad media y tiempo en cada zona."""
        x_min, x_max, y_min, y_max, largo, ancho = self._obtener_geometria(experimento)
        ancho_zona = largo / CANTIDAD_ZONAS
        area_zona = (largo * ancho) / CANTIDAD_ZONAS
        personas_por_zona = [{} for _ in range(CANTIDAD_ZONAS)]
        for trayectoria in experimento.trayectorias:
            for observacion in trayectoria.observaciones:
                if x_min <= observacion.x <= x_max and y_min <= observacion.y <= y_max:
                    zona = min(int((observacion.x - x_min) / ancho_zona), CANTIDAD_ZONAS - 1)
                    personas_por_zona[zona].setdefault(trayectoria.id_peaton, []).append(observacion)

        resultados = {}
        fps = experimento.fps or 0.0
        for numero_zona in range(CANTIDAD_ZONAS):
            personas = [
                (id_peaton, sorted(datos, key=lambda dato: dato.frame))
                for id_peaton, datos in personas_por_zona[numero_zona].items()
            ]
            personas_con_medicion = [(id_peaton, datos) for id_peaton, datos in personas if len(datos) > 1]
            tiempos = [
                (datos[-1].frame - datos[0].frame) / fps if fps > 0 else 0.0
                for _, datos in personas_con_medicion
            ]
            distancias = [
                sum(
                    Trayectoria.calcular_distancia_entre(actual, siguiente)
                    for actual, siguiente in zip(datos, datos[1:])
                )
                for _, datos in personas_con_medicion
            ]
            velocidades = [d / t for d, t in zip(distancias, tiempos) if t > 0]
            resultados[f"zona_{numero_zona + 1}"] = {
                "peatones": len(personas),
                "peatones_con_al_menos_2_observaciones": len(personas_con_medicion),
                "peatones_que_solo_rozan": sum(1 for _, datos in personas if len(datos) == 1),
                "velocidad_media_m_s": sum(velocidades) / len(velocidades) if velocidades else 0.0,
                "tiempo_medio_s": sum(tiempos) / len(tiempos) if tiempos else 0.0,
                "area_m2": area_zona,
            }
        return resultados

    def _calcular_densidad(self, experimento: Experimento) -> dict[str, float]:
        """Calcula densidad, velocidad media y flujo especifico q = rho * v por frame."""
        x_min, x_max, y_min, y_max, largo, ancho = self._obtener_geometria(experimento)
        area = largo * ancho
        personas_por_frame: dict[int, set[int]] = {}
        velocidades_por_frame: dict[int, list[float]] = {}
        fps = experimento.fps or 0.0
        for trayectoria in experimento.trayectorias:
            observaciones = sorted(trayectoria.observaciones, key=lambda dato: dato.frame)
            for observacion in observaciones:
                if x_min <= observacion.x <= x_max and y_min <= observacion.y <= y_max:
                    personas_por_frame.setdefault(observacion.frame, set()).add(observacion.id_peaton)
            for actual, siguiente in zip(observaciones, observaciones[1:]):
                if (
                    fps > 0
                    and siguiente.frame > actual.frame
                    and x_min <= actual.x <= x_max
                    and x_min <= siguiente.x <= x_max
                    and y_min <= actual.y <= y_max
                    and y_min <= siguiente.y <= y_max
                ):
                    tiempo = (siguiente.frame - actual.frame) / fps
                    velocidad = Trayectoria.calcular_distancia_entre(actual, siguiente) / tiempo
                    velocidades_por_frame.setdefault(actual.frame, []).append(velocidad)

        frames = sorted(personas_por_frame)
        primer_frame = frames[0] if frames else 0
        experimento.densidades = []
        for frame in frames:
            rho = len(personas_por_frame[frame]) / area
            v_med = (
                sum(velocidades_por_frame[frame]) / len(velocidades_por_frame[frame])
                if velocidades_por_frame.get(frame)
                else 0.0
            )
            # calculamos el flujo especifico q = rho * v
            flujo_especifico_q = rho * v_med
            experimento.densidades.append(
                {
                    "frame": frame,
                    "tiempo_s": (frame - primer_frame) / fps if fps > 0 else 0.0,
                    "peatones": len(personas_por_frame[frame]),
                    "densidad_personas_m2": rho,
                    "velocidad_media_m_s": v_med,
                    "flujo_especifico_q_personas_m_s": flujo_especifico_q,
                }
            )
        valores_rho = [fila["densidad_personas_m2"] for fila in experimento.densidades]
        valores_q = [fila["flujo_especifico_q_personas_m_s"] for fila in experimento.densidades]
        return {
            "densidad_media_personas_m2": sum(valores_rho) / len(valores_rho) if valores_rho else 0.0,
            "densidad_maxima_personas_m2": max(valores_rho, default=0.0),
            "flujo_especifico_medio_q_personas_m_s": sum(valores_q) / len(valores_q) if valores_q else 0.0,
        }

    def _calcular_flujo(self, experimento: Experimento, fps: float | None) -> dict[str, float]:
        """Cuenta cuantos peatones cruzan la linea central cada segundo."""
        if fps is None or fps <= 0:
            fps = experimento.fps
        if fps is None or fps <= 0:
            experimento.flujos = []
            return {"flujo_medio_personas_s": 0.0, "flujo_maximo_personas_s": 0.0}
        _, _, y_min, y_max, _, ancho = self._obtener_geometria(experimento)
        frames = [obs.frame for t in experimento.trayectorias for obs in t.observaciones]
        if not frames:
            experimento.flujos = []
            return {"flujo_medio_personas_s": 0.0, "flujo_maximo_personas_s": 0.0}
        primer_frame = min(frames)
        ultimo_frame = max(frames)
        cruces_por_intervalo: dict[int, int] = {}
        for trayectoria in experimento.trayectorias:
            observaciones = sorted(trayectoria.observaciones, key=lambda dato: dato.frame)
            for actual, siguiente in zip(observaciones, observaciones[1:]):
                cruza = (actual.x < LINEA_FLUJO_X_M <= siguiente.x) or (actual.x > LINEA_FLUJO_X_M >= siguiente.x)
                if cruza and y_min <= actual.y <= y_max and y_min <= siguiente.y <= y_max:
                    proporcion = (LINEA_FLUJO_X_M - actual.x) / (siguiente.x - actual.x)
                    y_cruce = actual.y + proporcion * (siguiente.y - actual.y)
                    if y_min <= y_cruce <= y_max:
                        frame_cruce = actual.frame + proporcion * (siguiente.frame - actual.frame)
                        segundo = int((frame_cruce - primer_frame) / fps)
                        cruces_por_intervalo[segundo] = cruces_por_intervalo.get(segundo, 0) + 1
        duracion = int((ultimo_frame - primer_frame) / fps) + 1
        valores_flujo = [cruces_por_intervalo.get(segundo, 0) for segundo in range(duracion)]
        experimento.flujos = [
            {
                "intervalo_inicio_s": segundo,
                "intervalo_fin_s": segundo + 1,
                "peatones": cantidad,
                "flujo_personas_s": float(cantidad),
                "flujo_especifico_cruce_personas_m_s": float(cantidad) / ancho if ancho > 0 else 0.0,
            }
            for segundo, cantidad in enumerate(valores_flujo)
        ]
        return {
            "flujo_medio_personas_s": sum(valores_flujo) / len(valores_flujo),
            "flujo_maximo_personas_s": float(max(valores_flujo, default=0.0)),
        }
