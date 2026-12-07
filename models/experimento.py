"""Entidad que agrupa los datos y resultados de un experimento."""

from dataclasses import dataclass, field
import pandas as pd

from .observacion import Observacion
from .trayectoria import Trayectoria


@dataclass
class Experimento:
    """Guarda los datos, dataframes y resultados de un experimento."""

    nombre: str
    observaciones: list[Observacion] = field(default_factory=list)
    trayectorias: list[Trayectoria] = field(default_factory=list)
    resultados_individuales: dict[int, dict[str, float]] = field(default_factory=dict)
    resultados_colectivos: dict[str, float] = field(default_factory=dict)
    fps: float | None = None
    participantes_reportados: int = 0
    parametros: dict[str, object] = field(default_factory=dict)
    resultados_zonas: dict[str, dict[str, float]] = field(default_factory=dict)
    densidades: list[dict[str, float]] = field(default_factory=list)
    flujos: list[dict[str, float]] = field(default_factory=list)
    df_observaciones: pd.DataFrame = field(default_factory=pd.DataFrame)
    df_tramos: pd.DataFrame = field(default_factory=pd.DataFrame)
    reporte_validacion: dict[str, object] = field(default_factory=dict)
    estadisticas_velocidad: dict[str, float] = field(default_factory=dict)
    df_atipicos: pd.DataFrame = field(default_factory=pd.DataFrame)
    df_espaciamiento: pd.DataFrame = field(default_factory=pd.DataFrame)
    resultados_modelado: dict[str, object] = field(default_factory=dict)
