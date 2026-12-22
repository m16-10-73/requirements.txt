import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

# ==============================================================================
# CONFIGURACIÓN DE PÁGINA Y ESTILO EJECUTIVO / CORPORATIVO
# ==============================================================================
st.set_page_config(
    page_title="Boletín Semanal Ejecutivo · Región de Coquimbo",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .stApp { background-color: #F4F6F9; }
    .header-box {
        background: linear-gradient(135deg, #0B1F3A 0%, #1E3A5F 100%);
        color: #FFFFFF;
        padding: 1.5rem 2rem;
        border-radius: 10px;
        border-bottom: 4px solid #C59B27;
        margin-bottom: 1.1rem;
    }
    .header-box h1 { color: #FFFFFF; font-size: 1.75rem; margin: 0 0 0.25rem 0; font-weight: 700; }
    .header-box p { color: #DCE6F2; margin: 0; font-size: 0.95rem; }
    .badge-gold {
        display: inline-block;
        background-color: #C59B27;
        color: #0B1F3A;
        font-weight: 700;
        font-size: 0.72rem;
        padding: 0.2rem 0.65rem;
        border-radius: 4px;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 0.5rem;
    }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 3px solid #1E3A5F;
        border-radius: 8px;
        padding: 1rem 1.1rem;
        height: 100%;
        box-shadow: 0 1px 3px rgba(11,31,58,0.06);
    }
    .kpi-title { font-size: 0.78rem; font-weight: 700; color: #475569; text-transform: uppercase; letter-spacing: 0.03em; }
    .kpi-value { font-size: 1.65rem; font-weight: 800; color: #0B1F3A; margin: 0.25rem 0 0.15rem 0; line-height: 1.15; }
    .kpi-sub { font-size: 0.85rem; font-weight: 600; color: #1E3A5F; margin-bottom: 0.35rem; }
    .kpi-delta-neutral { color: #64748B; font-weight: 600; font-size: 0.8rem; }
    .source-tag {
        font-size: 0.72rem;
        color: #64748B;
        border-top: 1px dashed #CBD5E1;
        padding-top: 0.35rem;
        margin-top: 0.45rem;
    }
    .source-tag a { color: #1E3A5F; text-decoration: none; font-weight: 600; }
    .source-tag a:hover { text-decoration: underline; }
    .section-title {
        color: #0B1F3A;
        font-size: 1.18rem;
        font-weight: 700;
        border-left: 4px solid #C59B27;
        padding-left: 0.65rem;
        margin: 1.45rem 0 0.8rem 0;
    }
    .macro-strip {
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
        padding: 0.75rem 1.1rem;
        margin-bottom: 1rem;
        font-size: 0.88rem;
        color: #0B1F3A;
        line-height: 1.6;
    }
    .news-card, .emp-card, .propuesta-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 4px solid #1E3A5F;
        border-radius: 6px;
        padding: 0.9rem 1.1rem;
        margin-bottom: 0.7rem;
    }
    .emp-card { border-left: 1px solid #E2E8F0; border-top: 3px solid #C59B27; }
    .propuesta-card { border-left: 4px solid #0B1F3A; }
    .news-meta {
        font-size: 0.74rem;
        font-weight: 700;
        color: #9A7410;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ==============================================================================
# CONEXIÓN AUTOMÁTICA A INDICADORES MACRO (SOLO API EN VIVO mindicador.cl)
# ==============================================================================
@st.cache_data(ttl=3600)
def obtener_macro_en_vivo() -> dict:
    vacio = {
        "dolar": None,
        "dolar_fecha": "s/d",
        "uf": None,
        "utm": None,
        "ipc": None,
        "imacec": None,
        "en_vivo": False,
    }
    try:
        r = requests.get("https://mindicador.cl/api", timeout=5)
        r.raise_for_status()
        d = r.json()
        return {
            "dolar": d["dolar"]["valor"],
            "dolar_fecha": d["dolar"]["fecha"][:10],
            "uf": d["uf"]["valor"],
            "utm": d["utm"]["valor"],
            "ipc": d["ipc"]["valor"],
            "imacec": d["imacec"]["valor"],
            "en_vivo": True,
        }
    except Exception:
        return vacio

MACRO_REF = obtener_macro_en_vivo()

# ==============================================================================
# ESTRUCTURA TERRITORIAL LIMPIA (SIN CIFRAS INVENTADAS NI ESTIMACIONES)
# ==============================================================================
ESTRUCTURA_TERRITORIOS = [
    ("Región de Coquimbo", "Región", "Todas"),
    ("Provincia de Elqui", "Provincia", "Elqui"),
    ("La Serena", "Comuna", "Elqui"),
    ("Coquimbo", "Comuna", "Elqui"),
    ("Andacollo", "Comuna", "Elqui"),
    ("La Higuera", "Comuna", "Elqui"),
    ("Paihuano", "Comuna", "Elqui"),
    ("Vicuña", "Comuna", "Elqui"),
    ("Provincia de Limarí", "Provincia", "Limarí"),
    ("Ovalle", "Comuna", "Limarí"),
    ("Combarbalá", "Comuna", "Limarí"),
    ("Monte Patria", "Comuna", "Limarí"),
    ("Punitaqui", "Comuna", "Limarí"),
    ("Río Hurtado", "Comuna", "Limarí"),
    ("Provincia de Choapa", "Provincia", "Choapa"),
    ("Illapel", "Comuna", "Choapa"),
    ("Canela", "Comuna", "Choapa"),
    ("Los Vilos", "Comuna", "Choapa"),
    ("Salamanca", "Comuna", "Choapa"),
]

def base_territorios_vacia() -> dict:
    return {
        nombre: {
            "tipo": tipo,
            "provincia": prov,
            "actividad_yoy": None,
            "actividad_var": None,
            "tasa_desocupacion": None,
            "ocupados": None,
            "informalidad": None,
            "nuevas_empresas": None,
            "ocupacion_hotelera": None,
            "exportaciones_musd": None,
            "fuente": "Sin dato cargado",
        }
        for nombre, tipo, prov in ESTRUCTURA_TERRITORIOS
    }

INDICADORES_FILE = Path("indicadores_territoriales_coquimbo.json")
NOTICIAS_FILE = Path("noticias_semanales_coquimbo.json")
EMPRESAS_FILE = Path("empresas_destacadas_coquimbo.json")
VACANTES_FILE = Path("vacantes_coquimbo.json")
PROPUESTAS_FILE = Path("propuestas_boletin.json")

CATEGORIAS_NOTICIAS = [
    "Agro",
    "Minería",
    "Turismo",
    "Inversión y Proyecciones",
    "Sequía",
    "Desaladoras",
    "Urbanismo y Calles",
    "Riesgos de Incendios",
    "Empleo y Empresas",
]

RUBROS_EMPRESAS = [
    "Minería",
    "Agroindustria y Exportación",
    "Energía y Agua",
    "Logística y Puertos",
    "Comercio y Retail",
    "Construcción e Ingeniería",
    "Turismo y Servicios",
]

def _cargar_json(ruta: Path, por_defecto):
    if ruta.exists():
        try:
            return json.loads(ruta.read_text(encoding="utf-8"))
        except Exception:
            return por_defecto
    return por_defecto

def _guardar_json(ruta: Path, datos) -> None:
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

def _to_float(val):
    if pd.isna(val) or str(val).strip() == "":
        return None
    try:
        return float(str(val).replace(".", "").replace(",", ".")) if "," in str(val) and "." in str(val) else float(str(val).replace(",", "."))
    except Exception:
        return None

def _to_int(val):
    f = _to_float(val)
    return int(round(f)) if f is not None else None

def fmt_miles(n) -> str:
    return f"{int(n):,}".replace(",", ".") if n is not None else "s/d"

def fmt_dec(x, dec: int = 1) -> str:
    if x is None:
        return "s/d"
    return f"{float(x):,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def calcular_desocupados(ocupados, tasa_pct):
    if ocupados is None or tasa_pct is None:
        return None
    t = tasa_pct / 100.0
    if t >= 1.0 or t < 0:
        return None
    return round((ocupados / (1.0 - t)) - ocupados)

# Estado inicial limpio
if "territorios" not in st.session_state:
    st.session_state.territorios = _cargar_json(INDICADORES_FILE, base_territorios_vacia())
if "noticias_semana" not in st.session_state:
    st.session_state.noticias_semana = _cargar_json(NOTICIAS_FILE, [])
if "empresas_destacadas" not in st.session_state:
    st.session_state.empresas_destacadas = _cargar_json(EMPRESAS_FILE, [])
if "vacantes_activas" not in st.session_state:
    st.session_state.vacantes_activas = _cargar_json(VACANTES_FILE, [])
if "propuestas" not in st.session_state:
    st.session_state.propuestas = _cargar_json(PROPUESTAS_FILE, [])

TERRITORIOS = st.session_state.territorios

# ==============================================================================
# BARRA LATERAL: FILTROS, PLANTILLA Y CARGA DE CSV OFICIAL
# ==============================================================================
with st.sidebar:
    st.markdown("### Panel de Control")
    nivel = st.radio("Nivel territorial", ["Región", "Provincia", "Comuna"], index=0)

    if nivel == "Región":
        seleccion = "Región de Coquimbo"
    elif nivel == "Provincia":
        seleccion = st.selectbox(
            "Selecciona una provincia",
            ["Provincia de Elqui", "Provincia de Limarí", "Provincia de Choapa"],
        )
    else:
        comunas = [k for k, v in TERRITORIOS.items() if v["tipo"] == "Comuna"]
        seleccion = st.selectbox("Selecciona una comuna", sorted(comunas))

    semanas_disp = sorted(list({n["semana"] for n in st.session_state.noticias_semana}), reverse=True)
    if not semanas_disp:
        semanas_disp = [f"Edición {datetime.now().strftime('%d %b %Y')}"]
    semana_sel = st.selectbox("Edición semanal", semanas_disp)

    st.markdown("---")
    if st.button("🔄 Actualizar macro en vivo", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.markdown("### Cargar Indicadores (CSV)")
    plantilla_df = pd.DataFrame(
        [
            {
                "territorio": k,
                "tasa_desocupacion": v["tasa_desocupacion"] if v["tasa_desocupacion"] is not None else "",
                "ocupados": v["ocupados"] if v["ocupados"] is not None else "",
                "informalidad": v["informalidad"] if v["informalidad"] is not None else "",
                "actividad_yoy": v["actividad_yoy"] if v["actividad_yoy"] is not None else "",
                "actividad_var": v["actividad_var"] or "",
                "nuevas_empresas": v["nuevas_empresas"] if v["nuevas_empresas"] is not None else "",
                "ocupacion_hotelera": v["ocupacion_hotelera"] if v["ocupacion_hotelera"] is not None else "",
                "exportaciones_musd": v["exportaciones_musd"] if v["exportaciones_musd"] is not None else "",
                "fuente": v["fuente"] if v["fuente"] != "Sin dato cargado" else "",
            }
            for k, v in TERRITORIOS.items()
        ]
    )
    st.download_button(
        "⬇️ Descargar plantilla CSV",
        data=plantilla_df.to_csv(index=False).encode("utf-8-sig"),
        file_name="plantilla_indicadores_coquimbo.csv",
        mime="text/csv",
        use_container_width=True,
    )

    archivo_csv = st.file_uploader("Subir CSV completado", type=["csv"])
    if archivo_csv is not None:
        try:
            df_in = pd.read_csv(archivo_csv)
            actualizados = 0
            for _, row in df_in.iterrows():
                terr = str(row.get("territorio", "")).strip()
                if terr in st.session_state.territorios:
                    t = st.session_state.territorios[terr]
                    if "tasa_desocupacion" in df_in.columns and _to_float(row.get("tasa_desocupacion")) is not None:
                        t["tasa_desocupacion"] = _to_float(row.get("tasa_desocupacion"))
                    if "ocupados" in df_in.columns and _to_int(row.get("ocupados")) is not None:
                        t["ocupados"] = _to_int(row.get("ocupados"))
                    if "informalidad" in df_in.columns and _to_float(row.get("informalidad")) is not None:
                        t["informalidad"] = _to_float(row.get("informalidad"))
                    if "actividad_yoy" in df_in.columns and _to_float(row.get("actividad_yoy")) is not None:
                        t["actividad_yoy"] = _to_float(row.get("actividad_yoy"))
                    if "actividad_var" in df_in.columns and str(row.get("actividad_var", "")).strip() not in ["", "nan"]:
                        t["actividad_var"] = str(row.get("actividad_var")).strip()
                    if "nuevas_empresas" in df_in.columns and _to_int(row.get("nuevas_empresas")) is not None:
                        t["nuevas_empresas"] = _to_int(row.get("nuevas_empresas"))
                    if "ocupacion_hotelera" in df_in.columns and _to_float(row.get("ocupacion_hotelera")) is not None:
                        t["ocupacion_hotelera"] = _to_float(row.get("ocupacion_hotelera"))
                    if "exportaciones_musd" in df_in.columns and _to_float(row.get("exportaciones_musd")) is not None:
                        t["exportaciones_musd"] = _to_float(row.get("exportaciones_musd"))
                    if "fuente" in df_in.columns and str(row.get("fuente", "")).strip() not in ["", "nan"]:
                        t["fuente"] = str(row.get("fuente")).strip()
                    actualizados += 1
            _guardar_json(INDICADORES_FILE, st.session_state.territorios)
            st.success(f"{actualizados} territorio(s) actualizado(s) desde CSV.")
        except Exception as e:
            st.error(f"Error al leer CSV: {e}")

    st.markdown("---")
    estado_api = "🟢 API en vivo" if MACRO_REF["en_vivo"] else "🔴 Sin conexión API"
    st.caption(f"**Macro mindicador.cl:** {estado_api}")

# ==============================================================================
# ENCABEZADO EJECUTIVO + CINTA MACRO REAL
# ==============================================================================
data = TERRITORIOS[seleccion]
desocupados = calcular_desocupados(data["ocupados"], data["tasa_desocupacion"])
fuerza_trabajo = (data["ocupados"] + desocupados) if (data["ocupados"] is not None and desocupados is not None) else None

st.markdown(
    f"""
    <div class="header-box">
        <span class="badge-gold">{semana_sel} · {data["tipo"]}</span>
        <h1>Boletín Económico Ejecutivo · {seleccion}</h1>
        <p>Solo cifras en vivo (API) o cargadas por el usuario desde fuentes oficiales</p>
    </div>
    """,
    unsafe_allow_html=True,
)

dolar_txt = f"${fmt_dec(MACRO_REF['dolar'], 2)}" if MACRO_REF["dolar"] is not None else "s/d"
uf_txt = f"${fmt_dec(MACRO_REF['uf'], 2)}" if MACRO_REF["uf"] is not None else "s/d"
utm_txt = f"${fmt_miles(round(MACRO_REF['utm']))}" if MACRO_REF["utm"] is not None else "s/d"
ipc_txt = f"{fmt_dec(MACRO_REF['ipc'], 1)}%" if MACRO_REF["ipc"] is not None else "s/d"
imacec_txt = f"{fmt_dec(MACRO_REF['imacec'], 1)}%" if MACRO_REF["imacec"] is not None else "s/d"

st.markdown(
    f"""
    <div class="macro-strip">
        <strong>Indicadores Macro en Vivo:</strong> &nbsp;
        💵 <strong>Dólar:</strong> {dolar_txt} <span style="color:#64748B;">({MACRO_REF["dolar_fecha"]})</span> &nbsp;|&nbsp;
        📊 <strong>UF:</strong> {uf_txt} &nbsp;|&nbsp;
        <strong>UTM:</strong> {utm_txt} &nbsp;|&nbsp;
        <strong>IPC:</strong> {ipc_txt} &nbsp;|&nbsp;
        <strong>Imacec:</strong> {imacec_txt}
        <br>
        <span style="font-size:0.76rem; color:#64748B;">
            Fuente en vivo: <a href="https://mindicador.cl/" target="_blank">mindicador.cl (Banco Central)</a>
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# TARJETAS KPI (MUESTRAN 's/d' SI NO HAY DATO REAL CARGADO)
# ==============================================================================
c1, c2, c3, c4 = st.columns(4)

with c1:
    act_val = f"+{fmt_dec(data['actividad_yoy'])}%" if data["actividad_yoy"] is not None else "s/d"
    act_var = data["actividad_var"] or "Pendiente de carga"
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Actividad Económica</div>
            <div class="kpi-value">{act_val}</div>
            <div class="kpi-sub">Interanual (YoY)</div>
            <div class="kpi-delta-neutral">{act_var}</div>
            <div class="source-tag">Fuente: {data["fuente"]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c2:
    des_val = f"{fmt_dec(data['tasa_desocupacion'])}%" if data["tasa_desocupacion"] is not None else "s/d"
    des_per = f"{fmt_miles(desocupados)} personas desocupadas" if desocupados is not None else "Personas: s/d"
    inf_txt = f"Informalidad: {fmt_dec(data['informalidad'])}%" if data["informalidad"] is not None else "Informalidad: s/d"
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Tasa de Desocupación</div>
            <div class="kpi-value">{des_val}</div>
            <div class="kpi-sub">{des_per}</div>
            <div class="kpi-delta-neutral">{inf_txt}</div>
            <div class="source-tag">Fuente: {data["fuente"]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c3:
    ocu_val = fmt_miles(data["ocupados"]) if data["ocupados"] is not None else "s/d"
    ft_txt = f"FT total: {fmt_miles(fuerza_trabajo)} personas" if fuerza_trabajo is not None else "FT total: s/d"
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Ocupados / Fuerza Trabajo</div>
            <div class="kpi-value">{ocu_val}</div>
            <div class="kpi-sub">{ft_txt}</div>
            <div class="kpi-delta-neutral">Cálculo directo sobre datos cargados</div>
            <div class="source-tag">Fuente: {data["fuente"]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c4:
    emp_val = fmt_miles(data["nuevas_empresas"]) if data["nuevas_empresas"] is not None else "s/d"
    hot_txt = f"Ocupación hotelera: {fmt_dec(data['ocupacion_hotelera'])}%" if data["ocupacion_hotelera"] is not None else "Ocupación hotelera: s/d"
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Dinamismo Empresarial</div>
            <div class="kpi-value">{emp_val}</div>
            <div class="kpi-sub">Nuevas empresas (RES)</div>
            <div class="kpi-delta-neutral">{hot_txt}</div>
            <div class="source-tag">Fuente: {data["fuente"]}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ==============================================================================
# GRÁFICOS INTERACTIVOS (SOLO SE DIBUJAN SI HAY DATOS CARGADOS)
# ==============================================================================
st.markdown('<div class="section-title">Análisis Comparativo Territorial</div>', unsafe_allow_html=True)

if nivel == "Región":
    comp_keys = ["Provincia de Elqui", "Provincia de Limarí", "Provincia de Choapa"]
else:
    prov_nombre = data["provincia"]
    comp_keys = [k for k, v in TERRITORIOS.items() if v["tipo"] == "Comuna" and v["provincia"] == prov_nombre]

comp_df = pd.DataFrame(
    [
        {
            "Territorio": k.replace("Provincia de ", ""),
            "Desocupación (%)": TERRITORIOS[k]["tasa_desocupacion"],
            "Ocupación Hotelera (%)": TERRITORIOS[k]["ocupacion_hotelera"],
        }
        for k in comp_keys
    ]
)

g1, g2 = st.columns(2)
with g1:
    df_des_plot = comp_df.dropna(subset=["Desocupación (%)"])
    if df_des_plot.empty:
        st.info("Sin datos de desocupación cargados para graficar. Sube un CSV en la barra lateral.")
    else:
        fig_emp = px.bar(df_des_plot, x="Territorio", y="Desocupación (%)", text="Desocupación (%)", title="Desocupación (%)", color_discrete_sequence=["#0B1F3A"])
        fig_emp.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        fig_emp.update_layout(height=320, margin=dict(l=20, r=20, t=45, b=20), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
        st.plotly_chart(fig_emp, use_container_width=True)

with g2:
    df_hot_plot = comp_df.dropna(subset=["Ocupación Hotelera (%)"])
    if df_hot_plot.empty:
        st.info("Sin datos de ocupación hotelera cargados para graficar. Sube un CSV en la barra lateral.")
    else:
        fig_hot = px.bar(df_hot_plot, x="Territorio", y="Ocupación Hotelera (%)", text="Ocupación Hotelera (%)", title="Ocupación Hotelera (%)", color_discrete_sequence=["#C59B27"])
        fig_hot.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        fig_hot.update_layout(height=320, margin=dict(l=20, r=20, t=45, b=20), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF")
        st.plotly_chart(fig_hot, use_container_width=True)

# ==============================================================================
# NOTICIAS, EMPRESAS, VACANTES Y PROPUESTAS (INICIAN VACÍOS, SIN MAQUETA)
# ==============================================================================
st.markdown(f'<div class="section-title">Noticias Clave de la Semana · {semana_sel}</div>', unsafe_allow_html=True)
col_news_feed, col_news_add = st.columns([1.5, 1])
with col_news_feed:
    noticias_vis = [n for n in st.session_state.noticias_semana if n["semana"] == semana_sel]
    if not noticias_vis:
        st.info("No hay noticias publicadas aún en esta edición.")
    for n in noticias_vis:
        url_html = f' · <a href="{n["url"]}" target="_blank" style="color:#1E3A5F; font-weight:600; text-decoration:none;">Ver fuente</a>' if n.get("url") else ""
        st.markdown(f'<div class="news-card"><div class="news-meta">{n["categoria"]} · {n["territorio"]}</div><div style="font-size:1rem; font-weight:700; color:#0B1F3A;">{n["titular"]}</div><div style="font-size:0.87rem; color:#334155;">{n["resumen"]}</div><div style="font-size:0.75rem; color:#64748B;">Fuente: <strong>{n["fuente"]}</strong>{url_html}</div></div>', unsafe_allow_html=True)

with col_news_add:
    with st.form("form_noticia", clear_on_submit=True):
        st.markdown("**Publicar noticia**")
        n_sem = st.text_input("Semana", value=semana_sel)
        n_cat = st.selectbox("Tema", CATEGORIAS_NOTICIAS)
        n_terr = st.selectbox("Territorio", list(TERRITORIOS.keys()), index=list(TERRITORIOS.keys()).index(seleccion))
        n_tit = st.text_input("Titular")
        n_res = st.text_area("Resumen", height=75)
        n_fue = st.text_input("Fuente oficial / medio")
        n_url = st.text_input("Enlace")
        if st.form_submit_button("Agregar noticia") and n_tit.strip():
            st.session_state.noticias_semana.insert(0, {"semana": n_sem.strip(), "categoria": n_cat, "territorio": n_terr, "titular": n_tit.strip(), "resumen": n_res.strip(), "fuente": n_fue.strip(), "url": n_url.strip()})
            _guardar_json(NOTICIAS_FILE, st.session_state.noticias_semana)
            st.rerun()

st.markdown('<div class="section-title">Empresas Destacadas y Ofertas de Trabajo</div>', unsafe_allow_html=True)
tab_emp, tab_vac = st.tabs(["🏢 Empresas Destacadas", "💼 Ofertas Publicadas"])

with tab_emp:
    if not st.session_state.empresas_destacadas:
        st.info("Sin empresas registradas aún.")
    for e in st.session_state.empresas_destacadas:
        link_e = f' · <a href="{e["url"]}" target="_blank">Fuente</a>' if e.get("url") else ""
        st.markdown(f'<div class="emp-card"><div class="news-meta">{e["rubro"]} · {e["territorio"]}</div><div style="font-weight:700; color:#0B1F3A;">{e["empresa"]}</div><div style="font-size:0.87rem;">{e["criterio"]}</div><div style="font-size:0.75rem; color:#64748B;">Fuente: {e["fuente"]}{link_e}</div></div>', unsafe_allow_html=True)
    with st.expander("➕ Agregar empresa"):
        with st.form("form_emp", clear_on_submit=True):
            e_nom = st.text_input("Empresa")
            e_rub = st.selectbox("Rubro", RUBROS_EMPRESAS)
            e_ter = st.selectbox("Territorio", list(TERRITORIOS.keys()), index=list(TERRITORIOS.keys()).index(seleccion), key="e_ter")
            e_cri = st.text_area("Motivo / aporte", height=70)
            e_fue = st.text_input("Fuente")
            e_url = st.text_input("Enlace", key="e_url")
            if st.form_submit_button("Guardar empresa") and e_nom.strip():
                st.session_state.empresas_destacadas.insert(0, {"empresa": e_nom.strip(), "rubro": e_rub, "territorio": e_ter, "criterio": e_cri.strip(), "fuente": e_fue.strip(), "url": e_url.strip()})
                _guardar_json(EMPRESAS_FILE, st.session_state.empresas_destacadas)
                st.rerun()

with tab_vac:
    if not st.session_state.vacantes_activas:
        st.info("Sin ofertas laborales registradas aún.")
    else:
        st.dataframe(pd.DataFrame(st.session_state.vacantes_activas), use_container_width=True, hide_index=True)
    with st.expander("➕ Agregar oferta"):
        with st.form("form_vac", clear_on_submit=True):
            v_emp = st.text_input("Empresa / portal")
            v_rub = st.selectbox("Rubro", RUBROS_EMPRESAS, key="v_rub")
            v_ter = st.selectbox("Territorio", list(TERRITORIOS.keys()), index=list(TERRITORIOS.keys()).index(seleccion), key="v_ter")
            v_car = st.text_input("Cargo / vacantes")
            v_url = st.text_input("Enlace al aviso")
            if st.form_submit_button("Guardar oferta") and v_emp.strip() and v_car.strip():
                st.session_state.vacantes_activas.insert(0, {"empresa": v_emp.strip(), "rubro": v_rub, "territorio": v_ter, "cargo": v_car.strip(), "fecha_revision": datetime.now().strftime("%Y-%m-%d"), "url": v_url.strip()})
                _guardar_json(VACANTES_FILE, st.session_state.vacantes_activas)
                st.rerun()

st.markdown('<div class="section-title">Espacio para Propuestas y Líneas de Acción</div>', unsafe_allow_html=True)
col_form, col_list = st.columns([1, 1.4])
with col_form:
    with st.form("form_propuesta", clear_on_submit=True):
        p_ter = st.selectbox("Territorio", list(TERRITORIOS.keys()), index=list(TERRITORIOS.keys()).index(seleccion), key="p_ter")
        p_eje = st.selectbox("Eje", ["Inversión y Negocios", "Infraestructura y Logística", "Productividad Hídrica", "Empleo y Capacitación", "Turismo e Inversión"])
        p_tit = st.text_input("Título")
        p_det = st.text_area("Descripción / impacto", height=85)
        if st.form_submit_button("Guardar propuesta") and p_tit.strip():
            st.session_state.propuestas.insert(0, {"territorio": p_ter, "eje": p_eje, "titulo": p_tit.strip(), "detalle": p_det.strip(), "fecha": datetime.now().strftime("%Y-%m-%d")})
            _guardar_json(PROPUESTAS_FILE, st.session_state.propuestas)
            st.rerun()
with col_list:
    if not st.session_state.propuestas:
        st.info("No hay propuestas registradas todavía.")
    for p in st.session_state.propuestas:
        st.markdown(f'<div class="propuesta-card"><div style="font-size:0.75rem; color:#C59B27; font-weight:700; text-transform:uppercase;">{p["territorio"]} · {p["eje"]} · {p["fecha"]}</div><div style="font-size:1rem; font-weight:700; color:#0B1F3A;">{p["titulo"]}</div><div style="font-size:0.88rem; color:#334155;">{p["detalle"]}</div></div>', unsafe_allow_html=True)

st.markdown("---")
st.caption("**Nota metodológica:** Los indicadores macroeconómicos se consultan en vivo desde `mindicador.cl` (Banco Central). Cualquier otro dato regional, provincial o comunal se muestra como `s/d` hasta ser cargado mediante CSV oficial.")
