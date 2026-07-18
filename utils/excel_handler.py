# utils/excel_handler.py
import sqlite3
import pandas as pd

from utils.database import DB_PATH, db_lock

FIELD_RULES = {
    "passport": {
        "positive": ["جواز", "pasport", "passport", "паспорт"],
        "negative": ["تاريخ", "انتهاء", "صادر", "expiry", "expire", "date",
                     "дата", "окончан", "истечен", "срок"],
    },
    "visa": {
        "positive": ["تأشيرة", "تاشيرة", "viza", "visa", "виз"],
        "negative": ["تاريخ", "اصدار", "تمديد", "نوع", "date", "issue", "extend", "type",
                      "дата", "выдач", "продлен", "тип"],
    },
    "name": {
        "positive": ["اسم", "ism", "name", "ф.и.о", "fio", "фио", "имя"],
        "negative": ["وكيل", "agent", "агент", "unnamed"],
    },
    "nationality": {
        "positive": ["جنسية", "millat", "fuqarolik", "fuqaroligi", "nationality", "country",
                      "гражданств", "национальност"],
        "negative": ["وكيل", "agent", "агент"],
        # TUZATILDI: ba'zi rasmiy hujjat-formatlarida (masalan "دولة
        # الوكيل" - "Agent davlati") sayohatchining O'ZINING millatini
        # bildiradi, kompaniya nomini emas - lekin "وكيل"/"agent" so'zi
        # borligi uchun yuqoridagi "negative" qoidasi buni to'g'ridan-
        # to'g'ri rad etib yuborardi. Shu sabab "دولة" (davlat/country,
        # umumiyroq so'z) uchun ZAXIRA qidiruv qo'shildi - bu FAQAT
        # yuqoridagi ANIQROQ kalit so'zlar bilan HECH NARSA topilmasa
        # ishga tushadi.
        "fallback_positive": ["دولة"],
    },
    "gender": {
        "positive": ["نوع", "jinsi", "gender", "jins", "sex", "пол"],
        "negative": [],
    },
}


def _normalize(text) -> str:
    return str(text).strip().lower()


def _find_column(columns_normalized, positive, negative, fallback_positive=None):
    # 1-bosqich: aniq kalit so'z, "negative" so'zsiz
    for idx, col in enumerate(columns_normalized):
        if any(p in col for p in positive) and not any(n in col for n in negative):
            return idx
    # 2-bosqich (ZAXIRA): umumiyroq kalit so'z - "negative" so'z bo'lsa
    # ham qabul qilinadi, chunki hech narsa topilmaganidan ko'ra yaxshiroq.
    if fallback_positive:
        for idx, col in enumerate(columns_normalized):
            if any(p in col for p in fallback_positive):
                return idx
    return -1


def _detect_columns(df):
    columns_normalized = [_normalize(c) for c in df.columns]
    return {field: _find_column(columns_normalized, rules["positive"], rules["negative"], rules.get("fallback_positive"))
            for field, rules in FIELD_RULES.items()}


def _classify_gender(raw_value: str) -> str:
    v = raw_value.strip().lower()
    if "ذكر" in raw_value or v in ("erkak", "male", "m", "m.", "м", "м.", "муж", "муж.", "мужской"):
        return "Erkak"
    if "أنثى" in raw_value or v in ("ayol", "female", "f", "f.", "ж", "ж.", "жен", "жен.", "женский"):
        return "Ayol"
    return "Noma'lum"


def _clean_cell(value) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _find_header_row(file_path, max_scan_rows=10):
    try:
        raw = pd.read_excel(file_path, header=None, nrows=max_scan_rows)
    except Exception:
        return 0

    all_keywords = []
    for rules in FIELD_RULES.values():
        all_keywords.extend(rules["positive"])

    best_row_idx = 0
    best_score = 0
    for row_idx in range(len(raw)):
        row_values = [_normalize(v) for v in raw.iloc[row_idx].tolist()]
        score = sum(1 for v in row_values for kw in all_keywords if kw in v)
        if score > best_score:
            best_score = score
            best_row_idx = row_idx
    return best_row_idx


