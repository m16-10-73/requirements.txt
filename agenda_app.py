import calendar
import json
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import requests
import streamlit as st

from agenda_storage import (
    add_appointment,
    add_note,
    load_db,
    save_attachment,
    save_db,
    sorted_contacts,
)

TZ_CHILE = ZoneInfo("America/Santiago")
ACTION_TYPES = ["Reunión", "Llamar", "Enviar email", "Responder solicitud", "Trámite", "Otro"]
STATUS_TYPES = ["Pendiente", "Realizada", "Reprogramada", "Cancelada"]
ALERT_PRESETS = [30, 15, 10, 5, 60, 0]
MONEY_TYPES = ["Ninguno", "Gasto", "Ingreso"]

DAYS_ES = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
DAYS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

THEMES: Dict[str, Dict[str, str]] = {
    "male": {
        "top_bg": "#0b0d10",
        "top_border": "#374151",
        "top_text": "#fbbf24",
        "top_sub": "#e5e7eb",
        "day_bg": "#0b0d10",
        "day_border": "#d97706",
        "day_accent": "#fbbf24",
        "day_text": "#fbbf24",
        "day_badge": "#fcd34d",
        "hour_bg": "#d1d5db",
        "hour_border": "#9ca3af",
        "hour_accent": "#111827",
        "hour_text": "#090a0c",
        "hour_badge": "#090a0c",
        "appt_bg": "#111827",
        "appt_accent": "#fbbf24",
        "appt_text": "#f9fafb",
        "appt_sub": "#e5e7eb",
        "holiday_bg": "#dc2626",
        "holiday_border": "#ef4444",
        "holiday_accent": "#ffffff",
        "holiday_text": "#ffffff",
        "holiday_badge": "#ffffff",
        "money_bg": "#fffdf9",
        "money_border": "#e6dfd3",
    },
    "female": {
        "top_bg": "#260b19",
        "top_border": "#ec4899",
        "top_text": "#fdf2f8",
        "top_sub": "#fbcfe8",
        "day_bg": "#ec4899",
        "day_border": "#db2777",
        "day_accent": "#ffffff",
        "day_text": "#ffffff",
        "day_badge": "#ffffff",
        "hour_bg": "#fce7f3",
        "hour_border": "#f9a8d4",
        "hour_accent": "#db2777",
        "hour_text": "#090a0c",
        "hour_badge": "#090a0c",
        "appt_bg": "#2b101e",
        "appt_accent": "#ec4899",
        "appt_text": "#fdf2f8",
        "appt_sub": "#fbcfe8",
        "holiday_bg": "#dc2626",
        "holiday_border": "#ef4444",
        "holiday_accent": "#ffffff",
        "holiday_text": "#ffffff",
        "holiday_badge": "#ffffff",
        "money_bg": "#fffdf9",
        "money_border": "#e6dfd3",
    },
}

FIXED_HOLIDAYS_CL: Dict[tuple[int, int], tuple[str, str]] = {
    (1, 1): ("Año Nuevo", "New Year's Day"),
    (5, 1): ("Día del Trabajador", "Labor Day"),
    (5, 21): ("Glorias Navales", "Navy Day"),
    (6, 21): ("Día Nacional de los Pueblos Indígenas", "Indigenous Peoples' Day"),
    (6, 29): ("San Pedro y San Pablo", "St. Peter and St. Paul"),
    (7, 16): ("Virgen del Carmen", "Our Lady of Mount Carmel"),
    (8, 15): ("Asunción de la Virgen", "Assumption of Mary"),
    (9, 18): ("Fiestas Patrias", "Independence Day"),
    (9, 19): ("Glorias del Ejército", "Army Day"),
    (10, 12): ("Encuentro de Dos Mundos", "Columbus Day"),
    (10, 31): ("Día de las Iglesias Evangélicas y Protestantes", "Reformation Day"),
    (11, 1): ("Día de Todos los Santos", "All Saints' Day"),
    (12, 8): ("Inmaculada Concepción", "Immaculate Conception"),
    (12, 25): ("Navidad", "Christmas Day"),
}

EXTRA_HOLIDAYS_2026: Dict[str, tuple[str, str]] = {
    "2026-04-03": ("Viernes Santo", "Good Friday"),
    "2026-04-04": ("Sábado Santo", "Holy Saturday"),
    "2026-09-18": ("Fiestas Patrias", "Independence Day"),
}


def get_theme() -> Dict[str, str]:
    mode = st.session_state.get("color_format", "male")
    return THEMES.get(mode, THEMES["male"])


def get_holiday_name(d: date, lang: str = "es") -> Optional[str]:
    iso = d.isoformat()
    if iso in EXTRA_HOLIDAYS_2026:
        es_name, en_name = EXTRA_HOLIDAYS_2026[iso]
        return en_name if lang == "en" else es_name
    key = (d.month, d.day)
    if key in FIXED_HOLIDAYS_CL:
        es_name, en_name = FIXED_HOLIDAYS_CL[key]
        return en_name if lang == "en" else es_name
    return None


def fmt_clp(amount: int) -> str:
    return f"${int(amount):,}".replace(",", ".")


def summarize_money(appts: List[Dict[str, Any]]) -> Dict[str, int]:
    income = 0
    expense = 0
    for a in appts:
        if a.get("status") == "Cancelada":
            continue
        m_type = a.get("money_type", "Ninguno")
        try:
            amt = int(float(a.get("amount") or 0))
        except Exception:
            amt = 0
        if amt <= 0:
            continue
        if m_type == "Ingreso":
            income += amt
        elif m_type == "Gasto":
            expense += amt
    return {"income": income, "expense": expense, "balance": income - expense}


