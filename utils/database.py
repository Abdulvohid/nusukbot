# utils/database.py
import sqlite3
import threading
import uuid
import re
import openpyxl
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

DB_PATH = "database.sqlite"
db_lock = threading.Lock()

# admin.py va boshqa modullar ishlatadigan barcha ustunlar.
REQUIRED_COLUMNS = {
    "chat_id": "TEXT",
    "passport": "TEXT",
    "visa": "TEXT",
    "name": "TEXT",
    "nationality": "TEXT",
    "dob": "TEXT",
    "gender": "TEXT DEFAULT 'Noma''lum'",
    "group_name": "TEXT DEFAULT 'Kiritilmagan'",
    "status": "TEXT DEFAULT 'Kutmoqda'",
    "email": "TEXT",
    "password": "TEXT",
    "permit_time": "TEXT",
    "is_confident": "INTEGER",
    "is_exported": "INTEGER DEFAULT 0",
    "nusuk_id": "TEXT",
    "device_id": "TEXT",  # YANI: device_id qo'shildi
    "timestamp": "DATETIME DEFAULT CURRENT_TIMESTAMP",
}

KNOWN_ABBREVIATIONS = {"mchj", "xk", "aj", "duk", "yatt", "qk", "llc", "ltd", "ooo", "vip"}


def _get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.execute("PRAGMA busy_timeout=15000")
    return conn


def init_db():
    """Baza va barcha ustunlarni (eski bazalarda yetishmayotganlarini ham) yaratish."""
    with db_lock:
        conn = _get_connection()
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS visas (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        chat_id TEXT,
                        passport TEXT,
                        visa TEXT,
                        name TEXT,
                        nationality TEXT,
                        dob TEXT,
                        gender TEXT DEFAULT "Noma'lum",
                        group_name TEXT DEFAULT "Kiritilmagan",
                        status TEXT DEFAULT "Kutmoqda",
                        email TEXT,
                        password TEXT,
                        permit_time TEXT,
                        device_id TEXT,  -- YANI: device_id qo'shildi
                        is_confident INTEGER,
                        is_exported INTEGER DEFAULT 0,
                        nusuk_id TEXT,
                        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                    )''')

        c.execute("PRAGMA journal_mode=WAL")

        c.execute("PRAGMA table_info(visas)")
        existing_cols = {row[1] for row in c.fetchall()}

        for col_name, col_def in REQUIRED_COLUMNS.items():
            if col_name not in existing_cols:
                try:
                    c.execute(f"ALTER TABLE visas ADD COLUMN {col_name} {col_def}")
                except sqlite3.OperationalError:
                    pass

        c.execute("CREATE INDEX IF NOT EXISTS idx_visas_passport ON visas(passport)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_visas_visa ON visas(visa)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_visas_status ON visas(status)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_visas_group ON visas(group_name)")

        conn.commit()
        conn.close()


def normalize_firma_name(raw_name: str) -> str:
    raw_name = (raw_name or "").strip()
    if not raw_name:
        return raw_name

    result_words = []
    for word in raw_name.split():
        bare = word.lower().strip(".,")
        if bare in KNOWN_ABBREVIATIONS:
            result_words.append(word.upper())
        else:
            result_words.append(word[0].upper() + word[1:].lower())
    return " ".join(result_words)


def is_duplicate(passport, visa):
    passport = (passport or "").strip()
    visa = (visa or "").strip()

    if not passport and not visa:
        return False

    with db_lock:
        conn = _get_connection()
        c = conn.cursor()
        if passport and visa:
            c.execute("SELECT id FROM visas WHERE passport=? OR visa=?", (passport, visa))
        elif passport:
            c.execute("SELECT id FROM visas WHERE passport=?", (passport,))
        else:
            c.execute("SELECT id FROM visas WHERE visa=?", (visa,))
        res = c.fetchone()
        conn.close()
        return bool(res)


def add_visa_record(chat_id, passport, visa, name, nationality, dob, is_confident, group_name="Kiritilmagan", gender="Noma'lum"):
    with db_lock:
        conn = _get_connection()
        c = conn.cursor()
        c.execute('''INSERT INTO visas (chat_id, passport, visa, name, nationality, dob, is_confident, group_name, gender)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                  (chat_id, passport, visa, name, nationality, dob, int(is_confident), group_name, gender))
        conn.commit()
        conn.close()


