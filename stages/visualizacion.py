"""Etapa de generacion automatica de los 8 graficos con matplotlib."""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from models.resultado_analisis import ResultadoAnalisis
from pipeline.contexto import ContextoPipeline
from pipeline.etapa import EtapaPipeline
from stages.modelado import modelo_lineal, modelo_weidmann


class VisualizacionCientifica(EtapaPipeline[ResultadoAnalisis, ResultadoAnalisis]):
    """Genera los 8 graficos del laboratorio en PNG o SVG."""

    def __init__(self, formato: str = "png") -> None:
        self.formato = formato.lower().lstrip(".")

    def ejecutar(self, resultados: ResultadoAnalisis, contexto: ContextoPipeline) -> ResultadoAnalisis:
        """Crea y guarda todos los graficos en la carpeta de figuras."""
        carpeta_figuras = contexto.ruta_salida / "figuras"
        carpeta_figuras.mkdir(parents=True, exist_ok=True)
        experimentos = resultados.experimentos
        if not experimentos:
            return resultados

        exp_ref = experimentos[-1]
        self._graf_1_trayectorias(exp_ref, carpeta_figuras)
        self._graf_2_histograma_velocidades(experimentos, carpeta_figuras)
        self._graf_3_boxplot_experimentos(experimentos, carpeta_figuras)
        self._graf_4_serie_temporal_suavizada(exp_ref, carpeta_figuras)
        self._graf_5_mapa_calor_espacial(exp_ref, carpeta_figuras)
        self._graf_6_espaciamiento_velocidad(exp_ref, carpeta_figuras)
        self._graf_7_residuos_modelos(exp_ref, carpeta_figuras)
        self._graf_8_flujo_densidad(experimentos, carpeta_figuras)
        print("Graficos guardados en:", carpeta_figuras)
        return resultados

    def _guardar(self, graf: plt.Figure, carpeta: Path, nombre: str) -> None:
        graf.tight_layout()
        graf.savefig(carpeta / f"{nombre}.{self.formato}", dpi=160, bbox_inches="tight")
        plt.close(graf)

    def _graf_1_trayectorias(self, exp, carpeta: Path) -> None:
        # dibujamos las trayectorias en x e y
        graf, ax = plt.subplots(figsize=(9, 4))
        for tray in exp.trayectorias[:60]:
            xs = [o.x for o in tray.observaciones]
            ys = [o.y for o in tray.observaciones]
            ax.plot(xs, ys, alpha=0.55, linewidth=0.9)
        ax.set_title(f"1. Trayectorias espaciales ({exp.nombre})")
        ax.set_xlabel("Posicion X (m)")
        ax.set_ylabel("Posicion Y (m)")
        ax.grid(True, alpha=0.25)
        self._guardar(graf, carpeta, "graf_1_trayectorias")

    def _graf_2_histograma_velocidades(self, experimentos, carpeta: Path) -> None:
        # juntamos todas las velocidades y enfocamos entre 0 y 3.5 m/s para ver bien la forma
        graf, ax = plt.subplots(figsize=(8.5, 4.2))
        listas_vel = [
            exp.df_tramos["velocidad_m_s"].dropna().to_numpy()
            for exp in experimentos
            if exp.df_tramos is not None and not exp.df_tramos.empty
        ]
        if listas_vel:
            todas = np.concatenate(listas_vel)
            # filtramos valores no negativos para el histograma
            todas = todas[todas >= 0.0]
            limite_x = 3.5
            dentro_rango = todas[todas <= limite_x]
            fuera_rango = int(np.sum(todas > limite_x))

            ax.hist(
                dentro_rango,
                bins=35,
                range=(0.0, limite_x),
                color="#1f77b4",
                edgecolor="white",
                alpha=0.88,
                label=f"v <= {limite_x} m/s (n={len(dentro_rango)})",
            )
            ax.axvline(float(np.mean(todas)), color="#d95f02", linestyle="--", linewidth=1.6, label=f"Media global: {np.mean(todas):.2f} m/s")
            ax.axvline(float(np.median(todas)), color="#2ca02c", linestyle="-.", linewidth=1.6, label=f"Mediana global: {np.median(todas):.2f} m/s")
            if fuera_rango > 0:
                ax.text(
                    0.98,
                    0.78,
                    f"Valores > {limite_x} m/s: {fuera_rango} tramos\n(ver boxplot para extremos)",
                    transform=ax.transAxes,
                    ha="right",
                    va="top",
                    fontsize=8.5,
                    bbox={"boxstyle": "round,pad=0.35", "facecolor": "#fff8e7", "edgecolor": "#d95f02", "alpha": 0.9},
                )
            ax.set_xlim(0.0, limite_x)
            ax.legend(fontsize=8.5)
        ax.set_title("2. Distribucion de rapideces instantaneas (rango principal 0 - 3.5 m/s)")
        ax.set_xlabel("Rapidez v (m/s)")
        ax.set_ylabel("Frecuencia (tramos)")
        ax.grid(True, alpha=0.25)
        self._guardar(graf, carpeta, "graf_2_histograma_velocidades")

    def _graf_3_boxplot_experimentos(self, experimentos, carpeta: Path) -> None:
        # armamos la lista de velocidades por experimento para el boxplot
        graf, ax = plt.subplots(figsize=(10, 4.2))
        datos = []
        etiquetas = []
        for exp in experimentos:
            if exp.df_tramos is not None and not exp.df_tramos.empty:
                datos.append(exp.df_tramos["velocidad_m_s"].dropna().to_numpy())
                etiquetas.append(exp.nombre[-2:])
        ax.boxplot(datos, tick_labels=etiquetas, showfliers=True)
        ax.set_title("3. Diagrama de caja por experimento")
        ax.set_xlabel("Experimento")
        ax.set_ylabel("Rapidez v (m/s)")
        ax.grid(True, alpha=0.25)
        self._guardar(graf, carpeta, "graf_3_boxplot_velocidades")

    def _graf_4_serie_temporal_suavizada(self, exp, carpeta: Path) -> None:
        # elegimos un peaton con hartos datos para comparar original vs suavizada
        graf, ax = plt.subplots(figsize=(9, 4))
        df = exp.df_tramos
        id_ejemplo = ""
        if df is not None and not df.empty:
            id_ejemplo = df["id_peaton"].value_counts().index[0]
            sub = df.loc[df["id_peaton"] == id_ejemplo]
            ax.plot(sub["tiempo_s"], sub["velocidad_m_s"], alpha=0.45, label="Original")
            ax.plot(sub["tiempo_s"], sub["velocidad_suavizada_m_s"], linewidth=2.0, label="Media movil")
            ax.legend()
        ax.set_title(f"4. Serie temporal de velocidad (Peaton {id_ejemplo} - {exp.nombre})")
        ax.set_xlabel("Tiempo t (s)")
        ax.set_ylabel("Rapidez v (m/s)")
        ax.grid(True, alpha=0.25)
        self._guardar(graf, carpeta, "graf_4_serie_temporal_suavizada")

    def _graf_5_mapa_calor_espacial(self, exp, carpeta: Path) -> None:
        # graficamos frecuencia acumulada a la izquierda y densidad media a la derecha
        graf, ejes = plt.subplots(1, 2, figsize=(11, 3.8))
        mapa = getattr(exp, "mapa_ocupacion", {})
        frec = mapa.get("frecuencia", np.zeros((10, 36)))
        dens = mapa.get("densidad_media", np.zeros((10, 36)))
        im0 = ejes[0].imshow(frec, origin="lower", aspect="auto", extent=[-9, 9, 0, 5], cmap="viridis")
        ejes[0].set_title("Frecuencia acumulada (obs/celda)")
        ejes[0].set_xlabel("X (m)")
        ejes[0].set_ylabel("Y (m)")
        plt.colorbar(im0, ax=ejes[0], label="Observaciones")

        im1 = ejes[1].imshow(dens, origin="lower", aspect="auto", extent=[-9, 9, 0, 5], cmap="magma")
        ejes[1].set_title("Densidad instantanea media (peatones/m²)")
        ejes[1].set_xlabel("X (m)")
        ejes[1].set_ylabel("Y (m)")
        plt.colorbar(im1, ax=ejes[1], label="peatones/m²")
        graf.suptitle(f"5. Mapa de calor espacial ({exp.nombre})")
        self._guardar(graf, carpeta, "graf_5_mapa_calor")

    def _graf_6_espaciamiento_velocidad(self, exp, carpeta: Path) -> None:
        # graficamos los puntos y las dos curvas ajustadas
        graf, ax = plt.subplots(figsize=(8.5, 4.5))
        df_esp = exp.df_espaciamiento
        mod = exp.resultados_modelado
        if df_esp is not None and not df_esp.empty and mod:
            muestra = df_esp.sample(n=min(2500, len(df_esp)), random_state=42)
            ax.scatter(muestra["espaciamiento_s10_m"], muestra["velocidad_m_s"], s=8, alpha=0.25, label="Datos")
            s_grid = np.linspace(df_esp["espaciamiento_s10_m"].min(), df_esp["espaciamiento_s10_m"].max(), 120)
            lin = mod["lineal"]
            wei = mod["weidmann"]
            ax.plot(s_grid, modelo_lineal(s_grid, lin["a"], lin["b"]), "--", linewidth=2, label="Lineal")
            ax.plot(s_grid, modelo_weidmann(s_grid, wei["v0"], wei["T"], wei["l"]), linewidth=2, label="Weidmann")
            ax.legend()
        ax.set_title(f"6. Espaciamiento frente a velocidad ({exp.nombre})")
        ax.set_xlabel("Espaciamiento medio s10 (m)")
        ax.set_ylabel("Rapidez v (m/s)")
        ax.grid(True, alpha=0.25)
        self._guardar(graf, carpeta, "graf_6_espaciamiento_velocidad")

    def _graf_7_residuos_modelos(self, exp, carpeta: Path) -> None:
        # comparamos los residuos de ambos modelos
        graf, ejes = plt.subplots(1, 2, figsize=(11, 4))
        df_esp = exp.df_espaciamiento
        if df_esp is not None and not df_esp.empty and "residuo_lineal_m_s" in df_esp.columns:
            muestra = df_esp.sample(n=min(2000, len(df_esp)), random_state=42)
            ejes[0].scatter(muestra["espaciamiento_s10_m"], muestra["residuo_lineal_m_s"], s=8, alpha=0.3)
            ejes[0].axhline(0, color="red", linestyle="--", linewidth=1)
            ejes[0].set_title("Residuos Lineal")
            ejes[0].set_xlabel("Espaciamiento s10 (m)")
            ejes[0].set_ylabel("Residuo (m/s)")

            ejes[1].scatter(muestra["espaciamiento_s10_m"], muestra["residuo_weidmann_m_s"], s=8, alpha=0.3, color="#d95f02")
            ejes[1].axhline(0, color="red", linestyle="--", linewidth=1)
            ejes[1].set_title("Residuos Weidmann")
            ejes[1].set_xlabel("Espaciamiento s10 (m)")
            ejes[1].set_ylabel("Residuo (m/s)")
        graf.suptitle(f"7. Grafico de residuos ({exp.nombre})")
        self._guardar(graf, carpeta, "graf_7_residuos_modelos")

    def _graf_8_flujo_densidad(self, experimentos, carpeta: Path) -> None:
        # comparamos densidad media vs flujo especifico entre experimentos
        graf, ax = plt.subplots(figsize=(8, 4.2))
        rhos = [exp.resultados_colectivos.get("densidad_media_personas_m2", 0.0) for exp in experimentos]
        qs = [exp.resultados_colectivos.get("flujo_especifico_medio_q_personas_m_s", 0.0) for exp in experimentos]
        ax.scatter(rhos, qs, s=65, color="#126782")
        for exp, r, q in zip(experimentos, rhos, qs):
            ax.annotate(exp.nombre[-2:], (r, q), xytext=(5, 4), textcoords="offset points", fontsize=8)
        ax.set_title("8. Comparacion de flujo y densidad")
        ax.set_xlabel("Densidad media (peatones/m²)")
        ax.set_ylabel("Flujo especifico q (peatones / (m*s))")
        ax.grid(True, alpha=0.25)
        self._guardar(graf, carpeta, "graf_8_flujo_densidad")
