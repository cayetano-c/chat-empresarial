"""Analisis estadistico del Chat Empresarial (G6).

Uso:  python analisis.py <carpeta_datos> <carpeta_salida>

Lee de <carpeta_datos> (los que existan):
  tiempos_sedeA.csv, tiempos_sedeB.csv   (de medir_tiempos.ps1)
  encuesta.csv                           (plantilla_encuesta.csv llena)
  registro_uso.csv, sesiones.csv, mensajes.csv  (de exportar_registros.py)

Escribe en <carpeta_salida>: resultados.md, resultados.json, datos_limpios.csv y graficos .png
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ALFA = 0.05
UMBRAL = 2.0  # segundos (RNF-01)
COLOR = {"A": "#14213D", "B": "#8C1D40", "L": "#E3A72F", "Local": "#14213D"}
ITEMS = {
    "p1_login_facil": "P1 Inicio de sesion facil",
    "p2_enviar_rapido": "P2 Encontre rapido como enviar",
    "p3_historial_claro": "P3 Historial claro",
    "p4_mensajes_rapidos": "P4 Mensajes llegaron rapido",
    "p5_confianza": "P5 Confio en la proteccion",
    "p6_datos_claros": "P6 Claro que datos se guardan",
    "p7_usaria_en_vez_de_whatsapp": "P7 Lo usaria en vez de WhatsApp",
}


def descriptivos(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    q1, q3 = np.percentile(x, [25, 75])
    sd = x.std(ddof=1) if n > 1 else 0.0
    return {"n": n, "media": x.mean(), "mediana": np.median(x), "de": sd,
            "cv_%": 100 * sd / x.mean() if x.mean() else np.nan,
            "min": x.min(), "q1": q1, "q3": q3, "max": x.max(), "p95": np.percentile(x, 95)}


def ic_media(x, conf=0.95):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2:
        return (np.nan, np.nan)
    se = x.std(ddof=1) / np.sqrt(n)
    t = stats.t.ppf(1 - (1 - conf) / 2, n - 1)
    return (x.mean() - t * se, x.mean() + t * se)


def fmt(v, d=4):
    if isinstance(v, (int, np.integer)):
        return str(v)
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    return f"{v:.{d}f}"


def tabla_md(filas, columnas):
    out = ["| " + " | ".join(columnas) + " |", "|" + "---|" * len(columnas)]
    for f in filas:
        out.append("| " + " | ".join(fmt(c) if not isinstance(c, str) else c for c in f) + " |")
    return "\n".join(out)


def cargar_tiempos(carpeta):
    partes = []
    for p in sorted(carpeta.glob("tiempos_sede*.csv")) + sorted(carpeta.glob("piloto_*.csv")):
        partes.append(pd.read_csv(p, dtype={"sede": str}))
    if not partes:
        return None, {}
    df = pd.concat(partes, ignore_index=True)
    limpieza = {"filas_leidas": len(df)}
    df["segundos"] = pd.to_numeric(df["segundos"], errors="coerce")
    df["codigo"] = pd.to_numeric(df["codigo"], errors="coerce")
    ok = df["codigo"].between(200, 299) & df["segundos"].notna() & (df["segundos"] > 0)
    limpieza["descartadas_por_error_http_o_vacias"] = int((~ok).sum())
    # RNF-02: proporcion de peticiones exitosas, con intervalo de Wilson al 95 %
    n_tot, n_ok = len(df), int(ok.sum())
    if n_tot:
        ci = stats.binomtest(n_ok, n_tot).proportion_ci(confidence_level=0.95, method="wilson")
        limpieza["disponibilidad_%"] = round(100 * n_ok / n_tot, 2)
        limpieza["disponibilidad_ic95_%"] = f"[{100*ci.low:.2f}; {100*ci.high:.2f}]"
    df = df[ok].copy()
    # valores atipicos (regla de Tukey 1.5*RIC): se marcan, no se borran
    df["atipico"] = False
    for (s, op), g in df.groupby(["sede", "operacion"]):
        q1, q3 = g["segundos"].quantile([0.25, 0.75])
        ric = q3 - q1
        m = (g["segundos"] < q1 - 1.5 * ric) | (g["segundos"] > q3 + 1.5 * ric)
        df.loc[g.index[m], "atipico"] = True
    limpieza["atipicos_marcados"] = int(df["atipico"].sum())
    limpieza["filas_validas"] = len(df)
    return df, limpieza


def analizar_tiempos(df, salida, R, md):
    SEDES = sorted(df["sede"].astype(str).unique())
    md.append("## 1. Tiempos de respuesta\n")
    filas = []
    R["tiempos"] = {}
    for op in ["enviar", "historial", "health"]:
        for s in SEDES:
            x = df[(df.operacion == op) & (df.sede == s)]["segundos"]
            if len(x) == 0:
                continue
            d = descriptivos(x)
            lo, hi = ic_media(x)
            d["ic95_inf"], d["ic95_sup"] = lo, hi
            R["tiempos"][f"{op}_{s}"] = d
            filas.append([op, s, d["n"], d["media"], d["mediana"], d["de"], d["min"], d["max"], d["p95"], lo, hi])
    md.append(tabla_md(filas, ["Operacion", "Sede", "n", "Media (s)", "Mediana", "DE", "Min", "Max", "P95", "IC95 inf", "IC95 sup"]))
    md.append("")

    # Tabla de frecuencias del envio (todas las mediciones)
    x = df[df.operacion == "enviar"]["segundos"]
    if len(x) > 0:
        k = int(np.ceil(1 + 3.322 * np.log10(len(x))))  # Sturges
        frec, bordes = np.histogram(x, bins=k)
        acum = np.cumsum(frec)
        filas = [[f"[{bordes[i]:.4f}, {bordes[i+1]:.4f})", int(frec[i]), frec[i] / len(x), int(acum[i]), acum[i] / len(x)] for i in range(k)]
        md.append("### Tabla de frecuencias - tiempo de envio (ambas sedes, regla de Sturges)\n")
        md.append(tabla_md(filas, ["Intervalo (s)", "f", "fr", "F", "Fr"]))
        md.append("")

    # Pruebas para el envio de mensajes
    R["pruebas"] = {}
    md.append("### Pruebas de hipotesis (envio de mensajes, alfa = 0.05)\n")
    for s in SEDES:
        x = df[(df.operacion == "enviar") & (df.sede == s)]["segundos"].to_numpy()
        if len(x) < 3:
            continue
        sw = stats.shapiro(x)
        t = stats.ttest_1samp(x, UMBRAL, alternative="less")
        w = stats.wilcoxon(x - UMBRAL, alternative="less")
        R["pruebas"][f"sede_{s}"] = {"shapiro_W": sw.statistic, "shapiro_p": sw.pvalue,
                                     "t": t.statistic, "gl": len(x) - 1, "t_p": t.pvalue,
                                     "wilcoxon_V": w.statistic, "wilcoxon_p": w.pvalue,
                                     "proporcion_bajo_2s": float(np.mean(x < UMBRAL))}
        normal = sw.pvalue >= ALFA
        p_dec = t.pvalue if normal else w.pvalue
        prueba = "t de una muestra" if normal else "Wilcoxon de rango con signo"
        md.append(f"- **Sede {s}**: Shapiro-Wilk W = {sw.statistic:.4f}, p = {sw.pvalue:.4f} "
                  f"({'normal' if normal else 'no normal'}). Prueba usada: {prueba}. "
                  f"H0: mu >= {UMBRAL} s vs H1: mu < {UMBRAL} s. t({len(x)-1}) = {t.statistic:.3f}, p_t = {t.pvalue:.3g}; "
                  f"Wilcoxon p = {w.pvalue:.3g}. Decision: {'se rechaza H0' if p_dec < ALFA else 'no se rechaza H0'}. "
                  f"Mediciones bajo 2 s: {100*np.mean(x < UMBRAL):.1f} %.")
    xa = df[(df.operacion == "enviar") & (df.sede == "A")]["segundos"].to_numpy()
    xb = df[(df.operacion == "enviar") & (df.sede == "B")]["segundos"].to_numpy()
    if len(xa) >= 3 and len(xb) >= 3:
        lev = stats.levene(xa, xb)
        we = stats.ttest_ind(xb, xa, equal_var=False)
        mw = stats.mannwhitneyu(xb, xa, alternative="two-sided")
        dif = xb.mean() - xa.mean()
        se = np.sqrt(xa.var(ddof=1) / len(xa) + xb.var(ddof=1) / len(xb))
        gl = se**4 / ((xa.var(ddof=1) / len(xa))**2 / (len(xa) - 1) + (xb.var(ddof=1) / len(xb))**2 / (len(xb) - 1))
        tc = stats.t.ppf(0.975, gl)
        sp = np.sqrt((xa.var(ddof=1) + xb.var(ddof=1)) / 2)
        R["pruebas"]["A_vs_B"] = {"levene_p": lev.pvalue, "welch_t": we.statistic, "welch_gl": gl, "welch_p": we.pvalue,
                                  "mann_whitney_U": mw.statistic, "mann_whitney_p": mw.pvalue,
                                  "diferencia_medias_B_menos_A": dif, "ic95_dif": (dif - tc * se, dif + tc * se),
                                  "d_cohen": dif / sp if sp else np.nan}
        md.append(f"- **Sede B vs Sede A** (H0: mu_B = mu_A): Levene p = {lev.pvalue:.4f}; Welch t({gl:.1f}) = {we.statistic:.3f}, "
                  f"p = {we.pvalue:.3g}; Mann-Whitney U = {mw.statistic:.1f}, p = {mw.pvalue:.3g}. "
                  f"Diferencia B - A = {dif*1000:.1f} ms, IC95 [{(dif-tc*se)*1000:.1f}; {(dif+tc*se)*1000:.1f}] ms; "
                  f"d de Cohen = {dif/sp if sp else float('nan'):.2f}.")
    md.append("")

    # Graficos
    env = df[df.operacion == "enviar"]
    fig, ax = plt.subplots(figsize=(7, 4))
    for s in SEDES:
        x = env[env.sede == s]["segundos"] * 1000
        if len(x):
            ax.hist(x, bins="sturges", alpha=0.65, color=COLOR[s], label=(f"Sede {s}" if s in ("A","B") else s) + f" (n={len(x)})")
    ax.set_xlabel("Tiempo de envio (ms)"); ax.set_ylabel("Frecuencia")
    ax.set_title("Histograma del tiempo de envio de mensajes"); ax.legend()
    fig.tight_layout(); fig.savefig(salida / "g1_histograma_envio.png", dpi=160); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    ops = ["enviar", "historial", "health"]
    datos, etiquetas, colores = [], [], []
    for op in ops:
        for s in SEDES:
            x = df[(df.operacion == op) & (df.sede == s)]["segundos"] * 1000
            if len(x):
                datos.append(x); etiquetas.append(f"{op}\n" + (f"Sede {s}" if s in ("A","B") else s)); colores.append(COLOR[s])
    bp = ax.boxplot(datos, patch_artist=True)
    ax.set_xticks(range(1, len(etiquetas) + 1), etiquetas)
    for b, c in zip(bp["boxes"], colores):
        b.set_facecolor(c); b.set_alpha(0.55)
    ax.set_ylabel("Tiempo (ms)"); ax.set_title("Diagrama de caja por operacion y sede")
    fig.tight_layout(); fig.savefig(salida / "g2_cajas_operaciones.png", dpi=160); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    for s in SEDES:
        g = env[env.sede == s]
        if len(g):
            ax.plot(g["n"], g["segundos"] * 1000, marker="o", ms=3, color=COLOR[s], label=(f"Sede {s}" if s in ("A","B") else s))
    ax.set_xlabel("Numero de repeticion"); ax.set_ylabel("Tiempo de envio (ms)")
    ax.set_title("Tiempo de envio a lo largo de las repeticiones"); ax.legend()
    fig.tight_layout(); fig.savefig(salida / "g3_serie_envio.png", dpi=160); plt.close(fig)


def analizar_encuesta(p, salida, R, md):
    df = pd.read_csv(p)
    cols = [c for c in ITEMS if c in df.columns]
    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")
        df.loc[~df[c].between(1, 5), c] = np.nan
    df = df.dropna(subset=cols, how="all")
    n = len(df)
    md.append(f"## 2. Cuestionario de percepcion (n = {n})\n")
    filas, R["encuesta"] = [], {"n": n}
    for c in cols:
        x = df[c].dropna()
        frec = [int((x == k).sum()) for k in range(1, 6)]
        acuerdo = float(np.mean(x >= 4)) if len(x) else np.nan
        moda = int(x.mode().iloc[0]) if len(x) else np.nan
        R["encuesta"][c] = {"n": len(x), "media": x.mean(), "mediana": x.median(), "moda": moda, "de": x.std(ddof=1), "frec_1a5": frec, "acuerdo_%": 100 * acuerdo}
        filas.append([ITEMS[c], len(x), x.mean(), x.median(), x.std(ddof=1), *[str(f) for f in frec], f"{100*acuerdo:.0f} %"])
    md.append(tabla_md(filas, ["Item", "n", "Media", "Mediana", "DE", "1", "2", "3", "4", "5", "De acuerdo (4-5)"]))
    md.append("")
    m = df[cols].dropna()
    if len(m) >= 3 and len(cols) >= 2:
        k = len(cols)
        alfa_c = k / (k - 1) * (1 - m.var(ddof=1).sum() / m.sum(axis=1).var(ddof=1))
        R["encuesta"]["alfa_cronbach"] = alfa_c
        md.append(f"Alfa de Cronbach (consistencia interna de los {k} items): {alfa_c:.3f}\n")
    if "p4_mensajes_rapidos" in cols and "p7_usaria_en_vez_de_whatsapp" in cols:
        sub = df[["p4_mensajes_rapidos", "p7_usaria_en_vez_de_whatsapp"]].dropna()
        if len(sub) >= 5:
            rho = stats.spearmanr(sub.iloc[:, 0], sub.iloc[:, 1])
            R["encuesta"]["spearman_p4_p7"] = {"rho": rho.statistic, "p": rho.pvalue}
            md.append(f"Correlacion de Spearman entre P4 (rapidez percibida) y P7 (preferencia sobre WhatsApp): rho = {rho.statistic:.3f}, p = {rho.pvalue:.3g}\n")
    if "p8_que_mejorarias" in df.columns:
        txt = df["p8_que_mejorarias"].dropna().astype(str)
        md.append(f"Respuestas abiertas (P8): {len(txt)} (se agrupan a mano por tema en el informe).\n")

    fig, ax = plt.subplots(figsize=(8, 4.2))
    paleta = ["#8C1D40", "#D88A9E", "#CFCFCF", "#7D8BB0", "#14213D"]
    izq = np.zeros(len(cols))
    for k in range(5):
        v = np.array([R["encuesta"][c]["frec_1a5"][k] / max(R["encuesta"][c]["n"], 1) * 100 for c in cols])
        ax.barh([ITEMS[c] for c in cols], v, left=izq, color=paleta[k], label=str(k + 1))
        izq += v
    ax.invert_yaxis(); ax.set_xlabel("% de respuestas"); ax.set_xlim(0, 100)
    ax.set_title("Respuestas Likert por item (1 = muy en desacuerdo, 5 = muy de acuerdo)", fontsize=10)
    ax.legend(ncol=5, loc="lower center", bbox_to_anchor=(0.5, -0.32), frameon=False)
    fig.tight_layout(); fig.savefig(salida / "g4_likert.png", dpi=160); plt.close(fig)


def analizar_registros(carpeta, salida, R, md):
    p = carpeta / "registro_uso.csv"
    if not p.exists():
        return
    md.append("## 3. Registros del sistema\n")
    log = pd.read_csv(p)
    log["exito"] = pd.to_numeric(log["exito"], errors="coerce")
    tabla = log.groupby(["accion", "exito"]).size().reset_index(name="f")
    R["registros"] = {"eventos": len(log)}
    md.append(tabla_md([[a, "si" if e == 1 else "no", int(f)] for a, e, f in tabla.itertuples(index=False)], ["Accion", "Exito", "Frecuencia"]))
    md.append("")
    logins = log[log.accion == "login"]
    if len(logins):
        fallos = logins[logins.exito == 0]
        R["registros"]["logins"] = len(logins)
        R["registros"]["tasa_fallo_%"] = 100 * len(fallos) / len(logins)
        md.append(f"Inicios de sesion: {len(logins)}; fallidos: {len(fallos)} ({100*len(fallos)/len(logins):.1f} %).\n")
        if len(fallos):
            motivos = fallos["detalle"].fillna("").value_counts()
            md.append(tabla_md([[k or "(sin detalle)", int(v)] for k, v in motivos.items()], ["Motivo del fallo", "f"]))
            md.append("")
    ps = carpeta / "sesiones.csv"
    if ps.exists():
        se = pd.read_csv(ps)
        ini = pd.to_datetime(se["inicio"], errors="coerce", utc=True, format="mixed")
        fin = pd.to_datetime(se["fin"].fillna(se["ultima_actividad"]), errors="coerce", utc=True, format="mixed")
        dur = ((fin - ini).dt.total_seconds() / 60).dropna()
        dur = dur[dur >= 0]
        if len(dur):
            d = descriptivos(dur)
            R["registros"]["duracion_sesion_min"] = d
            md.append(f"Duracion de sesion (min): n = {d['n']}, media = {d['media']:.2f}, mediana = {d['mediana']:.2f}, DE = {d['de']:.2f}, min = {d['min']:.2f}, max = {d['max']:.2f}.\n")
    pm = carpeta / "mensajes.csv"
    if pm.exists():
        me = pd.read_csv(pm)
        por = me.groupby("de").size()
        if len(por):
            d = descriptivos(por)
            R["registros"]["mensajes_por_usuario"] = d
            md.append(f"Mensajes por usuario: {len(me)} mensajes de {len(por)} usuarios; media = {d['media']:.2f}, mediana = {d['mediana']:.1f}, DE = {d['de']:.2f}.\n")
            fig, ax = plt.subplots(figsize=(7, 3.8))
            por.sort_values(ascending=False).plot.bar(ax=ax, color="#14213D")
            ax.set_xlabel("Usuario"); ax.set_ylabel("Mensajes enviados"); ax.set_title("Mensajes enviados por usuario")
            fig.tight_layout(); fig.savefig(salida / "g5_mensajes_usuario.png", dpi=160); plt.close(fig)


def a_json(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, tuple):
        return list(o)
    return str(o)


def main():
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(1)
    datos, salida = Path(sys.argv[1]), Path(sys.argv[2])
    salida.mkdir(parents=True, exist_ok=True)
    R, md = {}, ["# Resultados estadisticos - Chat Empresarial G6\n"]
    df, limpieza = cargar_tiempos(datos)
    if df is not None:
        R["limpieza"] = limpieza
        md.append("## 0. Limpieza de datos\n")
        md.append("\n".join(f"- {k}: {v}" for k, v in limpieza.items()) + "\n")
        df.to_csv(salida / "datos_limpios.csv", index=False)
        analizar_tiempos(df, salida, R, md)
    if (datos / "encuesta.csv").exists():
        analizar_encuesta(datos / "encuesta.csv", salida, R, md)
    analizar_registros(datos, salida, R, md)
    (salida / "resultados.md").write_text("\n".join(md), encoding="utf-8")
    (salida / "resultados.json").write_text(json.dumps(R, default=a_json, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Listo. Ver {salida / 'resultados.md'}")


if __name__ == "__main__":
    main()