def _escape_ics_text(text: str) -> str:
    return (
        (text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def build_ics_for_appointment(appt: Dict[str, Any]) -> str:
    try:
        start_dt = datetime.strptime(f"{appt['date']} {appt['time']}", "%Y-%m-%d %H:%M")
    except Exception:
        start_dt = now_chile().replace(tzinfo=None)
    end_dt = start_dt + timedelta(hours=1)
    dtstamp = now_chile().astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")

    summary = _escape_ics_text(f"[{appt.get('action_type', 'Cita')}] {appt.get('title', 'Cita')}")
    desc_parts = []
    if appt.get("person_name"):
        desc_parts.append(f"Persona: {appt['person_name']}")
    if appt.get("company"):
        desc_parts.append(f"Empresa: {appt['company']}")
    if appt.get("phone"):
        desc_parts.append(f"Telefono: {appt['phone']}")
    if appt.get("result_note"):
        desc_parts.append(f"Nota: {appt['result_note']}")
    description = _escape_ics_text(" | ".join(desc_parts))
    location = _escape_ics_text(appt.get("address", ""))

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Agenda Operativa//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{appt.get('id', 'cita')}@agenda-operativa",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;TZID=America/Santiago:{start_dt.strftime('%Y%m%dT%H%M%S')}",
        f"DTEND;TZID=America/Santiago:{end_dt.strftime('%Y%m%dT%H%M%S')}",
        f"SUMMARY:{summary}",
    ]
    if description:
        lines.append(f"DESCRIPTION:{description}")
    if location:
        lines.append(f"LOCATION:{location}")

    alert_mins = int(appt.get("alert_minutes") or 0)
    if alert_mins > 0:
        lines.extend(
            [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{summary}",
                f"TRIGGER:-PT{alert_mins}M",
                "END:VALARM",
            ]
        )

    lines.extend(["END:VEVENT", "END:VCALENDAR"])
    return "\r\n".join(lines) + "\r\n"


I18N: Dict[str, Dict[str, str]] = {
    "es": {
        "page_title": "Agenda Operativa",
        "tab_agenda": "Agenda",
        "tab_notes": "Notas",
        "tab_contacts": "Libreta (A–Z)",
        "view_as_title": "Ver como",
        "view_day": "Día",
        "view_week": "Semana",
        "view_month": "Mes",
        "new_appt_btn": "+ Nueva cita",
        "review_notes_btn": "📝 Notas ({n})",
        "notes_pending_callout": "Notas por revisar",
        "notes_empty_callout": "Ingresar nota",
        "holiday_badge": "Festivo: {name}",
        "export_ics": "📅 Exportar a calendario (.ics)",
        "save_appt": "Guardar cita",
        "saved_msg": "Cita guardada para el {fecha} a las {hora}.",
        "cam_on": "📷 Activar cámara",
        "cam_off": "✖ Apagar cámara",
        "notes_title": "Notas rápidas (sin horario fijo)",
        "notes_caption": "Para anotar cosas al vuelo —ej. *'Hoy vi a mi amiga XX, llamar para confirmar cita'*— sin forzar una hora.",
        "save_note": "Guardar nota",
        "show_resolved": "Mostrar notas resueltas",
        "mark_resolved": "Marcar resuelta",
        "resolved_badge": "✅ RESUELTA",
        "to_appt": "Convertir en cita",
        "delete_note": "Borrar nota",
        "contacts_title": "Libreta de direcciones automática (A–Z)",
        "contacts_caption": "Se alimenta en paralelo al guardar citas o notas con persona o empresa.",
        "search_placeholder": "Buscar por nombre, empresa, teléfono, email o dirección",
        "sort_label": "Ordenar A–Z por",
        "sort_person": "Persona",
        "sort_company": "Empresa",
        "backup_btn": "Respaldar base completa (JSON)",
        "format_label": "Formato",
        "format_male": "Hombre",
        "format_female": "Mujer",
        "only_active_days": "Mostrar solo días con citas o festivos",
    },
    "en": {
        "page_title": "Operational Agenda",
        "tab_agenda": "Agenda",
        "tab_notes": "Notes",
        "tab_contacts": "Directory (A–Z)",
        "view_as_title": "View as",
        "view_day": "Day",
        "view_week": "Week",
        "view_month": "Month",
        "new_appt_btn": "+ New appointment",
        "review_notes_btn": "📝 Notes ({n})",
        "notes_pending_callout": "Notes to review",
        "notes_empty_callout": "Enter note",
        "holiday_badge": "Holiday: {name}",
        "export_ics": "📅 Export to calendar (.ics)",
        "save_appt": "Save appointment",
        "saved_msg": "Appointment saved for {fecha} at {hora}.",
        "cam_on": "📷 Turn on camera",
        "cam_off": "✖ Turn off camera",
        "notes_title": "Quick notes (no fixed time)",
        "notes_caption": "For quick reminders without forcing a time slot.",
        "save_note": "Save note",
        "show_resolved": "Show resolved notes",
        "mark_resolved": "Mark resolved",
        "resolved_badge": "✅ RESOLVED",
        "to_appt": "Turn into appointment",
        "delete_note": "Delete note",
        "contacts_title": "Automatic Address Book (A–Z)",
        "contacts_caption": "Updated in parallel when saving appointments or notes with a person or company.",
        "search_placeholder": "Search by name, company, phone, email or address",
        "sort_label": "Sort A–Z by",
        "sort_person": "Person",
        "sort_company": "Company",
        "backup_btn": "Backup full database (JSON)",
        "format_label": "Format",
        "format_male": "Male",
        "format_female": "Female",
        "only_active_days": "Show only days with appointments or holidays",
    },
}


def t(key: str, **kwargs: Any) -> str:
    lang = st.session_state.get("ui_lang", "es")
    template = I18N.get(lang, I18N["es"]).get(key, key)
    return template.format(**kwargs) if kwargs else template


def format_date_localized(d: date) -> str:
    lang = st.session_state.get("ui_lang", "es")
    day_name = DAYS_EN[d.weekday()] if lang == "en" else DAYS_ES[d.weekday()]
    return f"{day_name} {d.strftime('%d-%m-%Y')}"


def now_chile() -> datetime:
    return datetime.now(TZ_CHILE)


def _get_secret(key: str) -> str:
    try:
        val = st.secrets.get(key, "")
        return str(val).strip() if val else ""
    except Exception:
        return ""


def _format_clp_decimal(val: float, decimals: int = 1) -> str:
    fmt = f"${val:,.{decimals}f}"
    return fmt.replace(",", "X").replace(".", ",").replace("X", ".")


def _fetch_yahoo_quote(symbol: str, headers: Dict[str, str]) -> Optional[float]:
    urls = [
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=5d",
        f"https://query2.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=5d",
    ]
    for url in urls:
        try:
            resp = requests.get(url, headers=headers, timeout=8)
            if not resp.ok:
                continue
            payload = resp.json()
            result = (payload.get("chart", {}).get("result") or [None])[0]
            if not result:
                continue
            meta = result.get("meta", {})
            price = meta.get("regularMarketPrice")
            if price is not None and float(price) > 0:
                return float(price)
            closes = (
                result.get("indicators", {})
                .get("quote", [{}])[0]
                .get("close", [])
            )
            valid_closes = [float(c) for c in closes if c is not None and float(c) > 0]
            if valid_closes:
                return valid_closes[-1]
        except Exception:
            continue
    return None


@st.cache_data(ttl=300, show_spinner=False)
def _query_external_metrics(lat: float = -29.9533, lon: float = -71.3436) -> Dict[str, str]:
    temp_str = "--°C"
    usd_str = "N/D"
    eur_str = "N/D"
    uf_str = "N/D"
    utm_str = "N/D"
    copper_str = "N/D"
    brent_str = "N/D"

    browser_headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
    }

    try:
        w_resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current": "temperature_2m"},
            headers=browser_headers,
            timeout=8,
        )
        if w_resp.ok:
            temp = w_resp.json().get("current", {}).get("temperature_2m")
            if temp is not None:
                temp_str = f"{round(float(temp))}°C"
    except Exception:
        pass

    try:
        m_resp = requests.get("https://mindicador.cl/api", headers=browser_headers, timeout=8)
        if m_resp.ok:
            m_data = m_resp.json()
            dolar = (m_data.get("dolar") or {}).get("valor")
            euro = (m_data.get("euro") or {}).get("valor")
            uf = (m_data.get("uf") or {}).get("valor")
            utm = (m_data.get("utm") or {}).get("valor")
            if dolar is not None:
                usd_str = _format_clp_decimal(float(dolar), 1)
            if euro is not None:
                eur_str = _format_clp_decimal(float(euro), 1)
            if uf is not None:
                uf_str = _format_clp_decimal(float(uf), 2)
            if utm is not None:
                utm_str = f"${float(utm):,.0f}".replace(",", ".")
    except Exception:
        pass

    if "N/D" in (usd_str, eur_str, uf_str, utm_str):
        try:
            f_resp = requests.get("https://findic.cl/api", headers=browser_headers, timeout=8)
            if f_resp.ok:
                f_data = f_resp.json()
                if usd_str == "N/D":
                    d_val = (f_data.get("dolar") or {}).get("valor")
                    if d_val is not None:
                        usd_str = _format_clp_decimal(float(d_val), 1)
                if eur_str == "N/D":
                    e_val = (f_data.get("euro") or {}).get("valor")
                    if e_val is not None:
                        eur_str = _format_clp_decimal(float(e_val), 1)
                if uf_str == "N/D":
                    uf_val = (f_data.get("uf") or {}).get("valor")
                    if uf_val is not None:
                        uf_str = _format_clp_decimal(float(uf_val), 2)
                if utm_str == "N/D":
                    utm_val = (f_data.get("utm") or {}).get("valor")
                    if utm_val is not None:
                        utm_str = f"${float(utm_val):,.0f}".replace(",", ".")
        except Exception:
            pass

    if usd_str == "N/D" or eur_str == "N/D":
        try:
            fx_resp = requests.get(
                "https://open.er-api.com/v6/latest/USD",
                headers=browser_headers,
                timeout=8,
            )
            if fx_resp.ok:
                rates = fx_resp.json().get("rates", {})
                clp_rate = rates.get("CLP")
                eur_rate = rates.get("EUR")
                if clp_rate is not None and usd_str == "N/D":
                    usd_str = _format_clp_decimal(float(clp_rate), 1)
                if clp_rate is not None and eur_rate is not None and float(eur_rate) > 0 and eur_str == "N/D":
                    eur_clp = float(clp_rate) / float(eur_rate)
                    eur_str = _format_clp_decimal(eur_clp, 1)
        except Exception:
            pass

    cu_price = _fetch_yahoo_quote("HG=F", browser_headers)
    if cu_price is not None:
        copper_str = f"US${cu_price:,.2f}/lb".replace(".", ",")
    else:
        copper_key = _get_secret("COPPER_API_KEY")
        if copper_key:
            try:
                c_resp = requests.get(
                    "https://api.metalpriceapi.com/v1/latest",
                    params={"api_key": copper_key, "base": "USD", "currencies": "XCU"},
                    headers=browser_headers,
                    timeout=8,
                )
                if c_resp.ok:
                    rates = c_resp.json().get("rates", {})
                    xcu_per_usd = rates.get("XCU")
                    if xcu_per_usd and float(xcu_per_usd) > 0:
                        usd_per_oz = 1.0 / float(xcu_per_usd)
                        usd_per_lb = usd_per_oz * 14.5833
                        copper_str = f"US${usd_per_lb:,.2f}/lb".replace(".", ",")
            except Exception:
                pass

    brent_price = _fetch_yahoo_quote("BZ=F", browser_headers)
    if brent_price is not None:
        brent_str = f"US${brent_price:,.1f}".replace(".", ",")
    else:
        oil_key = _get_secret("OIL_API_KEY")
        if oil_key:
            try:
                o_resp = requests.get(
                    "https://api.oilpriceapi.com/v1/prices/latest",
                    params={"by_code": "BRENT_CRUDE_USD"},
                    headers={"Authorization": f"Token {oil_key}", **browser_headers},
                    timeout=8,
                )
                if o_resp.ok:
                    price_val = o_resp.json().get("data", {}).get("price")
                    if price_val is not None:
                        brent_str = f"US${float(price_val):,.1f}".replace(".", ",")
            except Exception:
                pass

    return {
        "temp": temp_str,
        "usd": usd_str,
        "eur": eur_str,
        "uf": uf_str,
        "utm": utm_str,
        "copper": copper_str,
        "brent": brent_str,
    }


