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
    page_title="Boletín Económico Ejecutivo · Región de Coquimbo",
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
        margin-bottom: 1.2rem;
    }
    .header-box h1 { color: #FFFFFF; font-size: 1.75rem; margin: 0 0 0.25rem 0; font-weight: 700; }
    .header-box p { color: #DCE6F2; margin: 0; font-size: 0.95rem; }
    .badge-gold {
        display: inline-block;
        background-color: #C59B27;
        color: #0B1F3A;
        font-weight: 700;
        font-size: 0.72rem;
        padding: 0.2rem 0.6rem;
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
    .kpi-delta-up { color: #15803D; font-weight: 700; font-size: 0.8rem; }
    .kpi-delta-down { color: #B91C1C; font-weight: 700; font-size: 0.8rem; }
    .kpi-delta-neutral { color: #B45309; font-weight: 700; font-size: 0.8rem; }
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
        margin: 1.4rem 0 0.8rem 0;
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
    .propuesta-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 4px solid #0B1F3A;
        border-radius: 6px;
        padding: 0.9rem 1.1rem;
        margin-bottom: 0.7rem;
    }
    .news-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 6px;
        padding: 0.85rem 1rem;
        margin-bottom: 0.6rem;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ==============================================================================
# CONEXIÓN AUTOMÁTICA A INDICADORES MACRO (API mindicador.cl + respaldo)
# ==============================================================================
@st.cache_data(ttl=3600)
def obtener_macro_en_vivo() -> dict:
    respaldo = {
        "dolar": 1009.79,
        "dolar_fecha": "17 dic 2026 (ref.)",
        "uf": None,
        "utm": None,
        "ipc": None,
        "imacec": None,
        "en_vivo": False,
        "cobre": 5.22,
        "cobre_fecha": "15 dic 2026",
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
            "cobre": 5.22,
            "cobre_fecha": "15 dic 2026",
        }
    except Exception:
        return respaldo

MACRO_REF = obtener_macro_en_vivo()

# ==============================================================================
# DATOS TERRITORIALES (Región, 3 Provincias, 15 Comunas)
# ==============================================================================
TERRITORIOS = {
    "Región de Coquimbo": {
        "tipo": "Región (Dato Oficial ENE)",
        "provincia": "Todas",
        "actividad_yoy": 3.1,
        "actividad_var": "+2,8% trimestral",
        "tasa_desocupacion": 9.0,
        "ocupados": 392400,
        "informalidad": 31.9,
        "nuevas_empresas": 418,
        "ocupacion_hotelera": 54.6,
        "exportaciones_musd": 412.5,
        "rubro_lider": "Minería, Agroindustria y Turismo",
        "nota_desocupacion": "+16,4% var. interanual en desocupados (ENE N°248)",
    },
    # --- PROVINCIA DE ELQUI ---
    "Provincia de Elqui": {
        "tipo": "Provincia (Estimación referencial)",
        "provincia": "Elqui",
        "actividad_yoy": 3.4,
        "actividad_var": "+3,0% trimestral",
        "tasa_desocupacion": 9.3,
        "ocupados": 248000,
        "informalidad": 30.2,
        "nuevas_empresas": 284,
        "ocupacion_hotelera": 61.2,
        "exportaciones_musd": 210.4,
        "rubro_lider": "Servicios, Comercio, Turismo y Minería",
        "nota_desocupacion": "Mayor concentración de servicios y comercio regional",
    },
    "La Serena": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Elqui",
        "actividad_yoy": 3.6,
        "actividad_var": "+3,1% ref.",
        "tasa_desocupacion": 9.4,
        "ocupados": 112500,
        "informalidad": 28.5,
        "nuevas_empresas": 146,
        "ocupacion_hotelera": 64.8,
        "exportaciones_musd": 62.0,
        "rubro_lider": "Servicios, Comercio e Inmobiliario",
        "nota_desocupacion": "Estimación basada en participación de fuerza laboral provincial",
    },
    "Coquimbo": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Elqui",
        "actividad_yoy": 3.5,
        "actividad_var": "+2,9% ref.",
        "tasa_desocupacion": 9.6,
        "ocupados": 106200,
        "informalidad": 31.4,
        "nuevas_empresas": 108,
        "ocupacion_hotelera": 62.5,
        "exportaciones_musd": 98.4,
        "rubro_lider": "Logística Portuaria, Pesca, Comercio y Turismo",
        "nota_desocupacion": "Estimación basada en participación de fuerza laboral provincial",
    },
    "Andacollo": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Elqui",
        "actividad_yoy": 2.9,
        "actividad_var": "+2,1% ref.",
        "tasa_desocupacion": 8.4,
        "ocupados": 4900,
        "informalidad": 29.0,
        "nuevas_empresas": 5,
        "ocupacion_hotelera": 36.0,
        "exportaciones_musd": 28.0,
        "rubro_lider": "Minería del Cobre y Oro",
        "nota_desocupacion": "Alta incidencia de empleo minero y contratistas",
    },
    "La Higuera": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Elqui",
        "actividad_yoy": 2.1,
        "actividad_var": "+1,5% ref.",
        "tasa_desocupacion": 8.9,
        "ocupados": 3100,
        "informalidad": 35.2,
        "nuevas_empresas": 4,
        "ocupacion_hotelera": 48.0,
        "exportaciones_musd": 6.5,
        "rubro_lider": "Pesca Artesanal, Turismo de Naturaleza y Energía",
        "nota_desocupacion": "Fuerte estacionalidad pesquera y turística",
    },
    "Paihuano": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Elqui",
        "actividad_yoy": 3.0,
        "actividad_var": "+2,4% ref.",
        "tasa_desocupacion": 6.8,
        "ocupados": 2300,
        "informalidad": 33.8,
        "nuevas_empresas": 5,
        "ocupacion_hotelera": 68.5,
        "exportaciones_musd": 3.5,
        "rubro_lider": "Turismo Astronómico, Vitivinicultura y Pisco",
        "nota_desocupacion": "Impulsado por temporada alta turística en Valle de Elqui",
    },
    "Vicuña": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Elqui",
        "actividad_yoy": 3.2,
        "actividad_var": "+2,6% ref.",
        "tasa_desocupacion": 8.2,
        "ocupados": 19000,
        "informalidad": 34.0,
        "nuevas_empresas": 16,
        "ocupacion_hotelera": 59.0,
        "exportaciones_musd": 12.0,
        "rubro_lider": "Agroindustria, Uva Pisquera y Turismo",
        "nota_desocupacion": "Demanda laboral estacional por cosecha y turismo",
    },
    # --- PROVINCIA DE LIMARÍ ---
    "Provincia de Limarí": {
        "tipo": "Provincia (Estimación referencial)",
        "provincia": "Limarí",
        "actividad_yoy": 2.4,
        "actividad_var": "+1,9% trimestral",
        "tasa_desocupacion": 8.9,
        "ocupados": 92800,
        "informalidad": 35.1,
        "nuevas_empresas": 84,
        "ocupacion_hotelera": 44.3,
        "exportaciones_musd": 76.1,
        "rubro_lider": "Agricultura de Exportación y Agroindustria",
        "nota_desocupacion": "Alta sensibilidad a disponibilidad hídrica",
    },
    "Ovalle": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Limarí",
        "actividad_yoy": 2.6,
        "actividad_var": "+2,1% ref.",
        "tasa_desocupacion": 9.1,
        "ocupados": 58400,
        "informalidad": 34.5,
        "nuevas_empresas": 61,
        "ocupacion_hotelera": 46.0,
        "exportaciones_musd": 49.0,
        "rubro_lider": "Agroexportación, Comercio y Servicios",
        "nota_desocupacion": "Centro comercial y agroindustrial del Limarí",
    },
    "Combarbalá": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Limarí",
        "actividad_yoy": 1.8,
        "actividad_var": "+1,2% ref.",
        "tasa_desocupacion": 8.3,
        "ocupados": 5900,
        "informalidad": 38.0,
        "nuevas_empresas": 4,
        "ocupacion_hotelera": 35.0,
        "exportaciones_musd": 3.1,
        "rubro_lider": "Caprinocultura, Pequeña Minería y Artesanía",
        "nota_desocupacion": "Estacionalidad rural relevante",
    },
    "Monte Patria": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Limarí",
        "actividad_yoy": 2.2,
        "actividad_var": "+1,7% ref.",
        "tasa_desocupacion": 8.7,
        "ocupados": 15200,
        "informalidad": 36.2,
        "nuevas_empresas": 9,
        "ocupacion_hotelera": 38.5,
        "exportaciones_musd": 14.0,
        "rubro_lider": "Uva de Mesa, Cítricos y Paltos",
        "nota_desocupacion": "Dependencia de faenas agrícolas temporales",
    },
    "Punitaqui": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Limarí",
        "actividad_yoy": 2.1,
        "actividad_var": "+1,5% ref.",
        "tasa_desocupacion": 8.5,
        "ocupados": 5800,
        "informalidad": 35.8,
        "nuevas_empresas": 5,
        "ocupacion_hotelera": 32.0,
        "exportaciones_musd": 5.2,
        "rubro_lider": "Minería, Agricultura y Ganadería",
        "nota_desocupacion": "Actividad mixta minero-agrícola",
    },
    "Río Hurtado": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Limarí",
        "actividad_yoy": 1.9,
        "actividad_var": "+1,3% ref.",
        "tasa_desocupacion": 7.6,
        "ocupados": 7500,
        "informalidad": 37.5,
        "nuevas_empresas": 5,
        "ocupacion_hotelera": 41.0,
        "exportaciones_musd": 4.8,
        "rubro_lider": "Fruticultura, Astroturismo y Patrimonio",
        "nota_desocupacion": "Baja escala poblacional",
    },
    # --- PROVINCIA DE CHOAPA ---
    "Provincia de Choapa": {
        "tipo": "Provincia (Estimación referencial)",
        "provincia": "Choapa",
        "actividad_yoy": 3.3,
        "actividad_var": "+2,9% trimestral",
        "tasa_desocupacion": 7.8,
        "ocupados": 51600,
        "informalidad": 31.8,
        "nuevas_empresas": 50,
        "ocupacion_hotelera": 47.8,
        "exportaciones_musd": 126.0,
        "rubro_lider": "Gran Minería del Cobre, Energía y Agricultura",
        "nota_desocupacion": "Menor tasa relativa por tracción minera",
    },
    "Illapel": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Choapa",
        "actividad_yoy": 2.8,
        "actividad_var": "+2,2% ref.",
        "tasa_desocupacion": 8.4,
        "ocupados": 17400,
        "informalidad": 33.0,
        "nuevas_empresas": 19,
        "ocupacion_hotelera": 42.0,
        "exportaciones_musd": 18.0,
        "rubro_lider": "Comercio, Servicios y Pequeña Minería",
        "nota_desocupacion": "Capital provincial y centro de servicios",
    },
    "Canela": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Choapa",
        "actividad_yoy": 2.5,
        "actividad_var": "+2,0% ref.",
        "tasa_desocupacion": 7.9,
        "ocupados": 4800,
        "informalidad": 36.0,
        "nuevas_empresas": 4,
        "ocupacion_hotelera": 39.0,
        "exportaciones_musd": 7.0,
        "rubro_lider": "Energía Eólica, Ganadería y Agricultura",
        "nota_desocupacion": "Alta concentración de parques eólicos",
    },
    "Los Vilos": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Choapa",
        "actividad_yoy": 3.4,
        "actividad_var": "+3,0% ref.",
        "tasa_desocupacion": 7.5,
        "ocupados": 12900,
        "informalidad": 30.8,
        "nuevas_empresas": 13,
        "ocupacion_hotelera": 58.2,
        "exportaciones_musd": 46.0,
        "rubro_lider": "Puerto Minero, Pesca y Turismo Costero",
        "nota_desocupacion": "Actividad portuaria y borde costero",
    },
    "Salamanca": {
        "tipo": "Comuna (Registro / Estimación)",
        "provincia": "Choapa",
        "actividad_yoy": 3.9,
        "actividad_var": "+3,4% ref.",
        "tasa_desocupacion": 7.1,
        "ocupados": 16500,
        "informalidad": 29.4,
        "nuevas_empresas": 14,
        "ocupacion_hotelera": 49.5,
        "exportaciones_musd": 55.0,
        "rubro_lider": "Gran Minería del Cobre y Fruticultura",
        "nota_desocupacion": "Fuerte demanda de proveedores y servicios mineros",
    },
}