def preview_excel_file(file_path):
    try:
        header_row = _find_header_row(file_path)
        df = pd.read_excel(file_path, header=header_row)
    except Exception as e:
        return {"valid": False, "error": f"❌ Excel faylni ochib bo'lmadi:\n<code>{e}</code>"}

    if df.empty:
        return {"valid": False, "error": "❌ Fayl bo'sh - qatorlar topilmadi."}

    cols = _detect_columns(df)

    if cols["passport"] == -1 or cols["visa"] == -1:
        col_list = ", ".join(str(c) for c in df.columns)
        missing = []
        if cols["passport"] == -1: missing.append("Pasport")
        if cols["visa"] == -1: missing.append("Viza")
        return {
            "valid": False,
            "error": (
                f"❌ Fayldan <b>{' va '.join(missing)}</b> ustunini topa olmadim.\n\n"
                f"Fayldagi ustunlar: <code>{col_list}</code>\n\n"
                f"<i>Ustun sarlavhasida \"جواز\"/\"pasport\" (pasport uchun) yoki "
                f"\"تأشيرة\"/\"viza\" (viza uchun) so'zi bo'lishi kerak.</i>"
            ),
        }

    male = female = unknown = 0
    if cols["gender"] != -1:
        gender_col_name = df.columns[cols["gender"]]
        for val in df[gender_col_name]:
            classified = _classify_gender(_clean_cell(val))
            if classified == "Erkak": male += 1
            elif classified == "Ayol": female += 1
            else: unknown += 1
    else:
        unknown = len(df)

    return {
        "valid": True,
        "total": len(df),
        "male": male,
        "female": female,
        "unknown": unknown,
        "col_idx": cols,
        "pass_col_name": str(df.columns[cols["passport"]]),
        "visa_col_name": str(df.columns[cols["visa"]]),
        "name_col_name": str(df.columns[cols["name"]]) if cols["name"] != -1 else None,
        "nat_col_name": str(df.columns[cols["nationality"]]) if cols["nationality"] != -1 else None,
        "gender_col_name": str(df.columns[cols["gender"]]) if cols["gender"] != -1 else None,
    }


def _load_existing_identifiers():
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT passport, visa FROM visas")
        rows = c.fetchall()
        conn.close()
    passports = {p for p, v in rows if p}
    visas = {v for p, v in rows if v}
    return passports, visas


def process_excel_file(file_path, group_name, chat_id=None):
    preview = preview_excel_file(file_path)
    if not preview["valid"]:
        return False, preview["error"]

    header_row = _find_header_row(file_path)
    df = pd.read_excel(file_path, header=header_row)
    cols = preview["col_idx"]
    p_col = df.columns[cols["passport"]]
    v_col = df.columns[cols["visa"]]
    n_col = df.columns[cols["name"]] if cols["name"] != -1 else None
    nat_col = df.columns[cols["nationality"]] if cols["nationality"] != -1 else None
    g_col = df.columns[cols["gender"]] if cols["gender"] != -1 else None

    existing_passports, existing_visas = _load_existing_identifiers()

    rows_to_insert = []
    skipped_missing = 0
    skipped_dup = 0

    for _, row in df.iterrows():
        passport = _clean_cell(row[p_col])
        visa = _clean_cell(row[v_col])

        if not passport or not visa:
            skipped_missing += 1
            continue

        if passport in existing_passports or visa in existing_visas:
            skipped_dup += 1
            continue

        name = _clean_cell(row[n_col]) if n_col is not None else ""
        name = name or "Mijoz"
        nationality = _clean_cell(row[nat_col]) if nat_col is not None else ""
        gender = _classify_gender(_clean_cell(row[g_col])) if g_col is not None else "Noma'lum"

        rows_to_insert.append((
            str(chat_id) if chat_id else None,
            passport, visa, name, nationality, gender, group_name, 1, 'Kutmoqda'
        ))

        existing_passports.add(passport)
        existing_visas.add(visa)

    if rows_to_insert:
        with db_lock:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.executemany(
                "INSERT INTO visas (chat_id, passport, visa, name, nationality, gender, group_name, is_confident, status) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                rows_to_insert
            )
            conn.commit()
            conn.close()

    added = len(rows_to_insert)
    msg = f"✅ <b>{group_name}</b> guruhiga <b>{added} ta</b> viza qo'shildi."
    notes = []
    if skipped_missing:
        notes.append(f"⚠️ {skipped_missing} ta qator - pasport yoki viza bo'sh bo'lgani uchun o'tkazib yuborildi")
    if skipped_dup:
        notes.append(f"⚠️ {skipped_dup} ta qator - takroriy (bazada yoki faylning o'zida allaqachon bor) bo'lgani uchun o'tkazib yuborildi")
    if notes:
        msg += "\n\n" + "\n".join(notes)

    return True, msg