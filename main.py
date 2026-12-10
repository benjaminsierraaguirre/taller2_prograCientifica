"""Punto de entrada del programa."""

import argparse
from pathlib import Path
from typing import Sequence

from pipeline.contexto import ContextoPipeline
from pipeline.pipeline import Pipeline
from stages import (
    AnalisisEspacial,
    AnalisisEstadistico,
    AnalisisIndividual,
    CargaExperimentos,
    ComparacionExperimentos,
    ExportacionResultados,
    ModeladoPeatonal,
    PreparacionTrayectorias,
    VisualizacionCientifica,
)


def crear_parser() -> argparse.ArgumentParser:
    """Configura los argumentos que se pasan por terminal."""
    parser = argparse.ArgumentParser(
        description="Pipeline: Analisis Numerico y Modelado de Dinamica Peatonal."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("./data"),
        help="Carpeta o archivo de entrada (por defecto: ./data).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("./results"),
        help="Carpeta de salida (por defecto: ./results).",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=None,
        help="Frecuencia de muestreo en cuadros por segundo.",
    )
    parser.add_argument(
        "--ventana",
        type=int,
        default=5,
        help="Tamano de ventana k para la media movil (por defecto: 5).",
    )
    parser.add_argument(
        "--formato-grafico",
        type=str,
        default="png",
        choices=["png", "svg"],
        help="Formato para guardar los graficos (png o svg).",
    )
    return parser


def main(argumentos: Sequence[str] | None = None) -> int:
    """Arma y ejecuta todas las etapas del pipeline."""
    configuracion = crear_parser().parse_args(argumentos)
    contexto = ContextoPipeline(
        ruta_entrada=configuracion.input,
        ruta_salida=configuracion.output,
        fps=configuracion.fps,
    )
    etapas = [
        CargaExperimentos(),
        PreparacionTrayectorias(),
        AnalisisIndividual(),
        AnalisisEstadistico(ventana_k=configuracion.ventana),
        ModeladoPeatonal(),
        AnalisisEspacial(),
        ComparacionExperimentos(),
        ExportacionResultados(),
        VisualizacionCientifica(formato=configuracion.formato_grafico),
    ]
    pipeline = Pipeline(etapas)

    print("Configuracion seleccionada:")
    print(f"  Entrada: {contexto.ruta_entrada}")
    print(f"  Salida: {contexto.ruta_salida}")
    frecuencia = str(contexto.fps) if contexto.fps is not None else "no especificada"
    print(f"  Frecuencia (fps): {frecuencia}")

    return 0 if pipeline.ejecutar(contexto) else 1


if __name__ == "__main__":
    raise SystemExit(main())
