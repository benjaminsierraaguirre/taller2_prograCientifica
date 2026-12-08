"""Etapa de analisis individual usando arrays de numpy y comparacion con lab 1."""

import time
import numpy as np
import pandas as pd

from models.experimento import Experimento
from models.trayectoria import Trayectoria
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


VELOCIDAD_DETENCION_M_S = 0.2
DURACION_MINIMA_DETENCION_S = 1.0


class AnalisisIndividual(EtapaPipeline[list[Experimento], list[Experimento]]):
    """Calcula los indicadores individuales con numpy y compara los tiempos con el lab 1."""

    def ejecutar(self, experimentos: list[Experimento], contexto: ContextoPipeline) -> list[Experimento]:
        """Analiza las trayectorias de cada experimento."""
        registros_benchmark: list[dict[str, object]] = []
        for experimento in experimentos:
            fps = experimento.fps
            if contexto.fps is not None and (fps is None or fps <= 0):
                fps = contexto.fps
            if fps is None or fps <= 0:
                raise ValueError("El FPS debe ser mayor que cero para calcular velocidades.")

            filas_tramos: list[pd.DataFrame] = []
            for trayectoria in experimento.trayectorias:
                if len(trayectoria.observaciones) > 1:
                    resultado, df_tramo_peaton = self._calcular_indicadores_numpy(
                        experimento.nombre, trayectoria, fps
                    )
                    experimento.resultados_individuales[trayectoria.id_peaton] = resultado
                    filas_tramos.append(df_tramo_peaton)

            # juntamos todos los tramos del experimento en un solo dataframe
            if filas_tramos:
                experimento.df_tramos = pd.concat(filas_tramos, ignore_index=True)
            else:
                experimento.df_tramos = pd.DataFrame()

            registros_benchmark.append(self._comparar_implementaciones(experimento, fps))

        self.ultimo_benchmark = pd.DataFrame(registros_benchmark)
        return experimentos

    def _calcular_indicadores_numpy(
        self, nombre_exp: str, trayectoria: Trayectoria, fps: float
    ) -> tuple[dict[str, float], pd.DataFrame]:
        """Calcula distancia, velocidad y aceleracion tangencial con arrays de numpy."""
        observaciones = sorted(trayectoria.observaciones, key=lambda dato: dato.frame)

        # armamos los arrays de posiciones (x, y) y de frames
        tensor_pos = np.array([(obs.x, obs.y) for obs in observaciones], dtype=float)
        frames = np.array([obs.frame for obs in observaciones], dtype=float)

        # restamos posiciones consecutivas y sacamos la distancia
        diferencias = tensor_pos[1:] - tensor_pos[:-1]
        distancias = np.hypot(diferencias[:, 0], diferencias[:, 1])
        delta_t = (frames[1:] - frames[:-1]) / fps
        validos = delta_t > 0

        # calculamos la rapidez v = d / dt y los tiempos medios
        velocidades = np.where(validos, distancias / np.where(validos, delta_t, 1.0), 0.0)
        tiempos_medios = 0.5 * ((frames[:-1] + frames[1:]) - 2.0 * frames[0]) / fps

        # calculamos la variacion de rapidez en el tiempo: (v2 - v1) / (t2 - t1)
        aceleracion_t = np.full_like(velocidades, np.nan)
        if len(velocidades) > 1:
            dt_vel = tiempos_medios[1:] - tiempos_medios[:-1]
            dt_validos = dt_vel > 0
            aceleracion_t[:-1] = np.where(
                dt_validos,
                (velocidades[1:] - velocidades[:-1]) / np.where(dt_validos, dt_vel, 1.0),
                np.nan,
            )

        # sacamos las sumas y totales de la trayectoria
        suma_distancia = float(np.sum(distancias))
        desplazamiento = float(np.hypot(*(tensor_pos[-1] - tensor_pos[0])))
        tiempo_total = float((frames[-1] - frames[0]) / fps)
        velocidad_media = suma_distancia / tiempo_total if tiempo_total > 0 else 0.0
        eficiencia = desplazamiento / suma_distancia if suma_distancia > 0 else 0.0

        # armamos las tuplas para detectar detenciones
        tramos_tuplas = [
            (observaciones[i], observaciones[i + 1], float(velocidades[i]))
            for i in range(len(velocidades))
            if validos[i]
        ]
        detenciones = self._detectar_detenciones(tramos_tuplas, fps)
        tiempo_detenido = float(sum((fin - ini) / fps for ini, fin in detenciones))
        porcentaje_detenido = (tiempo_detenido / tiempo_total * 100.0) if tiempo_total > 0 else 0.0

        # ordenamos velocidades para sacar el percentil 95
        velocidades_ordenadas = np.sort(velocidades)
        indice_percentil = int((len(velocidades_ordenadas) - 1) * 0.95) if len(velocidades_ordenadas) > 0 else 0
        velocidad_p95 = float(velocidades_ordenadas[indice_percentil]) if len(velocidades_ordenadas) > 0 else 0.0

        # guardamos los tramos de este peaton en un dataframe
        df_tramos = pd.DataFrame(
            {
                "experimento": nombre_exp,
                "id_peaton": trayectoria.id_peaton,
                "frame": frames[:-1].astype(int),
                "frame_siguiente": frames[1:].astype(int),
                "x": tensor_pos[:-1, 0],
                "y": tensor_pos[:-1, 1],
                "tiempo_s": tiempos_medios,
                "distancia_m": distancias,
                "delta_t_s": delta_t,
                "velocidad_m_s": velocidades,
                "aceleracion_tangencial_m_s2": aceleracion_t,
            }
        )

        indicadores = {
            "posicion_inicial_x_m": float(tensor_pos[0, 0]),
            "posicion_inicial_y_m": float(tensor_pos[0, 1]),
            "posicion_final_x_m": float(tensor_pos[-1, 0]),
            "posicion_final_y_m": float(tensor_pos[-1, 1]),
            "tiempo_total_s": tiempo_total,
            "distancia_total_m": suma_distancia,
            "desplazamiento_m": desplazamiento,
            "velocidad_media_m_s": velocidad_media,
            "velocidad_maxima_m_s": float(np.max(velocidades)) if len(velocidades) > 0 else 0.0,
            "velocidad_percentil_95_m_s": velocidad_p95,
            "eficiencia": eficiencia,
            "cantidad_detenciones": float(len(detenciones)),
            "tiempo_detenido_s": tiempo_detenido,
            "porcentaje_detenido": porcentaje_detenido,
        }
        return indicadores, df_tramos

    def _comparar_implementaciones(self, experimento: Experimento, fps: float, repeticiones: int = 5) -> dict[str, object]:
        """Compara los tiempos y distancias entre el metodo con listas del lab 1 y numpy."""
        tiempos_lab1 = []
        tiempos_numpy = []
        dist_lab1_total = 0.0
        dist_np_total = 0.0

        for _ in range(repeticiones):
            # medimos tiempo con listas del lab 1
            t0 = time.perf_counter()
            suma_l1 = sum(t.calcular_distancia_total() for t in experimento.trayectorias)
            tiempos_lab1.append(time.perf_counter() - t0)
            dist_lab1_total = suma_l1

            # medimos tiempo con arrays de numpy
            t1 = time.perf_counter()
            suma_np = 0.0
            for t in experimento.trayectorias:
                arr = np.array([(o.x, o.y) for o in t.observaciones], dtype=float)
                if len(arr) > 1:
                    dif = arr[1:] - arr[:-1]
                    suma_np += float(np.sum(np.hypot(dif[:, 0], dif[:, 1])))
            tiempos_numpy.append(time.perf_counter() - t1)
            dist_np_total = suma_np

        mediana_l1 = float(np.median(tiempos_lab1))
        mediana_np = float(np.median(tiempos_numpy))
        return {
            "experimento": experimento.nombre,
            "cantidad_observaciones": len(experimento.df_observaciones),
            "cantidad_trayectorias": len(experimento.trayectorias),
            "distancia_total_lab1_m": dist_lab1_total,
            "distancia_total_numpy_m": dist_np_total,
            "diferencia_absoluta_m": abs(dist_lab1_total - dist_np_total),
            "tiempo_mediano_lab1_s": mediana_l1,
            "tiempo_mediano_numpy_s": mediana_np,
            "aceleracion_x": (mediana_l1 / mediana_np) if mediana_np > 0 else 0.0,
        }

    def _detectar_detenciones(self, tramos: list[tuple], fps: float) -> list[tuple[int, int]]:
        """Busca tramos donde el peaton va muy lento o detenido."""
        detenciones: list[tuple[int, int]] = []
        frame_inicio = None
        frame_final = None
        estaba_detenido = False
        for actual, siguiente, velocidad in tramos:
            if velocidad <= VELOCIDAD_DETENCION_M_S:
                if not estaba_detenido:
                    frame_inicio = actual.frame
                frame_final = siguiente.frame
                estaba_detenido = True
            elif estaba_detenido:
                duracion = (frame_final - frame_inicio) / fps
                if duracion >= DURACION_MINIMA_DETENCION_S:
                    detenciones.append((frame_inicio, frame_final))
                estaba_detenido = False
        if estaba_detenido:
            duracion = (frame_final - frame_inicio) / fps
            if duracion >= DURACION_MINIMA_DETENCION_S:
                detenciones.append((frame_inicio, frame_final))
        return detenciones
