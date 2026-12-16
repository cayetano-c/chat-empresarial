# Resultados estadisticos - Chat Empresarial G6

## 0. Limpieza de datos

- filas_leidas: 90
- descartadas_por_error_http_o_vacias: 0
- disponibilidad_%: 100.0
- disponibilidad_ic95_%: [95.91; 100.00]
- atipicos_marcados: 4
- filas_validas: 90

## 1. Tiempos de respuesta

| Operacion | Sede | n | Media (s) | Mediana | DE | Min | Max | P95 | IC95 inf | IC95 sup |
|---|---|---|---|---|---|---|---|---|---|---|
| enviar | Local | 30 | 0.0567 | 0.0417 | 0.0774 | 0.0194 | 0.4547 | 0.0881 | 0.0278 | 0.0856 |
| historial | Local | 30 | 0.0395 | 0.0347 | 0.0196 | 0.0175 | 0.1014 | 0.0761 | 0.0322 | 0.0468 |
| health | Local | 30 | 0.0124 | 0.0109 | 0.0052 | 0.0056 | 0.0240 | 0.0225 | 0.0105 | 0.0144 |

### Tabla de frecuencias - tiempo de envio (ambas sedes, regla de Sturges)

| Intervalo (s) | f | fr | F | Fr |
|---|---|---|---|---|
| [0.0194, 0.0920) | 28 | 0.9333 | 28 | 0.9333 |
| [0.0920, 0.1645) | 1 | 0.0333 | 29 | 0.9667 |
| [0.1645, 0.2371) | 0 | 0.0000 | 29 | 0.9667 |
| [0.2371, 0.3096) | 0 | 0.0000 | 29 | 0.9667 |
| [0.3096, 0.3821) | 0 | 0.0000 | 29 | 0.9667 |
| [0.3821, 0.4547) | 1 | 0.0333 | 30 | 1.0000 |

### Pruebas de hipotesis (envio de mensajes, alfa = 0.05)

- **Sede Local**: Shapiro-Wilk W = 0.3751, p = 0.0000 (no normal). Prueba usada: Wilcoxon de rango con signo. H0: mu >= 2.0 s vs H1: mu < 2.0 s. t(29) = -137.573, p_t = 1.11e-42; Wilcoxon p = 9.31e-10. Decision: se rechaza H0. Mediciones bajo 2 s: 100.0 %.