def build_global_excel_report(chat_id=None):
    with db_lock:
        conn = _get_connection()
        c = conn.cursor()
        # YANGILIK: nusuk_id ustuni bazadan chaqirilmoqda
        c.execute('''SELECT group_name, name, nationality, passport, visa, gender, status, email, password, permit_time, nusuk_id 
                      FROM visas ORDER BY id DESC''')
        rows = c.fetchall()
        conn.close()

    if not rows:
        return None

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Zamzam_CRM_Baza"

    # YANGILIK: Excel bosh qatoriga (header) Nusuk ID qo'shildi
    headers = ["Guruh/Firma", "Ism-Familiya", "Millat", "Pasport", "Viza", "Jinsi", "Holati", "Email", "Parol", "Bron Vaqti", "Nusuk ID"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for row in rows:
        ws.append(list(row))

    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = max((len(str(cell.value)) for cell in col_cells if cell.value), default=12)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, 35)

    unique_suffix = f"{chat_id}_" if chat_id else ""
    xlsx_path = f"Umumiy_Baza_Zamzam_{unique_suffix}{uuid.uuid4().hex[:8]}.xlsx"
    wb.save(xlsx_path)
    return xlsx_path


def get_groups_summary():
    with db_lock:
        conn = _get_connection()
        c = conn.cursor()
        c.execute('''SELECT group_name, status, COUNT(*) FROM visas
                      GROUP BY group_name, status ORDER BY group_name''')
        rows = c.fetchall()
        conn.close()

    groups = {}
    for group_name, status, count in rows:
        groups.setdefault(group_name, {"total": 0})
        groups[group_name]["total"] += count
        groups[group_name][status] = count
    return groups


def build_group_excel_report(group_name):
    with db_lock:
        conn = _get_connection()
        c = conn.cursor()
        # YANGILIK: nusuk_id ustuni bazadan chaqirilmoqda
        c.execute('''SELECT group_name, name, nationality, passport, visa, gender, status, email, password, permit_time, nusuk_id 
                      FROM visas WHERE group_name=? ORDER BY id DESC''', (group_name,))
        rows = c.fetchall()
        conn.close()

    if not rows:
        return None

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = re.sub(r'[\\/*?:\[\]]', '_', group_name)[:31] or "Guruh"

    # YANGILIK: Excel bosh qatoriga (header) Nusuk ID qo'shildi
    headers = ["Guruh/Firma", "Ism-Familiya", "Millat", "Pasport", "Viza", "Jinsi", "Holati", "Email", "Parol", "Bron Vaqti", "Nusuk ID"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for row in rows:
        ws.append(list(row))

    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = max((len(str(cell.value)) for cell in col_cells if cell.value), default=12)
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 2, 35)

    safe_filename = re.sub(r'[\\/*?:"<>|\[\]]', '_', group_name)
    xlsx_path = f"Guruh_{safe_filename}_{uuid.uuid4().hex[:8]}.xlsx"
    wb.save(xlsx_path)
    return xlsx_path


def clear_group_data(group_name, create_backup=True):
    """Berilgan guruh (masalan 'Test') ma'lumotlarini bazadan butunlay
    o'chiradi. XAVFSIZLIK: standart holatda, o'chirishdan OLDIN avtomatik
    shu guruhning to'liq Excel zaxira nusxasini yaratadi - shunda
    tasodifan kerakli ma'lumot butunlay yo'qolib ketmaydi."""
    backup_path = None
    if create_backup:
        backup_path = build_group_excel_report(group_name)

    with db_lock:
        conn = _get_connection()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM visas WHERE group_name=?", (group_name,))
        count = c.fetchone()[0]
        c.execute("DELETE FROM visas WHERE group_name=?", (group_name,))
        conn.commit()
        conn.close()

    return count, backup_path