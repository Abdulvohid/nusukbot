# utils/excel_handler.py
import re
import sqlite3
import pandas as pd

from utils.database import DB_PATH, db_lock

# Hajj/Umrah bilan bog'liq eng ko'p uchraydigan davlatlarning arabcha
# nomlarini Nusuk kutgan inglizcha shaklga o'giruvchi lug'at. Agar bu yerda
# topilmasa, qiymat O'ZGARTIRILMASDAN qaytariladi (masalan allaqachon
# inglizcha bo'lsa, yoki lug'atda yo'q davlat bo'lsa).
ARABIC_COUNTRY_MAP = {
    "اليمن": "Yemen", "يمن": "Yemen",
    "أوزبكستان": "Uzbekistan", "اوزبكستان": "Uzbekistan",
    "دولة اليمن": "Yemen",  # <--- Sizning Exceldagi yangi so'z qo'shildi
    "طاجيكستان": "Tajikistan",
    "قيرغيزستان": "Kyrgyzstan", "قرغيزستان": "Kyrgyzstan",
    "كازاخستان": "Kazakhstan",
    "تركمانستان": "Turkmenistan",
    "روسيا": "Russia",
    "تركيا": "Turkey",
    "مصر": "Egypt",
    "السعودية": "Saudi Arabia", "المملكة العربية السعودية": "Saudi Arabia",
    "باكستان": "Pakistan",
    "الهند": "India",
    "بنغلاديش": "Bangladesh",
    "اندونيسيا": "Indonesia", "إندونيسيا": "Indonesia",
    "ماليزيا": "Malaysia",
    "الأردن": "Jordan", "الاردن": "Jordan",
    "سوريا": "Syria",
    "العراق": "Iraq",
    "السودان": "Sudan",
    "المغرب": "Morocco",
    "الجزائر": "Algeria",
    "تونس": "Tunisia",
    "ليبيا": "Libya",
    "فلسطين": "Palestine",
    "لبنان": "Lebanon",
    "أفغانستان": "Afghanistan", "افغانستان": "Afghanistan",
}


def _normalize_arabic_nationality(value: str) -> str:
    """Arabcha davlat nomini (agar lug'atda bo'lsa) Nusuk kutgan inglizcha
    shaklga o'giradi. TUZATILDI: shirkatlardan olingan Excel'larda millat
    ko'pincha arabcha yoziladi (masalan "اليمن") - lekin Nusuk ilovasining
    millat qidiruv ro'yxati inglizcha ko'rsatadi, shu sabab arabcha matn
    hech qachon topilmay, "5s ichida chiqmadi" xatosi bilan ro'yxatdan
    o'tish to'xtab qolardi."""
    cleaned = (value or "").strip()
    return ARABIC_COUNTRY_MAP.get(cleaned, value)


_ARABIC_CHAR_RE = re.compile(r'[\u0600-\u06FF]')

def _contains_arabic(text: str) -> bool:
    """Matnda arabcha harf bor-yo'qligini tekshiradi (Unicode oralig'i orqali)."""
    return bool(_ARABIC_CHAR_RE.search(text or ""))


def _normalize(text) -> str:
    return str(text).strip().lower()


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
        "fallback_positive": ["دولة"],
    },
    "gender": {
        "positive": ["نوع", "jinsi", "gender", "jins", "sex", "пол"],
        "negative": [],
    },
}


