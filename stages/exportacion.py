"""Etapa de exportacion de resumenes y resultados en CSV y JSON."""

import csv
import json
from pathlib import Path

from models.resultado_analisis import ResultadoAnalisis
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline


class ExportacionResultados(EtapaPipeline[ResultadoAnalisis, ResultadoAnalisis]):
    """Guarda los resumenes, resultados y configuracion sin generar CSV gigantes."""

    def ejecutar(self, resultados: ResultadoAnalisis, contexto: ContextoPipeline) -> ResultadoAnalisis:
        """Guarda los archivos en la carpeta de salida."""
        self._exportar(resultados, contexto)
        return resultados

    def _exportar(self, resultados: ResultadoAnalisis, contexto: ContextoPipeline) -> None:
        ruta_salida = contexto.ruta_salida
        ruta_salida.mkdir(parents=True, exist_ok=True)

        # armamos las filas para los CSV resumen y resultados principales
        filas_individuales = [
            {"experimento": exp.nombre, "id_peaton": id_peaton, **indicadores}
            for exp in resultados.experimentos
            for id_peaton, indicadores in exp.resultados_individuales.items()
        ]
        filas_zonas = [
            {"experimento": exp.nombre, "zona": zona, **indicadores}
            for exp in resultados.experimentos
            for zona, indicadores in exp.resultados_zonas.items()
        ]
        filas_densidad = [
            {"experimento": exp.nombre, **medicion}
            for exp in resultados.experimentos
            for medicion in exp.densidades
        ]
        filas_flujo = [
            {"experimento": exp.nombre, **medicion}
            for exp in resultados.experimentos
            for medicion in exp.flujos
        ]
        filas_resumen = [
            {
                "experimento": nombre,
                **indicadores,
                "flujo_especifico_medio_q_personas_m_s": exp.resultados_colectivos.get(
                    "flujo_especifico_medio_q_personas_m_s", 0.0
                ),
                "direccion": exp.parametros.get("movement_direction", ""),
                "ancho_entrada_m": exp.parametros.get("entrance width [m]", ""),
                "ancho_salida_m": exp.parametros.get("exit width [m]", ""),
                "participantes_reportados": exp.participantes_reportados,
            }
            for nombre, indicadores in resultados.comparacion.items()
            for exp in resultados.experimentos
            if exp.nombre == nombre
        ]
        filas_estadisticas = [
            {"experimento": exp.nombre, **exp.estadisticas_velocidad}
            for exp in resultados.experimentos
            if exp.estadisticas_velocidad
        ]

        # guardamos solo los CSV utiles y livianos
        self._guardar_csv(ruta_salida / "resultados_individuales.csv", filas_individuales)
        self._guardar_csv(ruta_salida / "resumen_experimentos.csv", filas_resumen)
        self._guardar_csv(ruta_salida / "resultados_zonas.csv", filas_zonas)
        self._guardar_csv(ruta_salida / "densidad.csv", filas_densidad)
        self._guardar_csv(ruta_salida / "flujo.csv", filas_flujo)
        self._guardar_csv(ruta_salida / "estadisticas_velocidad.csv", filas_estadisticas)

        # guardamos parametros y metricas de los modelos en JSON
        resumen_modelos = {
            exp.nombre: {
                "validacion": exp.reporte_validacion,
                "modelado": exp.resultados_modelado,
            }
            for exp in resultados.experimentos
        }
        (ruta_salida / "resultados_modelado.json").write_text(
            json.dumps(resumen_modelos, indent=2, ensure_ascii=False, default=str),
            encoding="utf-8",
        )

        # guardamos la configuracion usada en la ejecucion
        config_ejecucion = {
            "ruta_entrada": str(contexto.ruta_entrada),
            "ruta_salida": str(contexto.ruta_salida),
            "fps_cli": contexto.fps,
            "experimentos_procesados": [exp.nombre for exp in resultados.experimentos],
        }
        (ruta_salida / "configuracion_ejecucion.json").write_text(
            json.dumps(config_ejecucion, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print("Resultados guardados en:", ruta_salida)

    def _guardar_csv(self, ruta: Path, filas: list[dict[str, object]]) -> None:
        if not filas:
            return
        nombres_columnas = list(dict.fromkeys([nombre for fila in filas for nombre in fila]))
        with open(ruta, "w", newline="", encoding="utf-8") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=nombres_columnas)
            escritor.writeheader()
            escritor.writerows(filas)