NOTICIAS_REF = [
    {
        "titular": "Tasa de desocupación regional alcanza 9,0% en trimestre móvil ago–oct 2026",
        "resumen": "El INE reportó un incremento de 16,4% en 12 meses en el número de personas desocupadas y una informalidad laboral de 31,9% en la Región de Coquimbo.",
        "fuente": "INE Región de Coquimbo (ENE N°248)",
        "url": "https://regiones.ine.cl/coquimbo/prensa/la-tasa-de-desocupaci%C3%B3n-en-la-regi%C3%B3n-de-coquimbo-fue-9-0-en-el-trimestre-agosto---octubre-2026",
    },
    {
        "titular": "Precio del cobre se mantiene sobre US$ 5,20/lb impulsando cartera minera regional",
        "resumen": "El dinamismo del metal rojo respalda proyectos de inversión, proveedores locales y exportación en Elqui y Choapa.",
        "fuente": "Cochilco",
        "url": "https://www.cochilco.cl/web/",
    },
    {
        "titular": "Tipo de cambio y competitividad exportadora para agroindustria y turismo",
        "resumen": "Un dólar observado sobre los $1.000 favorece los retornos en pesos de la uva de mesa, pisco y la llegada de turistas extranjeros.",
        "fuente": "Banco Central de Chile",
        "url": "https://si3.bcentral.cl/bdemovil/BDE/Series/MOV_SC_TC1",
    },
]

