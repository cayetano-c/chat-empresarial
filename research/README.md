# research: medición y análisis estadístico

Materiales del análisis de Probabilidad y Estadística del Chat Empresarial (G6).

## Contenido

| Carpeta / archivo | Qué es |
|---|---|
| `scripts/medir_tiempos.ps1` | Mide 30 veces cada operación (health de FastAPI, enviar mensaje, cargar historial) desde Windows y guarda un CSV. |
| `scripts/medir_tiempos.sh` | Lo mismo para Linux o Codespaces. |
| `scripts/exportar_registros.py` | Exporta la tabla `usage_log`, las sesiones y los mensajes a CSV, sin contraseñas ni tokens. |
| `scripts/analisis.py` | Lee los CSV y calcula estadística descriptiva, intervalos de confianza, Shapiro-Wilk, Wilcoxon / t de Student, Wilson y los gráficos. |
| `data/piloto_local.csv` | Datos medidos el 14 de diciembre de 2026: 90 peticiones con el sistema completo en una laptop. |
| `results/` | Resultados de `analisis.py` (`resultados.md`, `resultados.json`) y gráficos (histograma, cajas, serie, normal/Q-Q y teorema central del límite). |
| `instruments/plantilla_encuesta.csv` | Encuesta de usabilidad (Likert 1 a 5). Preparada, todavía no aplicada. |

## Resultados principales (data/piloto_local.csv)

| Operación | Mediana | Media | IC 95 % de la media |
|---|---|---|---|
| Enviar mensaje | 41.8 ms | 56.7 ms | 27.8 – 85.6 ms |
| Cargar historial | 34.7 ms | 39.5 ms | 32.2 – 46.8 ms |
| Health (FastAPI) | 10.8 ms | 12.4 ms | 10.5 – 14.4 ms |

- Shapiro-Wilk rechaza la normalidad en las tres operaciones, por eso se usa Wilcoxon.
- H0: el tiempo es de 2 s o más. Se rechaza en las tres operaciones (p < 0.001).
- 90 de 90 peticiones correctas (Wilson 95 %: 95.9 % – 100 %).
- Limitación: se midió en una sola laptop, así que no incluye el retardo de la red entre sedes.

## Cómo repetir el análisis

```bash
# 1. Medir (con FastAPI y el servidor de chat encendidos)
powershell -ExecutionPolicy Bypass -File research/scripts/medir_tiempos.ps1 -Sede B -ChatHost 10.10.20.2 -AuthHost 10.10.20.3 -Usuario ana -Destino luis

# 2. Analizar (pip install pandas scipy matplotlib)
python research/scripts/analisis.py research/data research/results
```

El script pide la contraseña del usuario al empezar; no se guarda en ningún archivo.