def _find_column(columns_normalized, positive, negative, fallback_positive=None):
    for idx, col in enumerate(columns_normalized):
        if any(p in col for p in positive) and not any(n in col for n in negative):
            return idx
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
        nationality_raw = _clean_cell(row[nat_col]) if nat_col is not None else ""
        nationality = _normalize_arabic_nationality(nationality_raw)
        gender = _classify_gender(_clean_cell(row[g_col])) if g_col is not None else "Noma'lum"

        # TUZATILDI: agar ISM arabcha yozilgan bo'lsa (lotin transliteratsiyasi
        # berilmagan bo'lsa), buni AVTOMATIK ro'yxatdan o'tish oqimiga
        # yubormaymiz - chunki bot pasportdagi RASMIY lotin yozuvini
        # TAXMIN qila olmaydi (masalan "محمد" -> Mohammed/Muhammad/Mohamed,
        # qaysi biri pasportda ekanini bilib bo'lmaydi). Noto'g'ri taxmin
        # qilinsa, akkaunt NOTO'G'RI ism bilan ochilib, real ziyoratchiga
        # muammo tug'diradi - shu sabab bunday yozuvlar alohida "Lotin
        # ismi kerak" holatida kutib turadi, avtomatik claim qilinmaydi,
        # siz to'g'ri lotin ismini qo'lda kiritgach davom etadi.
        needs_latin_name = _contains_arabic(name)

        # YANGI TUZATISH: millat ham xuddi shu sabab bilan tekshiriladi.
        # ARABIC_COUNTRY_MAP faqat ~24 ta eng ko'p uchraydigan davlatni
        # qamrab oladi - agar Excel'dagi arabcha millat shu lug'atda
        # bo'lmasa (masalan boshqa yozilish shakli), _normalize_arabic_
        # nationality uni O'ZGARTIRMASDAN qaytaradi va arabcha matn
        # bazaga shunday tushib qoladi. Bot esa keyinchalik shu matnni
        # Nusuk ilovasiga ADB orqali yozishga urinadi - bu deyarli hech
        # qachon ishlamaydi (arabcha Unicode "input text" orqali to'g'ri
        # yuborilmaydi) va "5s ichida chiqmadi" xatosi bilan process
        # to'xtab qoladi. Shu sabab bunday yozuvlar ham avtomatik claim'ga
        # yuborilmasdan, alohida holatda kutib turadi.
        needs_nationality_fix = _contains_arabic(nationality)

        if needs_latin_name:
            initial_status = 'Lotin ismi kerak'
        elif needs_nationality_fix:
            initial_status = 'Millat tarjimasi kerak'
        else:
            initial_status = 'Kutmoqda'

        rows_to_insert.append((
            str(chat_id) if chat_id else None,
            passport, visa, name, nationality, gender, group_name, 1, initial_status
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
    needs_latin_count = sum(1 for r in rows_to_insert if r[8] == 'Lotin ismi kerak')
    needs_nat_count = sum(1 for r in rows_to_insert if r[8] == 'Millat tarjimasi kerak')
    msg = f"✅ <b>{group_name}</b> guruhiga <b>{added} ta</b> viza qo'shildi."
    notes = []
    if skipped_missing:
        notes.append(f"⚠️ {skipped_missing} ta qator - pasport yoki viza bo'sh bo'lgani uchun o'tkazib yuborildi")
    if skipped_dup:
        notes.append(f"⚠️ {skipped_dup} ta qator - takroriy (bazada yoki faylning o'zida allaqachon bor) bo'lgani uchun o'tkazib yuborildi")
    if needs_latin_count:
        notes.append(
            f"🔤 <b>{needs_latin_count} ta</b> yozuvda ism arabcha yozilgan - "
            f"bular avtomatik ro'yxatdan o'tishga QATNASHMAYDI ('Lotin ismi kerak' "
            f"holatida kutadi), toki ularga pasportdagi rasmiy lotin ismini qo'lda kiritmaguningizcha."
        )
    if needs_nat_count:
        notes.append(
            f"🌍 <b>{needs_nat_count} ta</b> yozuvda millat arabcha yozilgan va lug'atda topilmadi - "
            f"bular ham avtomatik ro'yxatdan o'tishga QATNASHMAYDI ('Millat tarjimasi kerak' "
            f"holatida kutadi), toki millatni qo'lda ingliz tilida (masalan \"Yemen\") kiritmaguningizcha."
        )
    if notes:
        msg += "\n\n" + "\n".join(notes)

    return True, msg