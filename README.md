# Analisis Numerico y Modelado de Dinamica Peatonal (Lab 1 + Lab 2)

Programa en Python para leer trayectorias peatonales, calcular estadisticas, medir el espaciamiento con los 10 vecinos mas cercanos, ajustar los modelos lineal y de Weidmann y generar graficos.

## Instalacion en Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Ejecucion

```bash
python3 main.py --input ./data --output ./results
python3 main.py --input ./data --output ./results --fps 16 --ventana 5 --formato-grafico png
```

## Etapas del pipeline

1. **CargaExperimentos**: lee los TXT y el JSON de metadatos.
2. **PreparacionTrayectorias**: valida los datos con DataFrames y Series de pandas, filtra errores y arma las trayectorias.
3. **AnalisisIndividual**: calcula distancias, velocidades y aceleracion tangencial con arrays de numpy y compara tiempos con el Lab 1.
4. **AnalisisEstadistico**: calcula medidas estadisticas, marca valores atipicos con 1.5*IQR y suaviza la velocidad con media movil.
5. **ModeladoPeatonal**: busca los 10 vecinos mas cercanos con `cKDTree` y ajusta el modelo lineal y el de Weidmann con `curve_fit`.
6. **AnalisisEspacial**: calcula zonas, grilla de ocupacion, densidad y flujo especifico `q = rho * v`.
7. **ComparacionExperimentos**: resume los indicadores de cada experimento.
8. **ExportacionResultados**: guarda todos los CSV y JSON en la carpeta de salida.
9. **VisualizacionCientifica**: guarda los 8 graficos (`graf_1` a `graf_8`) en `results/figuras`.
