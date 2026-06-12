"""
Dummy API server — RSK Ngesti Waluyo (Qontak Agentic AI)
=========================================================
Mengisi 3 endpoint yang TIDAK tersedia di sandbox Mekari Sehat:

  ACTION 1  GET  /api/v1/patients/lookup-rm?rm={no_rm}        check_no_rm
  ACTION 7  POST /api/v1/patients/register-full              register_new_patient
  ACTION 13 GET  /api/v1/appointments/{appointment_id}/queue get_queue_number

Style response & error mengikuti sandbox (lihat API Docs):
  - Success  : object dibungkus named key ("patient", "patients")
  - Error    : { "error": { "code", "message", "details": {} } }
  - Datetime : ISO-8601 +07:00 (WIB)
  - Codes    : PATIENT_NOT_FOUND, PATIENT_ALREADY_EXISTS, VALIDATION_ERROR, UNAUTHORIZED

Data in-memory (reset tiap restart). Port 3001.
Run:  python server.py        (atau)  uvicorn server:app --port 3001
"""

import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

WIB = timezone(timedelta(hours=7))  # Waktu Indonesia Barat (UTC+7)

app = FastAPI(title="RSK Ngesti Waluyo — Dummy API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

CLINIC_NAMES = [
    "Penyakit Dalam", "Rehabilitasi Medis", "Bedah Orthopedi", "Saraf",
    "Mata", "Kesehatan Anak", "Jantung", "Paru", "Gigi & Mulut",
    "Kulit & Kelamin", "Obstetri & Kebidanan",
]

# --------------------------------------------------------------------------- #
# In-memory store
# --------------------------------------------------------------------------- #
# Tiap pasien menyimpan field internal lengkap. Tiap endpoint mem-project
# subset field sesuai kontrak Actions List.
PATIENTS: list[dict] = []
_seq = {"patient_id": 0, "no_rm": 12344}  # next id = pat_0001, next rm = 00012345


def _now_iso() -> str:
    return datetime.now(WIB).replace(microsecond=0).isoformat()


def _next_patient_id() -> str:
    _seq["patient_id"] += 1
    return f"pat_{_seq['patient_id']:04d}"


def _next_no_rm() -> str:
    _seq["no_rm"] += 1
    return f"{_seq['no_rm']:08d}"


def _seed():
    seeds = [
        ("Budi Santoso",   "male",   "+628123456789", "1985-03-12", "BPJS", "Jl. Parakan No. 10, Temanggung",      "3323011203850001"),
        ("Siti Aminah",    "female", "+628198765432", "1990-07-15", "BPJS", "Jl. Raya Parakan No. 5, Temanggung",  "3323015507900002"),
        ("Haryono Widodo", "male",   "+628211223344", "1978-11-02", "Umum", "Jl. Diponegoro No. 22, Temanggung",   "3323010211780003"),
        ("Dewi Lestari",   "female", "+628155667788", "1995-01-28", "BPJS", "Jl. Suyoto No. 8, Parakan, Temanggung","3323016801950004"),
        ("Ahmad Fauzi",    "male",   "+628177889900", "1982-09-05", "Umum", "Jl. Jenderal Sudirman No. 40, Temanggung","3323010509820005"),
    ]
    for full_name, gender, phone, dob, penanggung, alamat, nik in seeds:
        PATIENTS.append({
            "id": _next_patient_id(),
            "no_rm": _next_no_rm(),
            "full_name": full_name,
            "phone": phone,
            "date_of_birth": dob,
            "gender": gender,
            "alamat": alamat,
            "nik": nik,
            "email": "",
            "penanggung": penanggung,
            "created_at": "2024-01-01T08:00:00+07:00",
        })


_seed()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def err(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": details or {}}},
    )


def public_patient(p: dict) -> dict:
    """Field publik untuk register-full response (urutan sesuai spec)."""
    return {
        "id": p["id"],
        "no_rm": p["no_rm"],
        "full_name": p["full_name"],
        "phone": p["phone"],
        "date_of_birth": p["date_of_birth"],
        "gender": p["gender"],
        "alamat": p["alamat"],
        "nik": p["nik"],
        "email": p["email"],
        "created_at": p["created_at"],
    }


# --------------------------------------------------------------------------- #
# Auth — terima X-API-Key ATAU Authorization: Bearer <key> (value apa pun, untuk
# testing). Sama seperti sandbox yang menerima kedua skema. Tidak menolak request
# tanpa key (mode testing); /health memang tanpa auth.
# --------------------------------------------------------------------------- #
def _auth_scheme(request: Request) -> str:
    if request.headers.get("x-api-key"):
        return "X-API-Key"
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer ") and auth[7:].strip():
        return "Bearer"
    return "none"


# --------------------------------------------------------------------------- #
# Request logging — print method, path, status
# --------------------------------------------------------------------------- #
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    ms = (time.perf_counter() - start) * 1000
    q = f"?{request.url.query}" if request.url.query else ""
    auth = _auth_scheme(request)
    print(f"[{_now_iso()}] {request.method} {request.url.path}{q} -> {response.status_code} ({ms:.0f}ms) [auth:{auth}]", flush=True)
    return response


# --------------------------------------------------------------------------- #
# Health + debug
# --------------------------------------------------------------------------- #
@app.get("/health")
def health():
    return {"status": "ok", "service": "rsk-ngesti-waluyo-dummy-api", "time": _now_iso()}


@app.get("/api/v1/patients")
def list_patients():
    return {"patients": PATIENTS, "count": len(PATIENTS)}


# --------------------------------------------------------------------------- #
# ACTION 1 — check_no_rm
# GET /api/v1/patients/lookup-rm?rm={no_rm}
# --------------------------------------------------------------------------- #
@app.get("/api/v1/patients/lookup-rm")
def lookup_rm(rm: str = ""):
    rm = (rm or "").strip()
    for p in PATIENTS:
        if p["no_rm"] == rm:
            return {
                "patient": {
                    "id": p["id"],
                    "no_rm": p["no_rm"],
                    "full_name": p["full_name"],
                    "phone": p["phone"],
                    "gender": p["gender"],
                    "alamat": p["alamat"],
                    "penanggung": p["penanggung"],
                }
            }
    return err(404, "PATIENT_NOT_FOUND", "Nomor Rekam Medis tidak ditemukan")


# --------------------------------------------------------------------------- #
# ACTION 7 — register_new_patient
# POST /api/v1/patients/register-full
# --------------------------------------------------------------------------- #
@app.post("/api/v1/patients/register-full")
async def register_full(request: Request):
    try:
        body = await request.json()
    except Exception:
        return err(400, "VALIDATION_ERROR", "Body harus berupa JSON yang valid")
    if not isinstance(body, dict):
        return err(400, "VALIDATION_ERROR", "Body harus berupa object JSON")

    full_name = str(body.get("full_name", "")).strip()
    phone = str(body.get("phone", "")).strip()
    date_of_birth = str(body.get("date_of_birth", "")).strip()
    gender = str(body.get("gender", "")).strip().lower()
    alamat = str(body.get("alamat", "")).strip()
    nik = str(body.get("nik", "")).strip()
    email = str(body.get("email", "")).strip()

    # --- Validasi field wajib ---
    if not full_name:
        return err(400, "VALIDATION_ERROR", "Nama lengkap (full_name) wajib diisi")
    if not gender:
        return err(400, "VALIDATION_ERROR", "Jenis kelamin (gender) wajib diisi")
    if gender not in ("male", "female"):
        return err(400, "VALIDATION_ERROR", 'gender harus "male" atau "female"')
    if not alamat:
        return err(400, "VALIDATION_ERROR", "Alamat (alamat) wajib diisi")

    # --- Validasi phone (+62) ---
    if not re.fullmatch(r"\+62\d{7,14}", phone):
        return err(400, "VALIDATION_ERROR", "Nomor HP harus format +62 (contoh: +628123456789)")

    # --- Validasi NIK (16 digit angka) ---
    if not re.fullmatch(r"\d{16}", nik):
        return err(400, "VALIDATION_ERROR", "NIK harus 16 digit angka")

    # --- Validasi tanggal lahir (YYYY-MM-DD) ---
    try:
        datetime.strptime(date_of_birth, "%Y-%m-%d")
    except ValueError:
        return err(400, "VALIDATION_ERROR", "Tanggal lahir (date_of_birth) harus format YYYY-MM-DD")

    # --- Cek duplikasi (phone ATAU nik) ---
    for p in PATIENTS:
        if p["phone"] == phone or p["nik"] == nik:
            return err(
                409,
                "PATIENT_ALREADY_EXISTS",
                "Pasien dengan nomor HP atau NIK ini sudah terdaftar",
                {"patient_id": p["id"]},
            )

    # --- Buat pasien baru ---
    patient = {
        "id": _next_patient_id(),
        "no_rm": _next_no_rm(),
        "full_name": full_name,
        "phone": phone,
        "date_of_birth": date_of_birth,
        "gender": gender,
        "alamat": alamat,
        "nik": nik,
        "email": email,
        "penanggung": "Umum",
        "created_at": _now_iso(),
    }
    PATIENTS.append(patient)
    return JSONResponse(status_code=201, content={"patient": public_patient(patient)})


# --------------------------------------------------------------------------- #
# ACTION 13 — get_queue_number
# GET /api/v1/appointments/{appointment_id}/queue
# --------------------------------------------------------------------------- #
@app.get("/api/v1/appointments/{appointment_id}/queue")
def get_queue_number(appointment_id: str):
    queue_number = random.randint(1, 70)
    clinic_name = random.choice(CLINIC_NAMES)
    return {
        "appointment_id": appointment_id,
        "queue_number": queue_number,
        "estimated_wait_minutes": queue_number * 3,
        "clinic_name": clinic_name,
        "message": f"Nomor antrean Poliklinik: {queue_number}",
    }


if __name__ == "__main__":
    import uvicorn

    # Railway (dan PaaS lain) menyuntikkan port lewat env var PORT. Lokal: 3001.
    port = int(os.environ.get("PORT", "3001"))
    print("=" * 64)
    print(" RSK Ngesti Waluyo - Dummy API  (Qontak Agentic AI)")
    print(f" listening on 0.0.0.0:{port}   |   health: /health")
    print("=" * 64)
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")