def fetch_top_metrics(lat: float = -29.9533, lon: float = -71.3436) -> Dict[str, str]:
    fresh = _query_external_metrics(lat=lat, lon=lon)
    last_good = st.session_state.get("last_good_metrics", {})
    merged: Dict[str, str] = {}
    for k, val in fresh.items():
        if val not in ("N/D", "--°C"):
            merged[k] = val
        elif last_good.get(k) not in (None, "N/D", "--°C"):
            merged[k] = last_good[k]
        else:
            merged[k] = val
    st.session_state["last_good_metrics"] = merged
    return merged


def decode_qr_from_bytes(image_bytes: bytes) -> Optional[str]:
    try:
        import numpy as np
        import cv2

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return None
        detector = cv2.QRCodeDetector()
        data, _, _ = detector.detectAndDecode(img)
        return data.strip() if data else None
    except Exception:
        return None


def play_alert_sound() -> None:
    st.components.v1.html(
        """
        <script>
        try {
            const ctx = new (window.AudioContext || window.webkitAudioContext)();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = 'sine';
            osc.frequency.setValueAtTime(880, ctx.currentTime);
            gain.gain.setValueAtTime(0.15, ctx.currentTime);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.35);
        } catch (e) {}
        </script>
        """,
        height=0,
    )


def find_due_alerts(appointments: List[Dict[str, Any]], current_dt: datetime) -> List[Dict[str, Any]]:
    due = []
    for appt in appointments:
        if appt.get("status") in ("Realizada", "Cancelada"):
            continue
        if appt.get("alert_dismissed"):
            continue
        try:
            appt_dt = datetime.strptime(f"{appt['date']} {appt['time']}", "%Y-%m-%d %H:%M").replace(
                tzinfo=TZ_CHILE
            )
        except Exception:
            continue

        snooze_str = appt.get("snooze_until")
        if snooze_str:
            try:
                snooze_dt = datetime.fromisoformat(snooze_str)
                if snooze_dt.tzinfo is None:
                    snooze_dt = snooze_dt.replace(tzinfo=TZ_CHILE)
                if current_dt >= snooze_dt:
                    due.append((appt, appt_dt))
                continue
            except Exception:
                pass

        alert_mins = int(appt.get("alert_minutes", 0))
        if alert_mins <= 0:
            continue
        trigger_dt = appt_dt - timedelta(minutes=alert_mins)
        if trigger_dt <= current_dt <= (appt_dt + timedelta(minutes=5)):
            due.append((appt, appt_dt))

    due.sort(key=lambda item: item[1])
    return [item[0] for item in due]


