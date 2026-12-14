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


def now_chile() -> datetime:
    return datetime.now(TZ_CHILE)


@st.cache_data(ttl=600)
def fetch_top_metrics(lat: float = -29.9533, lon: float = -71.3436) -> Dict[str, str]:
    temp_str = "--°C"
    usd_str = "N/D"
    uf_str = "N/D"
    utm_str = "N/D"

    try:
        w_resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current": "temperature_2m"},
            timeout=5,
        )
        if w_resp.ok:
            temp = w_resp.json().get("current", {}).get("temperature_2m")
            if temp is not None:
                temp_str = f"{round(float(temp))}°C"
    except Exception:
        pass

    try:
        m_resp = requests.get("https://mindicador.cl/api", timeout=5)
        if m_resp.ok:
            m_data = m_resp.json()
            dolar = m_data.get("dolar", {}).get("valor")
            uf = m_data.get("uf", {}).get("valor")
            utm = m_data.get("utm", {}).get("valor")
            if dolar is not None:
                usd_str = f"${float(dolar):,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
            if uf is not None:
                uf_str = f"${float(uf):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            if utm is not None:
                utm_str = f"${float(utm):,.0f}".replace(",", ".")
    except Exception:
        pass

    return {"temp": temp_str, "usd": usd_str, "uf": uf_str, "utm": utm_str}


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

    def _find_appt() -> Optional[Dict[str, Any]]:
        for item in db["appointments"]:
            if item["id"] == appt["id"]:
                return item
        return None

    target = _find_appt()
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


