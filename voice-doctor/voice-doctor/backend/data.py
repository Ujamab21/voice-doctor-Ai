"""Mock clinic data (in-memory) and the logic behind the three tools."""
import re
import threading
from datetime import date, timedelta

_lock = threading.Lock()

DOCTORS = [
    {"id": "d1", "name": "Dr. Asha Rao", "speciality": "General Physician"},
    {"id": "d2", "name": "Dr. Vikram Shah", "speciality": "Cardiologist"},
    {"id": "d3", "name": "Dr. Meera Iyer", "speciality": "Dermatologist"},
    {"id": "d4", "name": "Dr. Rahul Desai", "speciality": "Orthopedic"},
]
HOURS = ["10:00", "11:00", "14:00", "15:30", "17:00"]
SLOTS: dict[str, dict] = {}
APPOINTMENTS: list[dict] = []


def _seed():
    today = date.today()
    for d in DOCTORS:
        for off in range(1, 4):
            day = (today + timedelta(days=off)).isoformat()
            for h in HOURS:
                sid = f"{d['id']}_{day}_{h.replace(':', '')}"
                SLOTS[sid] = {"id": sid, "doctor_id": d["id"], "date": day, "time": h, "booked": False}


_seed()


def _doc(doctor_id):
    return next(d for d in DOCTORS if d["id"] == doctor_id)


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    return digits[-10:] if len(digits) >= 10 else digits


def check_availability(doctor_name: str = "", speciality: str = "", date: str = ""):
    out = []
    with _lock:
        for s in SLOTS.values():
            d = _doc(s["doctor_id"])
            if s["booked"]:
                continue
            if doctor_name and doctor_name.lower().replace("dr.", "").strip() not in d["name"].lower():
                continue
            if speciality and speciality.lower() not in d["speciality"].lower():
                continue
            if date and s["date"] != date:
                continue
            out.append({"slot_id": s["id"], "doctor": d["name"], "speciality": d["speciality"],
                        "date": s["date"], "time": s["time"]})
    return {"count": len(out), "slots": out[:10]}


def book(slot_id: str, phone_number: str, patient_name: str = "Caller"):
    phone = normalize_phone(phone_number)
    if len(phone) != 10:
        return {"ok": False, "error": "Phone number must be 10 digits."}
    with _lock:
        slot = SLOTS.get(slot_id)
        if not slot:
            return {"ok": False, "error": "Unknown slot_id."}
        if slot["booked"]:
            return {"ok": False, "error": "Slot already taken."}
        if any(a["phone"] == phone for a in APPOINTMENTS):
            return {"ok": False, "error": "This number already has an appointment. Cancel it first."}
        slot["booked"] = True
        d = _doc(slot["doctor_id"])
        appt = {"id": f"a{len(APPOINTMENTS) + 1}-{slot_id}", "slot_id": slot_id, "phone": phone,
                "patient": patient_name, "doctor": d["name"], "date": slot["date"], "time": slot["time"]}
        APPOINTMENTS.append(appt)
    return {"ok": True, "appointment": appt}


def cancel(phone_number: str):
    phone = normalize_phone(phone_number)
    with _lock:
        appt = next((a for a in APPOINTMENTS if a["phone"] == phone), None)
        if not appt:
            return {"ok": False, "error": "No appointment found for this number."}
        APPOINTMENTS.remove(appt)
        SLOTS[appt["slot_id"]]["booked"] = False
    return {"ok": True, "cancelled": appt}


def state():
    with _lock:
        return {"doctors": DOCTORS, "slots": list(SLOTS.values()), "appointments": list(APPOINTMENTS)}