@st.dialog("AVISO DE AGENDA", width="large")
def show_alert_modal(appt: Dict[str, Any], current_dt: datetime) -> None:
    play_alert_sound()
    appt_dt = datetime.strptime(f"{appt['date']} {appt['time']}", "%Y-%m-%d %H:%M").replace(
        tzinfo=TZ_CHILE
    )
    mins_left = int((appt_dt - current_dt).total_seconds() // 60)
    tiempo_txt = (
        f"En {mins_left} min ({appt['time']} hrs)"
        if mins_left > 0
        else f"A las {appt['time']} hrs (ahora / en curso)"
    )

    st.markdown(f"### {appt.get('action_type', 'Cita')}: {appt.get('title', '')}")
    st.info(f"**{tiempo_txt}**")

    if appt.get("person_name") or appt.get("company"):
        st.write(
            f"**Contacto / Empresa:** {appt.get('person_name', '')} "
            f"{('· ' + appt['company']) if appt.get('company') else ''}"
        )
    if appt.get("phone"):
        st.write(f"**Teléfono:** {appt['phone']}")
    if appt.get("address"):
        st.write(f"**Dirección:** {appt['address']}")

    c1, c2, c3, c4 = st.columns(4)
    db = st.session_state["agenda_db"]

    target = next((item for item in db["appointments"] if item["id"] == appt["id"]), None)
    if target is None:
        return

    with c1:
        if st.button("Entendido", use_container_width=True, type="primary"):
            target["alert_dismissed"] = True
            target["snooze_until"] = None
            save_db(db)
            st.rerun()
    with c2:
        if st.button("Posponer 5 min", use_container_width=True):
            target["snooze_until"] = (current_dt + timedelta(minutes=5)).isoformat()
            save_db(db)
            st.rerun()
    with c3:
        if st.button("Posponer 10 min", use_container_width=True):
            target["snooze_until"] = (current_dt + timedelta(minutes=10)).isoformat()
            save_db(db)
            st.rerun()
    with c4:
        if st.button("Marcar realizada", use_container_width=True):
            target["status"] = "Realizada"
            target["alert_dismissed"] = True
            save_db(db)
            st.rerun()


@st.fragment(run_every=15)
def alert_watcher_fragment() -> None:
    db = st.session_state["agenda_db"]
    curr = now_chile()
    due = find_due_alerts(db["appointments"], curr)
    if due:
        show_alert_modal(due[0], curr)


def inject_theme_css(th: Dict[str, str]) -> None:
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: #faf7f2 !important;
            color: #1f2937 !important;
        }}
        .block-container {{
            padding-top: 2.6rem !important;
            padding-bottom: 1.8rem !important;
            padding-left: 0.7rem !important;
            padding-right: 0.7rem !important;
            max-width: 100% !important;
        }}
        div[data-testid="stHorizontalBlock"] {{
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            gap: 0.28rem !important;
            align-items: center !important;
            width: 100% !important;
        }}
        div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
            flex: 1 1 0 !important;
            width: auto !important;
            min-width: 0 !important;
        }}
        .notes-row-inline div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:first-child {{
            flex: 0 0 auto !important;
            width: auto !important;
        }}
        .notes-row-inline div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"]:last-child {{
            flex: 0 0 auto !important;
            width: auto !important;
        }}
        div[data-testid="stSelectbox"] {{
            margin-bottom: 0.25rem !important;
        }}
        div[data-testid="stSelectbox"] > div > div {{
            background-color: #fffdf9 !important;
            border: 1px solid #dfd6c7 !important;
            border-bottom: 3px solid #cfc3b0 !important;
            border-radius: 9px !important;
            min-height: 36px !important;
            box-shadow: 0 3px 6px rgba(45, 32, 16, 0.08) !important;
        }}
        div[data-testid="stSelectbox"] > div > div > div {{
            font-size: 0.8rem !important;
            padding-top: 2px !important;
            padding-bottom: 2px !important;
        }}
        .stButton, .stDownloadButton {{
            margin-bottom: 0.15rem !important;
        }}
        .stButton > button,
        .stDownloadButton > button {{
            border-radius: 9px !important;
            padding: 0.3rem 0.38rem !important;
            min-height: 34px !important;
            font-size: 0.76rem !important;
            font-weight: 600 !important;
            white-space: nowrap !important;
            transition: transform 0.12s ease, box-shadow 0.12s ease, background-color 0.15s ease !important;
        }}
        .stButton > button[kind="secondary"],
        .stDownloadButton > button {{
            background-color: #fffdf9 !important;
            color: #292524 !important;
            border: 1px solid #d6cbb9 !important;
            border-bottom: 3px solid #bfb29d !important;
            box-shadow: 0 4px 8px rgba(45, 32, 16, 0.12), inset 0 1px 0 rgba(255, 255, 255, 0.9) !important;
        }}
        .stButton > button[kind="secondary"]:hover,
        .stDownloadButton > button:hover {{
            background-color: #f5eee3 !important;
            border-color: #c2b29b !important;
            transform: translateY(-1px);
            box-shadow: 0 6px 12px rgba(45, 32, 16, 0.16), inset 0 1px 0 rgba(255, 255, 255, 0.95) !important;
        }}
        .stButton > button[kind="secondary"]:active,
        .stDownloadButton > button:active {{
            transform: translateY(2px);
            box-shadow: 0 1px 2px rgba(45, 32, 16, 0.12) !important;
        }}
        .stButton > button[kind="primary"] {{
            background-color: #b45309 !important;
            color: #fffdf9 !important;
            border: 1px solid #92400e !important;
            border-bottom: 3px solid #78350f !important;
            box-shadow: 0 4px 9px rgba(120, 53, 15, 0.28), inset 0 1px 0 rgba(255, 255, 255, 0.22) !important;
        }}
        .stButton > button[kind="primary"]:hover {{
            background-color: #92400e !important;
            transform: translateY(-1px);
            box-shadow: 0 6px 13px rgba(120, 53, 15, 0.34), inset 0 1px 0 rgba(255, 255, 255, 0.25) !important;
        }}
        .stButton > button[kind="primary"]:active {{
            transform: translateY(2px);
            box-shadow: 0 1px 3px rgba(120, 53, 15, 0.22) !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: #fffdf9 !important;
            border-color: #e6dfd3 !important;
            border-radius: 12px !important;
            box-shadow: 0 2px 6px rgba(45, 32, 16, 0.05) !important;
        }}
        .view-as-label {{
            font-size: 11.5px;
            font-weight: 700;
            letter-spacing: 0.04em;
            text-transform: uppercase;
            color: #57534e;
            margin-top: 4px;
            margin-bottom: 3px;
        }}
        .top-metrics-box {{
            background: {th['top_bg']};
            color: {th['top_text']};
            padding: 10px 13px;
            border-radius: 11px;
            font-family: monospace;
            font-size: 13px;
            border: 1px solid {th['top_border']};
            box-shadow: 0 3px 8px rgba(15, 23, 42, 0.12);
            margin-top: 0.3rem;
            margin-bottom: 7px;
        }}
        .top-row-1 {{
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            gap: 6px 12px;
            padding-bottom: 7px;
            margin-bottom: 7px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.22);
        }}
        .top-row-2 {{
            display: flex;
            flex-direction: column;
            gap: 4px;
            color: {th['top_sub']};
            font-size: 12px;
        }}
        .top-pair-line {{
            display: flex;
            flex-wrap: wrap;
            gap: 6px 16px;
        }}
        .notes-badge-pending {{
            display: inline-flex;
            align-items: center;
            background: #fef3c7;
            color: #92400e;
            border: 1px solid #f59e0b;
            border-radius: 999px;
            padding: 3px 9px;
            font-size: 11.5px;
            font-weight: 700;
            white-space: nowrap;
        }}
        .notes-badge-empty {{
            display: inline-flex;
            align-items: center;
            background: #f3efe8;
            color: #57534e;
            border: 1px solid #dfd6c7;
            border-radius: 999px;
            padding: 3px 9px;
            font-size: 11.5px;
            font-weight: 600;
            white-space: nowrap;
        }}
        .money-summary-box {{
            background: {th['money_bg']};
            border: 1px solid {th['money_border']};
            border-radius: 9px;
            padding: 8px 12px;
            margin-top: 5px;
            margin-bottom: 7px;
            font-size: 12.5px;
            color: #1f2937;
            display: flex;
            flex-wrap: wrap;
            gap: 8px 14px;
        }}
        .cal-day-row {{
            background: {th['day_bg']};
            border: 1px solid {th['day_border']};
            border-left: 4px solid {th['day_accent']};
            border-radius: 8px;
            padding: 7px 11px;
            margin-top: 8px;
            margin-bottom: 5px;
            font-size: 13.5px;
            color: {th['day_text']};
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
        }}
        .cal-day-holiday {{
            background: {th['holiday_bg']};
            border: 1px solid {th['holiday_border']};
            border-left: 4px solid {th['holiday_accent']};
            color: {th['holiday_text']};
        }}
        .cal-holiday-tag {{
            color: {th['holiday_badge']};
            font-weight: 700;
            font-size: 12px;
        }}
        .cal-day-empty {{
            color: {th['day_badge']};
            opacity: 0.75;
            font-size: 12.5px;
        }}
        .cal-day-has {{
            color: {th['day_badge']};
            font-weight: 700;
            font-size: 12.5px;
        }}
        .hour-slot-header {{
            background: {th['hour_bg']};
            border: 1px solid {th['hour_border']};
            border-left: 4px solid {th['hour_accent']};
            border-radius: 8px;
            padding: 6px 11px;
            margin-top: 7px;
            margin-bottom: 5px;
            font-size: 13.5px;
            color: {th['hour_text']};
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .hour-slot-count {{
            color: {th['hour_badge']};
            font-weight: 700;
        }}
        .appt-meta-line {{
            background: {th['appt_bg']};
            border-left: 4px solid {th['appt_accent']};
            border-radius: 6px;
            padding: 6px 10px;
            margin-top: 3px;
            margin-bottom: 6px;
            font-size: 12px;
            color: {th['appt_sub']};
            line-height: 1.35;
        }}
        .note-card-resolved {{
            background: #ecfdf5;
            border: 1.5px solid #10b981;
            border-left: 5px solid #059669;
            border-radius: 10px;
            padding: 10px 12px;
            margin-bottom: 8px;
            color: #064e3b;
        }}
        .note-title-resolved {{
            font-weight: 700;
            color: #065f46;
            margin-bottom: 4px;
        }}
        .note-badge-resolved {{
            display: inline-block;
            background: #10b981;
            color: #ffffff;
            font-size: 11px;
            font-weight: 700;
            padding: 2px 7px;
            border-radius: 999px;
            margin-right: 6px;
            vertical-align: middle;
        }}
        .note-meta-resolved {{
            font-size: 12px;
            color: #047857;
            font-weight: 600;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_top_bar(curr: datetime, metrics: Dict[str, str]) -> None:
    html_bar = f"""
    <div class="top-metrics-box">
        <div class="top-row-1">
            <span>📅 <strong>{curr.strftime('%d/%m/%Y')}</strong></span>
            <span>🕒 <strong>{curr.strftime('%H:%M')}</strong></span>
            <span>🌡️ <strong>{metrics['temp']}</strong></span>
        </div>
        <div class="top-row-2">
            <div class="top-pair-line">
                <span>💵 Dólar <strong>{metrics['usd']}</strong></span>
                <span>💶 Euro <strong>{metrics['eur']}</strong></span>
            </div>
            <div class="top-pair-line">
                <span>📈 UF <strong>{metrics['uf']}</strong></span>
                <span>📊 UTM <strong>{metrics['utm']}</strong></span>
            </div>
            <div class="top-pair-line">
                <span>🥉 Cobre <strong>{metrics['copper']}</strong></span>
                <span>🛢️ Petróleo <strong>{metrics['brent']}</strong></span>
            </div>
        </div>
    </div>
    """
    st.markdown(html_bar, unsafe_allow_html=True)


def render_money_summary(appts: List[Dict[str, Any]]) -> None:
    s = summarize_money(appts)
    if s["income"] == 0 and s["expense"] == 0:
        return
    st.markdown(
        f"""
        <div class="money-summary-box">
            <span>💰 Ingresos: <strong style="color:#15803d;">{fmt_clp(s['income'])}</strong></span>
            <span>💸 Gastos: <strong style="color:#b91c1c;">{fmt_clp(s['expense'])}</strong></span>
            <span>⚖️ Balance: <strong>{fmt_clp(s['balance'])}</strong></span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_appointment_form(
    db: Dict[str, Any],
    selected_date: date,
    default_hour: int = 9,
    prefill: Optional[Dict[str, Any]] = None,
    key_prefix: str = "new_appt",
) -> None:
    prefill = prefill or {}
    cam_flag_key = f"{key_prefix}_cam_enabled"
    if cam_flag_key not in st.session_state:
        st.session_state[cam_flag_key] = False

    contacts_list = sorted_contacts(db["contacts"], by="person")
    contact_options = ["— Nuevo / Manual —"] + [
        f"{c.get('person_name') or 'Sin nombre'} ({c.get('company') or 'Sin empresa'})"
        for c in contacts_list
    ]

    selected_idx = 0
    if prefill.get("contact_id"):
        for idx, c in enumerate(contacts_list, start=1):
            if c["id"] == prefill["contact_id"]:
                selected_idx = idx
                break

    chosen_label = st.selectbox(
        "Autocompletar desde libreta (opcional)",
        options=contact_options,
        index=selected_idx,
        key=f"{key_prefix}_contact_pick",
    )
    chosen_label_index = contact_options.index(chosen_label)
    picked_contact = contacts_list[chosen_label_index - 1] if chosen_label_index > 0 else {}

    cam_col1, _ = st.columns([1.6, 2])
    with cam_col1:
        if not st.session_state[cam_flag_key]:
            if st.button(t("cam_on"), key=f"{key_prefix}_btn_cam_on"):
                st.session_state[cam_flag_key] = True
                st.rerun()
        else:
            if st.button(t("cam_off"), key=f"{key_prefix}_btn_cam_off"):
                st.session_state[cam_flag_key] = False
                st.rerun()

    cam_photo = None
    if st.session_state[cam_flag_key]:
        cam_photo = st.camera_input("Toma la foto y luego guarda la cita abajo", key=f"{key_prefix}_cam")

    with st.form(key=f"{key_prefix}_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            appt_date = st.date_input(
                "Fecha",
                value=prefill.get("date", selected_date),
                format="DD/MM/YYYY",
                key=f"{key_prefix}_date",
            )
            action_type = st.selectbox(
                "Tipo de acción",
                options=ACTION_TYPES,
                index=ACTION_TYPES.index(prefill["action_type"])
                if prefill.get("action_type") in ACTION_TYPES
                else 0,
                key=f"{key_prefix}_action",
            )
        with c2:
            hora_opts = [f"{h:02d}:{m:02d}" for h in range(6, 23) for m in (0, 15, 30, 45)]
            default_hhmm = prefill.get("time", f"{default_hour:02d}:00")
            if default_hhmm not in hora_opts:
                default_hhmm = f"{default_hour:02d}:00"
            appt_time = st.selectbox(
                "Hora exacta",
                options=hora_opts,
                index=hora_opts.index(default_hhmm),
                key=f"{key_prefix}_time",
            )
            alert_mins = st.selectbox(
                "Aviso previo (min)",
                options=ALERT_PRESETS,
                index=ALERT_PRESETS.index(int(prefill["alert_minutes"]))
                if prefill.get("alert_minutes") in ALERT_PRESETS
                else 1,
                key=f"{key_prefix}_alert",
            )

        title = st.text_input(
            "Motivo / Tarea / Reunión",
            value=prefill.get("title", ""),
            placeholder="Ej. Reunión cierre propuesta / Llamar a proveedor / Enviar cotización",
            key=f"{key_prefix}_title",
        )

        m1, m2 = st.columns(2)
        with m1:
            money_type = st.selectbox(
                "Movimiento dinero",
                options=MONEY_TYPES,
                index=0,
                key=f"{key_prefix}_money_type",
            )
        with m2:
            amount_val = st.number_input(
                "Monto ($)",
                min_value=0,
                step=1000,
                value=0,
                key=f"{key_prefix}_amount",
            )

        with st.expander("+ Datos de persona / empresa (alimenta libreta A–Z)"):
            d1, d2 = st.columns(2)
            with d1:
                person_name = st.text_input(
                    "Nombre de la persona",
                    value=prefill.get("person_name") or picked_contact.get("person_name", ""),
                    key=f"{key_prefix}_person",
                )
                phone = st.text_input(
                    "Teléfono",
                    value=prefill.get("phone") or picked_contact.get("phone", ""),
                    key=f"{key_prefix}_phone",
                )
                address = st.text_input(
                    "Dirección",
                    value=prefill.get("address") or picked_contact.get("address", ""),
                    key=f"{key_prefix}_address",
                )
            with d2:
                company = st.text_input(
                    "Empresa",
                    value=prefill.get("company") or picked_contact.get("company", ""),
                    key=f"{key_prefix}_company",
                )
                email = st.text_input(
                    "Email",
                    value=prefill.get("email") or picked_contact.get("email", ""),
                    key=f"{key_prefix}_email",
                )
                website = st.text_input(
                    "Página web",
                    value=prefill.get("website") or picked_contact.get("website", ""),
                    key=f"{key_prefix}_website",
                )
            social = st.text_input(
                "Redes sociales",
                value=prefill.get("social") or picked_contact.get("social", ""),
                key=f"{key_prefix}_social",
            )

        with st.expander("+ QR y adjuntos (fotos, videos, archivos)"):
            qr_img = st.file_uploader(
                "Escanear QR desde imagen/foto",
                type=["png", "jpg", "jpeg", "webp"],
                key=f"{key_prefix}_qr_upload",
            )
            qr_manual = st.text_input(
                "Contenido QR / enlace / código (opcional)",
                key=f"{key_prefix}_qr_text",
            )
            uploaded_files = st.file_uploader(
                "Adjuntar fotos, videos o archivos",
                accept_multiple_files=True,
                key=f"{key_prefix}_files",
            )

        submitted = st.form_submit_button(t("save_appt"), type="primary", use_container_width=True)
        if submitted:
            if not title.strip():
                st.warning("Escribe un motivo o descripción corta para la cita.")
            else:
                saved_attachments = []
                qr_codes = []

                if cam_photo is not None:
                    raw_cam = cam_photo.getvalue()
                    saved_attachments.append(
                        save_attachment(raw_cam, f"foto_{appt_date}_{appt_time.replace(':', '')}.jpg", "foto")
                    )
                    qr_from_cam = decode_qr_from_bytes(raw_cam)
                    if qr_from_cam:
                        qr_codes.append(qr_from_cam)

                if qr_img is not None:
                    raw_qr = qr_img.getvalue()
                    saved_attachments.append(save_attachment(raw_qr, qr_img.name, "qr_img"))
                    decoded = decode_qr_from_bytes(raw_qr)
                    if decoded:
                        qr_codes.append(decoded)

                if qr_manual.strip():
                    qr_codes.append(qr_manual.strip())

                for uf in uploaded_files or []:
                    kind = "video" if uf.type and uf.type.startswith("video") else "archivo"
                    saved_attachments.append(save_attachment(uf.getvalue(), uf.name, kind))

                clean_money_type = money_type if int(amount_val) > 0 else "Ninguno"
                add_appointment(
                    db,
                    {
                        "date": appt_date.isoformat(),
                        "time": appt_time,
                        "title": title,
                        "action_type": action_type,
                        "alert_minutes": alert_mins,
                        "money_type": clean_money_type,
                        "amount": int(amount_val),
                        "person_name": person_name,
                        "company": company,
                        "phone": phone,
                        "email": email,
                        "address": address,
                        "website": website,
                        "social": social,
                        "attachments": saved_attachments,
                        "qr_codes": qr_codes,
                    },
                )
                st.session_state["agenda_date"] = appt_date
                st.session_state["show_new_appt_form"] = False
                st.session_state[cam_flag_key] = False
                st.session_state.pop("prefill_appt", None)
                st.session_state["last_saved_msg"] = t(
                    "saved_msg", fecha=appt_date.strftime("%d-%m-%Y"), hora=appt_time
                )
                st.rerun()


def render_day_appointments_list(
    db: Dict[str, Any], target_date: date, scope_prefix: str = "day"
) -> None:
    day_appts = [a for a in db["appointments"] if a.get("date") == target_date.isoformat()]
    day_appts.sort(key=lambda a: a.get("time", "00:00"))

    if not day_appts:
        return

    hours_present = sorted({(a.get("time") or "00:00")[:2] for a in day_appts})

    for hh in hours_present:
        slot_appts = [a for a in day_appts if (a.get("time") or "00:00").startswith(f"{hh}:")]
        count_slot = len(slot_appts)

        st.markdown(
            f'<div class="hour-slot-header"><strong>{hh}:00</strong>'
            f'<span class="hour-slot-count">({count_slot})</span></div>',
            unsafe_allow_html=True,
        )

        for idx, a in enumerate(slot_appts, start=1):
            first_line_title = (a.get("title") or "").splitlines()[0].strip()
            who_str = " · ".join(x for x in [a.get("person_name"), a.get("company")] if x)
            extras = [a.get("status", "Pendiente")]

            m_type = a.get("money_type", "Ninguno")
            try:
                amt = int(float(a.get("amount") or 0))
            except Exception:
                amt = 0
            if m_type == "Gasto" and amt > 0:
                extras.append(f"💸 Gasto {fmt_clp(amt)}")
            elif m_type == "Ingreso" and amt > 0:
                extras.append(f"💰 Ingreso {fmt_clp(amt)}")

            if a.get("alert_minutes"):
                extras.append(f"🔔 -{a['alert_minutes']}m")
            if a.get("attachments"):
                extras.append(f"📎 {len(a['attachments'])}")

            meta_summary = (
                f"[{a.get('action_type')}] "
                + (f"{who_str} · " if who_str else "")
                + " · ".join(extras)
            )

            with st.expander(f"{idx}. {a.get('time')} — {first_line_title}", expanded=False):
                st.markdown(f'<div class="appt-meta-line">{meta_summary}</div>', unsafe_allow_html=True)
                st.download_button(
                    t("export_ics"),
                    data=build_ics_for_appointment(a),
                    file_name=f"cita_{a.get('date', 'fecha')}_{a.get('time', '0000').replace(':', '')}.ics",
                    mime="text/calendar",
                    key=f"ics_{scope_prefix}_{a['id']}",
                    use_container_width=True,
                )
                if m_type in ("Gasto", "Ingreso") and amt > 0:
                    st.write(f"**Movimiento:** {m_type} · {fmt_clp(amt)}")
                if a.get("phone"):
                    st.write(f"**Teléfono:** {a['phone']}")
                if a.get("address"):
                    st.write(f"**Dirección:** {a['address']}")
                if a.get("email"):
                    st.write(f"**Email:** {a['email']}")
                if a.get("website") or a.get("social"):
                    st.write(f"**Web:** {a.get('website', '—')} | **Redes:** {a.get('social', '—')}")
                for q in a.get("qr_codes", []):
                    st.code(q, language="text")
                for att in a.get("attachments", []):
                    st.write(f"- {att.get('name')} ({att.get('kind')})")

                new_status = st.selectbox(
                    "Estado",
                    options=STATUS_TYPES,
                    index=STATUS_TYPES.index(a.get("status", "Pendiente")),
                    key=f"st_{scope_prefix}_{a['id']}",
                )
                new_note = st.text_input(
                    "Nota de resultado / seguimiento",
                    value=a.get("result_note", ""),
                    key=f"rn_{scope_prefix}_{a['id']}",
                )
                b1, b2 = st.columns(2)
                with b1:
                    if st.button(
                        "Guardar cambios", key=f"upd_{scope_prefix}_{a['id']}", use_container_width=True
                    ):
                        a["status"] = new_status
                        a["result_note"] = new_note
                        if new_status in ("Realizada", "Cancelada"):
                            a["alert_dismissed"] = True
                        save_db(db)
                        st.rerun()
                with b2:
                    if st.button(
                        "Eliminar", key=f"del_{scope_prefix}_{a['id']}", use_container_width=True
                    ):
                        db["appointments"] = [x for x in db["appointments"] if x["id"] != a["id"]]
                        save_db(db)
                        st.rerun()


def render_calendar_day_header(d_item: date, count_appts: int) -> None:
    lang = st.session_state.get("ui_lang", "es")
    holiday_name = get_holiday_name(d_item, lang=lang)
    row_class = "cal-day-row cal-day-holiday" if holiday_name else "cal-day-row"

    parts = []
    if holiday_name:
        parts.append(f'<span class="cal-holiday-tag">🎉 {t("holiday_badge", name=holiday_name)}</span>')
    if count_appts > 0:
        parts.append(f'<span class="cal-day-has">({count_appts})</span>')
    elif not holiday_name:
        parts.append('<span class="cal-day-empty">—</span>')

    right_html = " · ".join(parts)
    st.markdown(
        f'<div class="{row_class}"><span><strong>{format_date_localized(d_item)}</strong></span><span>{right_html}</span></div>',
        unsafe_allow_html=True,
    )


def render_notes_list(
    db: Dict[str, Any], show_resolved_default: bool = True, key_suffix: str = "default"
) -> None:
    show_resolved = st.checkbox(
        t("show_resolved"), value=show_resolved_default, key=f"show_resolved_{key_suffix}"
    )
    for n in db["notes"]:
        is_resolved = n.get("status") == "Resuelta"
        if not show_resolved and is_resolved:
            continue

        meta = f"Creada: {n.get('created_at')} · Estado: {n.get('status')}"
        if n.get("person_name") or n.get("company"):
            meta += f" · {n.get('person_name', '')} {n.get('company', '')}"

        if is_resolved:
            st.markdown(
                f"""
                <div class="note-card-resolved">
                    <div class="note-title-resolved">
                        <span class="note-badge-resolved">{t("resolved_badge")}</span>
                        {n.get('text')}
                    </div>
                    <div class="note-meta-resolved">{meta}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            c1, c2 = st.columns(2)
            with c1:
                if st.button(
                    t("to_appt"), key=f"to_appt_{key_suffix}_{n['id']}", use_container_width=True
                ):
                    st.session_state["prefill_appt"] = {
                        "date": now_chile().date(),
                        "hour": 9,
                        "time": "09:00",
                        "title": n.get("text", "")[:80],
                        "contact_id": n.get("contact_id"),
                        "person_name": n.get("person_name", ""),
                        "company": n.get("company", ""),
                    }
                    st.session_state["show_new_appt_form"] = True
                    st.info("Cargada en el formulario de cita en la pestaña Agenda.")
            with c2:
                if st.button(
                    t("delete_note"), key=f"del_n_{key_suffix}_{n['id']}", use_container_width=True
                ):
                    db["notes"] = [x for x in db["notes"] if x["id"] != n["id"]]
                    save_db(db)
                    st.rerun()
        else:
            with st.container(border=True):
                st.write(f"**{n.get('text')}**")
                st.caption(meta)

                c1, c2, c3 = st.columns(3)
                with c1:
                    if st.button(
                        t("mark_resolved"), key=f"res_{key_suffix}_{n['id']}", use_container_width=True
                    ):
                        n["status"] = "Resuelta"
                        save_db(db)
                        st.rerun()
                with c2:
                    if st.button(
                        t("to_appt"), key=f"to_appt_{key_suffix}_{n['id']}", use_container_width=True
                    ):
                        st.session_state["prefill_appt"] = {
                            "date": now_chile().date(),
                            "hour": 9,
                            "time": "09:00",
                            "title": n.get("text", "")[:80],
                            "contact_id": n.get("contact_id"),
                            "person_name": n.get("person_name", ""),
                            "company": n.get("company", ""),
                        }
                        st.session_state["show_new_appt_form"] = True
                        st.info("Cargada en el formulario de cita en la pestaña Agenda.")
                with c3:
                    if st.button(
                        t("delete_note"), key=f"del_n_{key_suffix}_{n['id']}", use_container_width=True
                    ):
                        db["notes"] = [x for x in db["notes"] if x["id"] != n["id"]]
                        save_db(db)
                        st.rerun()


def render_agenda_tab(db: Dict[str, Any]) -> None:
    today_chile = now_chile().date()
    if "agenda_date" not in st.session_state:
        st.session_state["agenda_date"] = today_chile
    if "agenda_view_mode" not in st.session_state:
        st.session_state["agenda_view_mode"] = "day"
    if "show_new_appt_form" not in st.session_state:
        st.session_state["show_new_appt_form"] = False
    if "show_notes_drawer" not in st.session_state:
        st.session_state["show_notes_drawer"] = False
    if "only_active_days" not in st.session_state:
        st.session_state["only_active_days"] = False

    if st.session_state.get("last_saved_msg"):
        st.success(st.session_state.pop("last_saved_msg"))

    curr_date = st.session_state["agenda_date"]
    formatted_day = format_date_localized(curr_date)

    open_notes_count = sum(1 for n in db["notes"] if n.get("status") != "Resuelta")
    total_notes_count = len(db["notes"])
    notes_badge_num = open_notes_count if open_notes_count > 0 else total_notes_count

    st.markdown(f'<div class="view-as-label">{t("view_as_title")}</div>', unsafe_allow_html=True)
    b1, b2, b3, b4 = st.columns([0.8, 1.05, 0.85, 1.35])
    with b1:
        if st.button(
            t("view_day"),
            key="btn_mode_day",
            type="primary" if st.session_state["agenda_view_mode"] == "day" else "secondary",
            use_container_width=True,
        ):
            st.session_state["agenda_view_mode"] = "day"
            st.rerun()
    with b2:
        if st.button(
            t("view_week"),
            key="btn_mode_week",
            type="primary" if st.session_state["agenda_view_mode"] == "week" else "secondary",
            use_container_width=True,
        ):
            st.session_state["agenda_view_mode"] = "week"
            st.rerun()
    with b3:
        if st.button(
            t("view_month"),
            key="btn_mode_month",
            type="primary" if st.session_state["agenda_view_mode"] == "month" else "secondary",
            use_container_width=True,
        ):
            st.session_state["agenda_view_mode"] = "month"
            st.rerun()
    with b4:
        if st.button(
            t("new_appt_btn"),
            key="btn_new_appt_inline",
            type="primary",
            use_container_width=True,
        ):
            st.session_state["show_new_appt_form"] = not st.session_state["show_new_appt_form"]
            st.rerun()

    st.markdown('<div class="notes-row-inline">', unsafe_allow_html=True)
    n_col1, n_col2 = st.columns([1, 1])
    with n_col1:
        if st.button(t("review_notes_btn", n=notes_badge_num), key="btn_notes_drawer_inline"):
            st.session_state["show_notes_drawer"] = not st.session_state["show_notes_drawer"]
            st.rerun()
    with n_col2:
        if open_notes_count > 0:
            st.markdown(
                f'<span class="notes-badge-pending">🔔 {t("notes_pending_callout")}</span>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<span class="notes-badge-empty">✏️ {t("notes_empty_callout")}</span>',
                unsafe_allow_html=True,
            )
    st.markdown("</div>", unsafe_allow_html=True)

    picked_jump = st.date_input(
        "Ir a fecha",
        value=curr_date,
        format="DD/MM/YYYY",
        key="jump_agenda_date",
        label_visibility="collapsed",
    )
    if picked_jump != curr_date:
        st.session_state["agenda_date"] = picked_jump
        st.rerun()

    if st.session_state["show_notes_drawer"]:
        with st.container(border=True):
            st.markdown(f"**{t('notes_title')}**")
            if not db["notes"]:
                st.caption("No hay notas guardadas todavía.")
            else:
                render_notes_list(db, show_resolved_default=True, key_suffix="drawer")

    prefill = st.session_state.get("prefill_appt")

    if st.session_state["show_new_appt_form"] or bool(prefill):
        render_appointment_form(
            db,
            selected_date=curr_date,
            default_hour=prefill.get("hour", 9) if prefill else 9,
            prefill=prefill,
            key_prefix="main_agenda",
        )

    mode = st.session_state["agenda_view_mode"]
    lang = st.session_state.get("ui_lang", "es")

    if mode == "day":
        day_appts = [a for a in db["appointments"] if a.get("date") == curr_date.isoformat()]
        render_money_summary(day_appts)
        day_holiday = get_holiday_name(curr_date, lang=lang)
        if day_holiday:
            st.markdown(
                f'<div class="cal-day-row cal-day-holiday"><span><strong>{formatted_day}</strong></span>'
                f'<span class="cal-holiday-tag">🎉 {t("holiday_badge", name=day_holiday)}</span></div>',
                unsafe_allow_html=True,
            )
        render_day_appointments_list(db, curr_date, scope_prefix="day")

    elif mode == "week":
        monday = curr_date - timedelta(days=curr_date.weekday())
        week_dates = [monday + timedelta(days=offset) for offset in range(7)]
        week_iso = {d.isoformat() for d in week_dates}
        week_appts = [a for a in db["appointments"] if a.get("date") in week_iso]
        render_money_summary(week_appts)
        st.session_state["only_active_days"] = st.checkbox(
            t("only_active_days"),
            value=st.session_state["only_active_days"],
            key="chk_active_week",
        )
        for offset, d_item in enumerate(week_dates):
            d_appts = [a for a in week_appts if a.get("date") == d_item.isoformat()]
            has_hol = get_holiday_name(d_item, lang=lang) is not None
            if st.session_state["only_active_days"] and not d_appts and not has_hol:
                continue
            render_calendar_day_header(d_item, len(d_appts))
            if d_appts:
                render_day_appointments_list(db, d_item, scope_prefix=f"wk_{offset}")

    elif mode == "month":
        month_prefix = curr_date.strftime("%Y-%m")
        month_appts = [a for a in db["appointments"] if (a.get("date") or "").startswith(month_prefix)]
        render_money_summary(month_appts)
        st.session_state["only_active_days"] = st.checkbox(
            t("only_active_days"),
            value=st.session_state["only_active_days"],
            key="chk_active_month",
        )
        _, num_days = calendar.monthrange(curr_date.year, curr_date.month)
        for day_num in range(1, num_days + 1):
            d_obj = date(curr_date.year, curr_date.month, day_num)
            d_appts = [a for a in month_appts if a.get("date") == d_obj.isoformat()]
            has_hol = get_holiday_name(d_obj, lang=lang) is not None
            if st.session_state["only_active_days"] and not d_appts and not has_hol:
                continue
            render_calendar_day_header(d_obj, len(d_appts))
            if d_appts:
                render_day_appointments_list(db, d_obj, scope_prefix=f"mo_{day_num}")


def render_notes_tab(db: Dict[str, Any]) -> None:
    st.subheader(t("notes_title"))
    st.caption(t("notes_caption"))

    with st.form("quick_note_form", clear_on_submit=True):
        note_text = st.text_area(
            "Nota",
            placeholder="Escribe aquí tu nota rápida...",
            height=80,
        )
        c1, c2 = st.columns(2)
        with c1:
            n_person = st.text_input("Persona asociada (opcional)")
        with c2:
            n_company = st.text_input("Empresa asociada (opcional)")
        if st.form_submit_button(t("save_note"), type="primary"):
            if note_text.strip():
                add_note(db, note_text, n_person, n_company)
                st.success("Nota guardada.")
                st.rerun()
            else:
                st.warning("Escribe algo antes de guardar.")

    render_notes_list(db, show_resolved_default=True, key_suffix="tab")


def render_contacts_tab(db: Dict[str, Any]) -> None:
    st.subheader(t("contacts_title"))
    st.caption(t("contacts_caption"))

    top1, top2 = st.columns([2, 1])
    with top1:
        query = st.text_input(t("search_placeholder"), "")
    with top2:
        order_by = st.radio(
            t("sort_label"),
            options=["person", "company"],
            format_func=lambda x: t("sort_person") if x == "person" else t("sort_company"),
            horizontal=True,
        )

    ordered = sorted_contacts(db["contacts"], by=order_by)
    if query.strip():
        q = query.strip().lower()
        ordered = [
            c
            for c in ordered
            if any(
                q in (c.get(f) or "").lower()
                for f in ("person_name", "company", "phone", "email", "address", "website", "social")
            )
        ]

    if not ordered:
        st.info("Aún no hay contactos registrados.")
    else:
        for c in ordered:
            header = c.get("person_name") or c.get("company") or "Contacto"
            sub = c.get("company") if c.get("person_name") and c.get("company") else ""
            with st.expander(f"{header}" + (f" — {sub}" if sub else "")):
                st.write(f"**Persona:** {c.get('person_name') or '—'}")
                st.write(f"**Empresa:** {c.get('company') or '—'}")
                st.write(f"**Teléfono:** {c.get('phone') or '—'}")
                st.write(f"**Email:** {c.get('email') or '—'}")
                st.write(f"**Dirección:** {c.get('address') or '—'}")
                st.write(f"**Web:** {c.get('website') or '—'}")
                st.write(f"**Redes sociales:** {c.get('social') or '—'}")

                linked = [
                    a
                    for a in db["appointments"]
                    if a.get("contact_id") == c["id"]
                    or (
                        c.get("person_name")
                        and a.get("person_name", "").lower() == c["person_name"].lower()
                    )
                ]
                if linked:
                    st.markdown("**Historial de citas vinculadas:**")
                    for item in sorted(linked, key=lambda x: (x.get("date", ""), x.get("time", "")), reverse=True):
                        st.write(
                            f"- {item.get('date')} {item.get('time')} · [{item.get('action_type')}] "
                            f"{item.get('title')} ({item.get('status')})"
                            + (f" — *{item['result_note']}*" if item.get("result_note") else "")
                        )

                if st.button("Agendar nueva cita con este contacto", key=f"ag_c_{c['id']}"):
                    st.session_state["prefill_appt"] = {
                        "date": now_chile().date(),
                        "hour": 9,
                        "time": "09:00",
                        "contact_id": c["id"],
                        "person_name": c.get("person_name", ""),
                        "company": c.get("company", ""),
                        "phone": c.get("phone", ""),
                        "email": c.get("email", ""),
                        "address": c.get("address", ""),
                        "website": c.get("website", ""),
                        "social": c.get("social", ""),
                    }
                    st.session_state["show_new_appt_form"] = True
                    st.success("Datos precargados en cita.")

    st.divider()
    st.download_button(
        t("backup_btn"),
        data=json.dumps(db, ensure_ascii=False, indent=2),
        file_name=f"respaldo_agenda_{now_chile().strftime('%Y%m%d_%H%M')}.json",
        mime="application/json",
    )


def main() -> None:
    if "ui_lang" not in st.session_state:
        st.session_state["ui_lang"] = "es"
    if "color_format" not in st.session_state:
        st.session_state["color_format"] = "male"

    st.set_page_config(page_title=t("page_title"), layout="wide")
    if "agenda_db" not in st.session_state:
        st.session_state["agenda_db"] = load_db()

    db = st.session_state["agenda_db"]
    curr = now_chile()
    metrics = fetch_top_metrics()

    inject_theme_css(get_theme())
    render_top_bar(curr, metrics)

    p_col1, p_col2 = st.columns([1.15, 1])
    with p_col1:
        chosen_fmt = st.selectbox(
            t("format_label"),
            options=["male", "female"],
            index=0 if st.session_state["color_format"] == "male" else 1,
            format_func=lambda code: (
                f"{t('format_label')}: {t('format_male')}"
                if code == "male"
                else f"{t('format_label')}: {t('format_female')}"
            ),
            label_visibility="collapsed",
        )
        if chosen_fmt != st.session_state["color_format"]:
            st.session_state["color_format"] = chosen_fmt
            st.rerun()
    with p_col2:
        chosen_lang = st.selectbox(
            "Language",
            options=["es", "en"],
            index=0 if st.session_state["ui_lang"] == "es" else 1,
            format_func=lambda code: "Español" if code == "es" else "English",
            label_visibility="collapsed",
        )
        if chosen_lang != st.session_state["ui_lang"]:
            st.session_state["ui_lang"] = chosen_lang
            st.rerun()

    alert_watcher_fragment()

    tab_agenda, tab_notes, tab_contacts = st.tabs(
        [t("tab_agenda"), t("tab_notes"), t("tab_contacts")]
    )
    with tab_agenda:
        render_agenda_tab(db)
    with tab_notes:
        render_notes_tab(db)
    with tab_contacts:
        render_contacts_tab(db)


if __name__ == "__main__":
    main()