def render_top_bar(curr: datetime, metrics: Dict[str, str]) -> None:
    st.markdown(
        """
        <style>
        .top-bar-line {
            background: #141820;
            color: #f3f6fa;
            padding: 8px 14px;
            border-radius: 8px;
            font-family: monospace;
            font-size: 14px;
            white-space: nowrap;
            overflow-x: auto;
            border: 1px solid #2b3240;
            margin-bottom: 10px;
        }
        .hour-cell {
            font-weight: 700;
            font-size: 16px;
            padding-top: 6px;
            color: #d0d7de;
        }
        .appt-card {
            background: #1b212c;
            border-left: 4px solid #3b82f6;
            padding: 8px 12px;
            border-radius: 6px;
            margin-bottom: 6px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    line = (
        f"🕒 {curr.strftime('%H:%M')} · "
        f"🌡️ {metrics['temp']} · "
        f"💵 USD {metrics['usd']} · "
        f"📈 UF {metrics['uf']} · "
        f"📊 UTM {metrics['utm']}"
    )
    st.markdown(f'<div class="top-bar-line">{line}</div>', unsafe_allow_html=True)


def render_appointment_form(
    db: Dict[str, Any],
    selected_date: date,
    default_hour: int = 9,
    prefill: Optional[Dict[str, Any]] = None,
    key_prefix: str = "new_appt",
) -> None:
    prefill = prefill or {}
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
    picked_contact = contacts_list[chosen_label_index - 1] if (
        chosen_label_index := contact_options.index(chosen_label)
    ) > 0 else {}

    with st.form(key=f"{key_prefix}_form", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns([1.2, 1.2, 1.5, 1.3])
        with c1:
            appt_date = st.date_input(
                "Fecha",
                value=prefill.get("date", selected_date),
                key=f"{key_prefix}_date",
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
        with c3:
            action_type = st.selectbox(
                "Tipo de acción",
                options=ACTION_TYPES,
                index=ACTION_TYPES.index(prefill["action_type"])
                if prefill.get("action_type") in ACTION_TYPES
                else 0,
                key=f"{key_prefix}_action",
            )
        with c4:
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

        with st.expander("+ Captura de foto, QR y adjuntos"):
            cam_photo = st.camera_input("Tomar foto ahora", key=f"{key_prefix}_cam")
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

        submitted = st.form_submit_button("Guardar cita", type="primary", use_container_width=True)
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
                    else:
                        st.info("Imagen QR guardada; si no se leyó automáticamente, puedes pegarla en el campo de texto.")

                if qr_manual.strip():
                    qr_codes.append(qr_manual.strip())

                for uf in uploaded_files or []:
                    kind = "video" if uf.type and uf.type.startswith("video") else "archivo"
                    saved_attachments.append(save_attachment(uf.getvalue(), uf.name, kind))

                add_appointment(
                    db,
                    {
                        "date": appt_date.isoformat(),
                        "time": appt_time,
                        "title": title,
                        "action_type": action_type,
                        "alert_minutes": alert_mins,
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
                st.session_state.pop("prefill_appt", None)
                st.success("Cita guardada y libreta actualizada.")
                st.rerun()


def render_agenda_tab(db: Dict[str, Any]) -> None:
    if "agenda_date" not in st.session_state:
        st.session_state["agenda_date"] = now_chile().date()

    nav1, nav2, nav3, nav4 = st.columns([1, 2, 1, 1.5])
    with nav1:
        if st.button("< Ayer", use_container_width=True):
            st.session_state["agenda_date"] -= timedelta(days=1)
            st.rerun()
    with nav2:
        picked = st.date_input(
            "Fecha activa",
            value=st.session_state["agenda_date"],
            label_visibility="collapsed",
        )
        if picked != st.session_state["agenda_date"]:
            st.session_state["agenda_date"] = picked
            st.rerun()
    with nav3:
        if st.button("Mañana >", use_container_width=True):
            st.session_state["agenda_date"] += timedelta(days=1)
            st.rerun()
    with nav4:
        if st.button("Ir a Hoy", use_container_width=True):
            st.session_state["agenda_date"] = now_chile().date()
            st.rerun()

    curr_date = st.session_state["agenda_date"]
    st.caption(f"Mostrando día: **{curr_date.strftime('%A %d-%m-%Y')}** (puedes agregar varias citas en una misma hora)")

    prefill = st.session_state.get("prefill_appt")
    with st.expander("Nueva cita / acción", expanded=bool(prefill)):
        render_appointment_form(
            db,
            selected_date=curr_date,
            default_hour=prefill.get("hour", 9) if prefill else 9,
            prefill=prefill,
            key_prefix="main_agenda",
        )

    day_appts = [a for a in db["appointments"] if a.get("date") == curr_date.isoformat()]
    day_appts.sort(key=lambda a: a.get("time", "00:00"))

    for hour in range(7, 22):
        hour_prefix = f"{hour:02d}:"
        slot_appts = [a for a in day_appts if a.get("time", "").startswith(hour_prefix)]

        col_h, col_body = st.columns([1, 7])
        with col_h:
            st.markdown(f'<div class="hour-cell">{hour:02d}:00</div>', unsafe_allow_html=True)
            if st.button("+", key=f"add_h_{hour}", help=f"Agregar cita en bloque {hour:02d}:xx"):
                st.session_state["prefill_appt"] = {"date": curr_date, "hour": hour, "time": f"{hour:02d}:00"}
                st.rerun()

        with col_body:
            if not slot_appts:
                st.markdown(
                    "<div style='color:#6b7280; font-size:13px; padding:6px 0; border-bottom:1px solid #222733;'>—</div>",
                    unsafe_allow_html=True,
                )
            else:
                for a in slot_appts:
                    contact_line = " · ".join(
                        x for x in [a.get("person_name"), a.get("company"), a.get("phone")] if x
                    )
                    att_count = len(a.get("attachments", []))
                    qr_count = len(a.get("qr_codes", []))
                    badge_extras = []
                    if att_count:
                        badge_extras.append(f"📎 {att_count}")
                    if qr_count:
                        badge_extras.append(f"QR {qr_count}")
                    if a.get("alert_minutes"):
                        badge_extras.append(f"🔔 -{a['alert_minutes']}m")

                    st.markdown(
                        f"""
                        <div class="appt-card">
                            <strong>{a.get('time')} · [{a.get('action_type')}] {a.get('title')}</strong>
                            <span style="float:right; font-size:12px; color:#93c5fd;">{a.get('status')} · {' '.join(badge_extras)}</span><br/>
                            <span style="font-size:13px; color:#cbd5e1;">{contact_line}</span>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    with st.expander(f"Gestionar ({a.get('time')} - {a.get('title')})", expanded=False):
                        st.write(f"**Estado:** {a.get('status')}")
                        if a.get("address"):
                            st.write(f"**Dirección:** {a['address']}")
                        if a.get("email"):
                            st.write(f"**Email:** {a['email']}")
                        if a.get("website"):
                            st.write(f"**Web:** {a['website']} | **Redes:** {a.get('social', '')}")
                        for q in a.get("qr_codes", []):
                            st.code(q, language="text")
                        for att in a.get("attachments", []):
                            st.write(f"- {att.get('name')} ({att.get('kind')}) -> `{att.get('stored_path')}`")

                        new_status = st.selectbox(
                            "Cambiar estado",
                            options=STATUS_TYPES,
                            index=STATUS_TYPES.index(a.get("status", "Pendiente")),
                            key=f"st_{a['id']}",
                        )
                        new_note = st.text_input(
                            "Nota de resultado / seguimiento",
                            value=a.get("result_note", ""),
                            key=f"rn_{a['id']}",
                        )
                        b1, b2 = st.columns(2)
                        with b1:
                            if st.button("Actualizar cita", key=f"upd_{a['id']}", use_container_width=True):
                                a["status"] = new_status
                                a["result_note"] = new_note
                                if new_status in ("Realizada", "Cancelada"):
                                    a["alert_dismissed"] = True
                                save_db(db)
                                st.rerun()
                        with b2:
                            if st.button("Eliminar cita", key=f"del_{a['id']}", use_container_width=True):
                                db["appointments"] = [x for x in db["appointments"] if x["id"] != a["id"]]
                                save_db(db)
                                st.rerun()


def render_notes_tab(db: Dict[str, Any]) -> None:
    st.subheader("Notas rápidas (sin horario fijo)")
    st.caption(
        "Para anotar cosas al vuelo —ej. *'Hoy vi a mi amiga XX, llamar para confirmar cita'*— sin forzar una hora."
    )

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
        if st.form_submit_button("Guardar nota", type="primary"):
            if note_text.strip():
                add_note(db, note_text, n_person, n_company)
                st.success("Nota guardada.")
                st.rerun()
            else:
                st.warning("Escribe algo antes de guardar.")

    show_resolved = st.checkbox("Mostrar notas resueltas", value=False)
    for n in db["notes"]:
        if not show_resolved and n.get("status") == "Resuelta":
            continue
        with st.container(border=True):
            st.write(f"**{n.get('text')}**")
            meta = f"Creada: {n.get('created_at')} · Estado: {n.get('status')}"
            if n.get("person_name") or n.get("company"):
                meta += f" · {n.get('person_name', '')} {n.get('company', '')}"
            st.caption(meta)

            c1, c2, c3 = st.columns(3)
            with c1:
                if n.get("status") != "Resuelta":
                    if st.button("Marcar resuelta", key=f"res_{n['id']}", use_container_width=True):
                        n["status"] = "Resuelta"
                        save_db(db)
                        st.rerun()
            with c2:
                if st.button("Convertir en cita", key=f"to_appt_{n['id']}", use_container_width=True):
                    st.session_state["prefill_appt"] = {
                        "date": now_chile().date(),
                        "hour": 9,
                        "time": "09:00",
                        "title": n.get("text", "")[:80],
                        "contact_id": n.get("contact_id"),
                        "person_name": n.get("person_name", ""),
                        "company": n.get("company", ""),
                    }
                    st.info("Cargada en el formulario de Nueva cita en la pestaña Agenda.")
            with c3:
                if st.button("Borrar nota", key=f"del_n_{n['id']}", use_container_width=True):
                    db["notes"] = [x for x in db["notes"] if x["id"] != n["id"]]
                    save_db(db)
                    st.rerun()


def render_contacts_tab(db: Dict[str, Any]) -> None:
    st.subheader("Libreta de direcciones automática (A–Z)")
    st.caption("Se alimenta en paralelo al guardar citas o notas con persona o empresa.")

    top1, top2 = st.columns([2, 1])
    with top1:
        query = st.text_input("Buscar por nombre, empresa, teléfono, email o dirección", "")
    with top2:
        order_by = st.radio("Ordenar A–Z por", options=["person", "company"], format_func=lambda x: "Persona" if x == "person" else "Empresa", horizontal=True)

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
                    st.success("Datos precargados en Nueva cita.")

    st.divider()
    st.download_button(
        "Respaldar base completa (JSON)",
        data=st.session_state["agenda_db"] and __import__("json").dumps(db, ensure_ascii=False, indent=2),
        file_name=f"respaldo_agenda_{now_chile().strftime('%Y%m%d_%H%M')}.json",
        mime="application/json",
    )


def main() -> None:
    st.set_page_config(page_title="Agenda Operativa", layout="wide")
    if "agenda_db" not in st.session_state:
        st.session_state["agenda_db"] = load_db()

    db = st.session_state["agenda_db"]
    curr = now_chile()
    metrics = fetch_top_metrics()

    render_top_bar(curr, metrics)
    alert_watcher_fragment()

    tab_agenda, tab_notes, tab_contacts = st.tabs(["Agenda por hora", "Notas", "Libreta (A–Z)"])
    with tab_agenda:
        render_agenda_tab(db)
    with tab_notes:
        render_notes_tab(db)
    with tab_contacts:
        render_contacts_tab(db)


if __name__ == "__main__":
    main()