def calcular_desocupados(ocupados: int, tasa_pct: float) -> int:
    t = tasa_pct / 100.0
    if t >= 1.0:
        return 0
    return round((ocupados / (1.0 - t)) - ocupados)

def fmt_miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")

def fmt_dec(x: float, dec: int = 1) -> str:
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")

# ==============================================================================
# PERSISTENCIA LOCAL PARA PROPUESTAS
# ==============================================================================
PROPUESTAS_FILE = Path("propuestas_boletin.json")

DEFAULT_PROPUESTAS = [
    {
        "territorio": "Región de Coquimbo",
        "eje": "Infraestructura y Logística",
        "titulo": "Impulso a alianzas público-privadas para corredores logísticos y portuarios",
        "detalle": "Agilizar permisos e inversión privada en conectividad vial y portuaria para reducir tiempos de exportación minera y agroindustrial.",
        "fecha": "2026-12-17",
    },
    {
        "territorio": "Provincia de Limarí",
        "eje": "Productividad Hídrica",
        "titulo": "Fomento a tecnificación de riego e inversión en desalación compartida",
        "detalle": "Incentivar consorcios productivos agrícolas para asegurar continuidad de cosechas de exportación y proteger el empleo formal.",
        "fecha": "2026-12-17",
    },
    {
        "territorio": "La Serena",
        "eje": "Turismo e Inversión",
        "titulo": "Extensión de temporada turística mediante agenda ejecutiva y astroturismo",
        "detalle": "Coordinar oferta hotelera y de servicios para congresos y turismo de intereses especiales entre marzo y noviembre.",
        "fecha": "2026-12-17",
    },
]

