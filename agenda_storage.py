import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path("agenda_data")
ATTACHMENTS_DIR = BASE_DIR / "adjuntos"
DB_FILE = BASE_DIR / "agenda_db.json"


def _ensure_dirs() -> None:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)


def _default_db() -> Dict[str, Any]:
    return {
        "appointments": [],
        "contacts": [],
        "notes": [],
        "updated_at": datetime.now().isoformat(),
    }


def load_db() -> Dict[str, Any]:
    _ensure_dirs()
    if not DB_FILE.exists():
        data = _default_db()
        save_db(data)
        return data
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for key in ("appointments", "contacts", "notes"):
            if key not in data or not isinstance(data[key], list):
                data[key] = []
        return data
    except Exception:
        return _default_db()


def save_db(data: Dict[str, Any]) -> None:
    _ensure_dirs()
    data["updated_at"] = datetime.now().isoformat()
    tmp_file = DB_FILE.with_suffix(".json.tmp")
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_file, DB_FILE)


def save_attachment(file_bytes: bytes, original_name: str, kind: str = "archivo") -> Dict[str, Any]:
    _ensure_dirs()
    safe_name = "".join(c if c.isalnum() or c in ("-", "_", ".") else "_" for c in original_name)
    unique_id = uuid.uuid4().hex[:8]
    stored_name = f"{unique_id}_{safe_name or 'adjunto'}"
    dest_path = ATTACHMENTS_DIR / stored_name
    with open(dest_path, "wb") as f:
        f.write(file_bytes)
    return {
        "id": unique_id,
        "name": original_name or stored_name,
        "stored_path": str(dest_path),
        "kind": kind,
        "size_bytes": len(file_bytes),
        "created_at": datetime.now().isoformat(),
    }


def upsert_contact_from_data(db: Dict[str, Any], contact_payload: Dict[str, str]) -> Optional[str]:
    person = (contact_payload.get("person_name") or "").strip()
    company = (contact_payload.get("company") or "").strip()
    phone = (contact_payload.get("phone") or "").strip()
    email = (contact_payload.get("email") or "").strip()
    address = (contact_payload.get("address") or "").strip()
    website = (contact_payload.get("website") or "").strip()
    social = (contact_payload.get("social") or "").strip()

    if not any([person, company, phone, email, address, website, social]):
        return None

    target = None
    for c in db["contacts"]:
        same_person = person and c.get("person_name", "").strip().lower() == person.lower()
        same_company = company and c.get("company", "").strip().lower() == company.lower()
        same_phone = phone and c.get("phone", "").strip() == phone
        same_email = email and c.get("email", "").strip().lower() == email.lower()
        if (person and company and same_person and same_company) or same_phone or same_email or (
            not company and same_person
        ) or (not person and same_company):
            target = c
            break

    if target is None:
        contact_id = uuid.uuid4().hex[:10]
        target = {
            "id": contact_id,
            "person_name": person,
            "company": company,
            "phone": phone,
            "email": email,
            "address": address,
            "website": website,
            "social": social,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }
        db["contacts"].append(target)
    else:
        for field, val in [
            ("person_name", person),
            ("company", company),
            ("phone", phone),
            ("email", email),
            ("address", address),
            ("website", website),
            ("social", social),
        ]:
            if val:
                target[field] = val
        target["updated_at"] = datetime.now().isoformat()

    return target["id"]


def add_appointment(db: Dict[str, Any], appt: Dict[str, Any]) -> Dict[str, Any]:
    appt_id = uuid.uuid4().hex[:10]
    contact_id = upsert_contact_from_data(db, appt)
    record = {
        "id": appt_id,
        "date": appt["date"],  # YYYY-MM-DD
        "time": appt["time"],  # HH:MM
        "title": appt["title"].strip(),
        "action_type": appt.get("action_type", "Reunión"),
        "alert_minutes": int(appt.get("alert_minutes", 15)),
        "alert_dismissed": False,
        "snooze_until": None,
        "status": appt.get("status", "Pendiente"),
        "result_note": appt.get("result_note", "").strip(),
        "contact_id": contact_id,
        "person_name": (appt.get("person_name") or "").strip(),
        "company": (appt.get("company") or "").strip(),
        "phone": (appt.get("phone") or "").strip(),
        "email": (appt.get("email") or "").strip(),
        "address": (appt.get("address") or "").strip(),
        "website": (appt.get("website") or "").strip(),
        "social": (appt.get("social") or "").strip(),
        "attachments": appt.get("attachments", []),
        "qr_codes": appt.get("qr_codes", []),
        "created_at": datetime.now().isoformat(),
    }
    db["appointments"].append(record)
    save_db(db)
    return record


def add_note(db: Dict[str, Any], text: str, person_name: str = "", company: str = "") -> Dict[str, Any]:
    contact_id = upsert_contact_from_data(
        db, {"person_name": person_name, "company": company}
    )
    note = {
        "id": uuid.uuid4().hex[:10],
        "text": text.strip(),
        "status": "Abierta",  # Abierta | Resuelta
        "contact_id": contact_id,
        "person_name": person_name.strip(),
        "company": company.strip(),
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    db["notes"].insert(0, note)
    save_db(db)
    return note


def sorted_contacts(contacts: List[Dict[str, Any]], by: str = "person") -> List[Dict[str, Any]]:
    if by == "company":
        return sorted(
            contacts,
            key=lambda c: (
                (c.get("company") or c.get("person_name") or "zzz").lower(),
                (c.get("person_name") or "").lower(),
            ),
        )
    return sorted(
        contacts,
        key=lambda c: (
            (c.get("person_name") or c.get("company") or "zzz").lower(),
            (c.get("company") or "").lower(),
        ),
    )