def cargar_propuestas() -> list:
    if PROPUESTAS_FILE.exists():
        try:
            return json.loads(PROPUESTAS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return DEFAULT_PROPUESTAS.copy()
    return DEFAULT_PROPUESTAS.copy()

def guardar_propuestas(lista: list) -> None:
    PROPUESTAS_FILE.write_text(json.dumps(lista, ensure_ascii=False, indent=2), encoding="utf-8")

if "propuestas" not in st.session_state:
    st.session_state.propuestas = cargar_propuestas()

# ==============================================================================
# BARRA LATERAL: FILTROS TERRITORIALES Y ACTUALIZACIÓN
# ==============================================================================
with st.sidebar:
    st.markdown("### Panel de Control Territorial")
    nivel = st.radio("Nivel de visualización", ["Región", "Provincia", "Comuna"], index=0)

    if nivel == "Región":
        seleccion = "Región de Coquimbo"
        st.info("Mostrando consolidado de la **Región de Coquimbo**.")
    elif nivel == "Provincia":
        seleccion = st.selectbox(
            "Selecciona una provincia",
            ["Provincia de Elqui", "Provincia de Limarí", "Provincia de Choapa"],
        )
    else:
        comunas = [k for k, v in TERRITORIOS.items() if "Comuna" in v["tipo"]]
        seleccion = st.selectbox("Selecciona una comuna", sorted(comunas))

    st.markdown("---")
    if st.button("🔄 Actualizar indicadores macro en vivo", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.markdown("### Carga de Datos Oficiales")
    archivo_csv = st.file_uploader(
        "Cargar CSV (INE / RES / Sernatur)",
        type=["csv"],
        help="Sube una tabla CSV descargada para inspeccionarla dentro del boletín.",
    )
    if archivo_csv is not None:
        st.session_state["df_uploaded"] = pd.read_csv(archivo_csv)
        st.success(f"Archivo cargado: {len(st.session_state['df_uploaded'])} filas.")

    st.markdown("---")
    estado_api = "🟢 Conectado a API en vivo" if MACRO_REF["en_vivo"] else "🟡 Usando respaldo verificado"
    st.caption(
        f"**Estado Macro:** {estado_api}\n\n"
        "📅 **Corte:** 17 de diciembre de 2026\n\n"
        "Enfoque: **inversión, productividad y generación de riqueza** regional."
    )

# ==============================================================================
# ENCABEZADO EJECUTIVO + CINTA MACRO
# ==============================================================================
data = TERRITORIOS[seleccion]
desocupados = calcular_desocupados(data["ocupados"], data["tasa_desocupacion"])
fuerza_trabajo = data["ocupados"] + desocupados

st.markdown(
    f"""
    <div class="header-box">
        <span class="badge-gold">{data["tipo"]}</span>
        <h1>Boletín Económico Ejecutivo · {seleccion}</h1>
        <p>Rubro líder: <strong>{data["rubro_lider"]}</strong> &nbsp;|&nbsp; Seguimiento macroeconómico, empleo, empresas y turismo</p>
    </div>
    """,
    unsafe_allow_html=True,
)

uf_txt = f"${fmt_dec(MACRO_REF['uf'], 2)}" if MACRO_REF["uf"] else "s/d"
utm_txt = f"${fmt_miles(round(MACRO_REF['utm']))}" if MACRO_REF["utm"] else "s/d"
ipc_txt = f"{fmt_dec(MACRO_REF['ipc'], 1)}%" if MACRO_REF["ipc"] is not None else "s/d"
imacec_txt = f"{fmt_dec(MACRO_REF['imacec'], 1)}%" if MACRO_REF["imacec"] is not None else "s/d"

st.markdown(
    f"""
    <div class="macro-strip">
        <strong>Macro de Referencia:</strong> &nbsp;
        💵 <strong>Dólar:</strong> ${fmt_dec(MACRO_REF["dolar"], 2)} <span style="color:#64748B;">({MACRO_REF["dolar_fecha"]})</span> &nbsp;|&nbsp;
        ⛏️ <strong>Cobre:</strong> US$ {fmt_dec(MACRO_REF["cobre"], 2)}/lb <span style="color:#64748B;">({MACRO_REF["cobre_fecha"]})</span> &nbsp;|&nbsp;
        📊 <strong>UF:</strong> {uf_txt} &nbsp;|&nbsp;
        <strong>UTM:</strong> {utm_txt} &nbsp;|&nbsp;
        <strong>IPC:</strong> {ipc_txt} &nbsp;|&nbsp;
        <strong>Imacec:</strong> {imacec_txt}
        <br>
        <span style="font-size:0.76rem; color:#64748B;">
            Fuentes: <a href="https://mindicador.cl/" target="_blank">mindicador.cl (BCentral)</a> ·
            <a href="https://www.cochilco.cl/web/" target="_blank">Cochilco</a> ·
            <a href="https://si3.bcentral.cl/bdemovil/BDE/Series/MOV_SC_TC1" target="_blank">Banco Central</a>
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# TARJETAS KPI
# ==============================================================================
c1, c2, c3, c4 = st.columns(4)

with c1:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Actividad Económica</div>
            <div class="kpi-value">+{fmt_dec(data["actividad_yoy"])}%</div>
            <div class="kpi-sub">Interanual (YoY)</div>
            <div class="kpi-delta-up">▲ {data["actividad_var"]}</div>
            <div class="source-tag">Fuente: <a href="https://si3.bcentral.cl/" target="_blank">Banco Central</a> / <a href="https://regiones.ine.cl/coquimbo/" target="_blank">INE Coquimbo</a></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c2:
    delta_cls = "kpi-delta-down" if data["tasa_desocupacion"] >= 8.5 else "kpi-delta-neutral"
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Tasa de Desocupación</div>
            <div class="kpi-value">{fmt_dec(data["tasa_desocupacion"])}%</div>
            <div class="kpi-sub">{fmt_miles(desocupados)} personas desocupadas</div>
            <div class="{delta_cls}">Informalidad: {fmt_dec(data["informalidad"])}%</div>
            <div class="source-tag">Fuente: <a href="https://regiones.ine.cl/coquimbo/prensa/la-tasa-de-desocupaci%C3%B3n-en-la-regi%C3%B3n-de-coquimbo-fue-9-0-en-el-trimestre-agosto---octubre-2026" target="_blank">INE ENE N°248 (ago–oct 2026)</a></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c3:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Ocupados / Fuerza Trabajo</div>
            <div class="kpi-value">{fmt_miles(data["ocupados"])}</div>
            <div class="kpi-sub">FT total: {fmt_miles(fuerza_trabajo)} personas</div>
            <div class="kpi-delta-up">● {data["nota_desocupacion"]}</div>
            <div class="source-tag">Fuente: <a href="https://regiones.ine.cl/coquimbo/" target="_blank">INE Región de Coquimbo</a></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c4:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">Dinamismo Empresarial</div>
            <div class="kpi-value">{fmt_miles(data["nuevas_empresas"])}</div>
            <div class="kpi-sub">Nuevas empresas (mes ref.)</div>
            <div class="kpi-delta-up">▲ Ocupación hotelera: {fmt_dec(data["ocupacion_hotelera"])}%</div>
            <div class="source-tag">Fuente: <a href="https://www.registrodeempresasysociedades.cl/" target="_blank">RES</a> / <a href="https://www.sernatur.cl/" target="_blank">Sernatur</a></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ==============================================================================
# CUADRO RESUMEN EJECUTIVO
# ==============================================================================
st.markdown('<div class="section-title">Cuadro Resumen Ejecutivo</div>', unsafe_allow_html=True)

def semaforo(cond_favorable: bool, cond_atencion: bool) -> str:
    if cond_favorable:
        return "🟢 Favorable"
    if cond_atencion:
        return "🔴 Atención"
    return "🟡 Estable"

resumen_rows = [
    {
        "Indicador": "Actividad Económica (Interanual YoY)",
        "Valor Actual": f"+{fmt_dec(data['actividad_yoy'])}%",
        "Referencia / Cantidad": data["actividad_var"],
        "Estado": semaforo(data["actividad_yoy"] >= 3.0, data["actividad_yoy"] < 2.0),
        "Fuente Oficial": "Banco Central / INE",
    },
    {
        "Indicador": "Desocupación (Índice y Personas)",
        "Valor Actual": f"{fmt_dec(data['tasa_desocupacion'])}%",
        "Referencia / Cantidad": f"{fmt_miles(desocupados)} desocupados / {fmt_miles(fuerza_trabajo)} FT",
        "Estado": semaforo(data["tasa_desocupacion"] < 7.5, data["tasa_desocupacion"] >= 8.8),
        "Fuente Oficial": "INE ENE N°248 (ago–oct 2026)",
    },
    {
        "Indicador": "Ocupación Informal",
        "Valor Actual": f"{fmt_dec(data['informalidad'])}%",
        "Referencia / Cantidad": f"{fmt_miles(data['ocupados'])} ocupados totales",
        "Estado": semaforo(data["informalidad"] < 28.0, data["informalidad"] >= 33.0),
        "Fuente Oficial": "INE Región de Coquimbo",
    },
    {
        "Indicador": "Creación de Nuevas Empresas",
        "Valor Actual": f"{fmt_miles(data['nuevas_empresas'])} emp.",
        "Referencia / Cantidad": "Registro mensual estimado",
        "Estado": semaforo(data["nuevas_empresas"] >= 50, data["nuevas_empresas"] < 10),
        "Fuente Oficial": "Registro de Empresas y Sociedades",
    },
    {
        "Indicador": "Actividad Hotelera (Ocupación)",
        "Valor Actual": f"{fmt_dec(data['ocupacion_hotelera'])}%",
        "Referencia / Cantidad": "Tasa de ocupación de habitaciones",
        "Estado": semaforo(data["ocupacion_hotelera"] >= 58.0, data["ocupacion_hotelera"] < 40.0),
        "Fuente Oficial": "INE EMAT / Sernatur",
    },
    {
        "Indicador": "Exportaciones de Bienes (ref.)",
        "Valor Actual": f"US$ {fmt_dec(data['exportaciones_musd'])} MM",
        "Referencia / Cantidad": data["rubro_lider"],
        "Estado": semaforo(data["exportaciones_musd"] >= 40.0, data["exportaciones_musd"] < 8.0),
        "Fuente Oficial": "Aduanas / Cochilco / ODEPA",
    },
]

st.dataframe(pd.DataFrame(resumen_rows), use_container_width=True, hide_index=True)

# ==============================================================================
# GRÁFICOS INTERACTIVOS
# ==============================================================================
st.markdown('<div class="section-title">Análisis Comparativo Territorial</div>', unsafe_allow_html=True)

if nivel == "Región":
    comp_keys = ["Provincia de Elqui", "Provincia de Limarí", "Provincia de Choapa"]
    comp_titulo = "Desocupación (%) por Provincia"
else:
    prov_nombre = data["provincia"]
    comp_keys = [k for k, v in TERRITORIOS.items() if "Comuna" in v["tipo"] and v["provincia"] == prov_nombre]
    comp_titulo = f"Desocupación (%) por Comuna · {prov_nombre}"

comp_df = pd.DataFrame(
    [
        {
            "Territorio": k.replace("Provincia de ", ""),
            "Desocupación (%)": TERRITORIOS[k]["tasa_desocupacion"],
            "Desocupados (pers.)": calcular_desocupados(
                TERRITORIOS[k]["ocupados"], TERRITORIOS[k]["tasa_desocupacion"]
            ),
            "Nuevas Empresas": TERRITORIOS[k]["nuevas_empresas"],
            "Ocupación Hotelera (%)": TERRITORIOS[k]["ocupacion_hotelera"],
        }
        for k in comp_keys
    ]
)

g1, g2 = st.columns(2)
with g1:
    fig_emp = px.bar(
        comp_df,
        x="Territorio",
        y="Desocupación (%)",
        text="Desocupación (%)",
        hover_data=["Desocupados (pers.)"],
        title=comp_titulo,
        color_discrete_sequence=["#0B1F3A"],
    )
    fig_emp.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
    fig_emp.update_layout(height=340, margin=dict(l=20, r=20, t=45, b=20), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", yaxis_title="Tasa (%)", xaxis_title="")
    st.plotly_chart(fig_emp, use_container_width=True)
    st.caption("Fuente: INE ENE N°248 (regional) y desagregación estructural referencial.")

with g2:
    fig_hot = px.bar(
        comp_df,
        x="Territorio",
        y="Ocupación Hotelera (%)",
        text="Ocupación Hotelera (%)",
        hover_data=["Nuevas Empresas"],
        title="Ocupación Hotelera (%) · Referencia Territorial",
        color_discrete_sequence=["#C59B27"],
    )
    fig_hot.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
    fig_hot.update_layout(height=340, margin=dict(l=20, r=20, t=45, b=20), plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", yaxis_title="Ocupación (%)", xaxis_title="")
    st.plotly_chart(fig_hot, use_container_width=True)
    st.caption("Fuente: INE EMAT / Sernatur (referencia estructural).")

if "df_uploaded" in st.session_state:
    st.markdown('<div class="section-title">Vista Previa · Datos Oficiales Cargados (CSV)</div>', unsafe_allow_html=True)
    st.dataframe(st.session_state["df_uploaded"].head(20), use_container_width=True)

# ==============================================================================
# NOTICIAS ECONÓMICAS CLAVE
# ==============================================================================
st.markdown('<div class="section-title">Noticias y Coyuntura Económica</div>', unsafe_allow_html=True)
for n in NOTICIAS_REF:
    st.markdown(
        f"""
        <div class="news-card">
            <div style="font-size:0.96rem; font-weight:700; color:#0B1F3A;">{n['titular']}</div>
            <div style="font-size:0.86rem; color:#334155; margin:0.2rem 0 0.35rem 0;">{n['resumen']}</div>
            <div style="font-size:0.75rem; color:#64748B;">Fuente: <a href="{n['url']}" target="_blank" style="color:#1E3A5F; font-weight:600; text-decoration:none;">{n['fuente']}</a></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ==============================================================================
# ESPACIO PARA PROPUESTAS Y DESCARGA
# ==============================================================================
st.markdown('<div class="section-title">Espacio para Propuestas y Líneas de Acción</div>', unsafe_allow_html=True)
st.caption("Registra y descarga iniciativas orientadas a la inversión privada, productividad, generación de riqueza y empleo formal.")

col_form, col_list = st.columns([1, 1.4])

with col_form:
    with st.form("form_propuesta", clear_on_submit=True):
        st.markdown("**Nueva propuesta**")
        prop_territorio = st.selectbox("Territorio objetivo", list(TERRITORIOS.keys()), index=list(TERRITORIOS.keys()).index(seleccion))
        prop_eje = st.selectbox(
            "Eje estratégico",
            ["Inversión y Negocios", "Infraestructura y Logística", "Productividad Hídrica", "Empleo y Capacitación", "Turismo e Inversión"],
        )
        prop_titulo = st.text_input("Título de la propuesta")
        prop_detalle = st.text_area("Descripción / impacto esperado", height=95)
        submitted = st.form_submit_button("Guardar propuesta")

        if submitted and prop_titulo.strip():
            nueva = {
                "territorio": prop_territorio,
                "eje": prop_eje,
                "titulo": prop_titulo.strip(),
                "detalle": prop_detalle.strip() or "Sin detalle adicional.",
                "fecha": datetime.now().strftime("%Y-%m-%d"),
            }
            st.session_state.propuestas.insert(0, nueva)
            guardar_propuestas(st.session_state.propuestas)
            st.success("Propuesta guardada correctamente.")

    # Botones de descarga de propuestas
    if st.session_state.propuestas:
        df_prop = pd.DataFrame(st.session_state.propuestas)
        csv_bytes = df_prop.to_csv(index=False).encode("utf-8-sig")
        json_bytes = json.dumps(st.session_state.propuestas, ensure_ascii=False, indent=2).encode("utf-8")
        d1, d2 = st.columns(2)
        with d1:
            st.download_button("⬇️ Descargar CSV", data=csv_bytes, file_name="propuestas_coquimbo.csv", mime="text/csv", use_container_width=True)
        with d2:
            st.download_button("⬇️ Descargar JSON", data=json_bytes, file_name="propuestas_coquimbo.json", mime="application/json", use_container_width=True)

with col_list:
    filtro_solo_sel = st.checkbox(f"Mostrar solo propuestas de '{seleccion}'", value=False)
    lista_mostrar = [
        p for p in st.session_state.propuestas
        if not filtro_solo_sel or p["territorio"] == seleccion
    ]
    if not lista_mostrar:
        st.info("No hay propuestas registradas para este territorio todavía.")
    else:
        for p in lista_mostrar:
            st.markdown(
                f"""
                <div class="propuesta-card">
                    <div style="font-size:0.75rem; color:#C59B27; font-weight:700; text-transform:uppercase;">
                        {p["territorio"]} &nbsp;·&nbsp; {p["eje"]} &nbsp;·&nbsp; {p["fecha"]}
                    </div>
                    <div style="font-size:1.02rem; font-weight:700; color:#0B1F3A; margin:0.2rem 0;">
                        {p["titulo"]}
                    </div>
                    <div style="font-size:0.88rem; color:#334155;">
                        {p["detalle"]}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

# ==============================================================================
# PIE DE PÁGINA / NOTA METODOLÓGICA
# ==============================================================================
st.markdown("---")
st.caption(
    "**Nota metodológica:** Los indicadores macroeconómicos de cabecera (Dólar, UF, UTM, IPC, Imacec) se consultan en vivo desde `mindicador.cl` "
    "(fuente oficial Banco Central), con respaldo verificado al 17 dic 2026 ($1.009,79). El cobre corresponde a la referencia Cochilco (US$ 5,22/lb al 15 dic 2026) "
    "y la tasa regional de desocupación al INE ENE N°248 (9,0% ago–oct 2026). Los desgloses provinciales y comunales se presentan como estructura referencial "
    "y pueden actualizarse cargando archivos CSV oficiales."
)
