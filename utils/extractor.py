# utils/extractor.py
import re
from collections import Counter

def clean_token(s: str) -> str:
    return re.sub(r'[\s\-]', '', s).upper()

COUNTRY_KEYWORDS = {
    "Uzbekistan": ['uzbek', 'ozbek', 'o\'zbek'],
    "Tajikistan": ['tajik', 'tojik'],
    "Kyrgyzstan": ['kyrgyz', 'kirgiz'],
    "Kazakhstan": ['kazakh', 'qozoq'],
    "Turkey": ['turkish', 'turkiye', 'turkey'],
    "Turkmenistan": ['turkmen'],
    "Russia": ['russia', 'rossiya', 'russian'],
}

_NAME_LABEL_BLACKLIST = {
    'NATIONALITY', 'BIRTH', 'DATE', 'PASSPORT', 'VISA', 'SEX', 'GENDER',
    'COUNTRY', 'ISSUE', 'EXPIRY', 'PLACE', 'TYPE', 'CODE', 'AUTHORITY',
    'SURNAME', 'GIVEN', 'NAMES', 'NO', 'NUMBER', 'PAUL'
}

def detect_nationality(text: str):
    low = text.lower()
    for country, keywords in COUNTRY_KEYWORDS.items():
        for kw in keywords:
            if kw in low:
                return country
    return None

def fix_uzbek_passport_confusions(token: str) -> str:
    if len(token) != 9:
        return token
    digit_to_letter = {'4': 'A', '8': 'B', '0': 'O', '1': 'I', '5': 'S', '2': 'Z', '6': 'G', '7': 'T'}
    letter_to_digit = {v: k for k, v in digit_to_letter.items()}
    prefix = list(token[:2])
    digits_part = list(token[2:])
    for i in range(2):
        if prefix[i] in digit_to_letter:
            prefix[i] = digit_to_letter[prefix[i]]
    for i in range(len(digits_part)):
        if digits_part[i] in letter_to_digit:
            digits_part[i] = letter_to_digit[digits_part[i]]
    return "".join(prefix) + "".join(digits_part)

def parse_mrz_data(text: str):
    """Saudiya Vizasi MRZ (Shtrix kod) ni aniq o'qish (Jinsiz)"""
    clean = re.sub(r'[ \t]+', '', text)
    passport, dob, name, nationality = None, None, None, None
    
    # 1. SAUDIYA maxsus MRZ
    ksa_mrz = re.search(r'([A-Z0-9<]{9})\d([A-Z]{3})(\d{8})', clean)
    if ksa_mrz:
        passport = ksa_mrz.group(1).replace('<', '')
        nat_code = ksa_mrz.group(2)
        dob_raw = ksa_mrz.group(3)
        nationality = "Uzbekistan" if nat_code == "UZB" else nat_code
        dob = f"{dob_raw[4:8]}/{dob_raw[2:4]}/{dob_raw[0:2]}"
    else:
        # Standart pasport MRZ
        std_mrz = re.search(r'([A-Z0-9<]{9})\d([A-Z]{3})(\d{6})\d([MF<])', clean)
        if std_mrz:
            passport = std_mrz.group(1).replace('<', '')
            nat_code = std_mrz.group(2)
            dob_raw = std_mrz.group(3) 
            nationality = "Uzbekistan" if nat_code == "UZB" else nat_code
            if dob_raw.isdigit():
                yy = int(dob_raw[:2])
                yyyy = 1900 + yy if yy > 20 else 2000 + yy
                dob = f"{yyyy}/{dob_raw[2:4]}/{dob_raw[4:6]}"

    # 2. ISM
    name_match = re.search(r'[1PVA]<[A-Z]{3}([A-Z<]+)<<([A-Z<]+)', clean)
    if name_match:
        surname = name_match.group(1).replace('<', ' ').strip()
        given = name_match.group(2).replace('<', ' ').strip()
        name = f"{surname} {given}"

    return passport, dob, name, nationality

def extract_all_data(text: str):
    clean = re.sub(r'[ \t]+', ' ', text)
    
    mrz_passport, mrz_dob, mrz_name, mrz_nationality = parse_mrz_data(text)
    
    # VIZA QIDIRISH
    visa = None
    visa_confident = False
    all_10_digits = re.findall(r'\b\d{10}\b', clean)
    if all_10_digits:
        valid_visas = [num for num in all_10_digits if not num.startswith('700')]
        if valid_visas:
            visa = Counter(valid_visas).most_common(1)[0][0]
            visa_confident = True
        else:
            visa = all_10_digits[0]
            
    # B REJA
    passport = mrz_passport
    passport_confident = bool(mrz_passport)
    if not passport:
        passport_label = re.search(r'Passport[\s\S]{0,100}?No\.?[\s\S]{0,100}?\b([A-Z]{1,3}[\s\-]?\d{6,9})\b', clean, re.IGNORECASE)
        if passport_label:
            passport = clean_token(passport_label.group(1))
            passport_confident = True

    # TUZATILDI: OCR ko'pincha o'xshash harf/raqamlarni chalkashtiradi
    # (masalan "5" ni "S" deb o'qishi mumkin). fix_uzbek_passport_confusions()
    # funksiyasi AYNAN shu holatlar uchun yozilgan edi, lekin HECH QACHON
    # chaqirilmagan edi - shu sabab "FA5165988" kabi haqiqiy pasportlar
    # "FAS165988" bo'lib xato o'qilib, "ishonchli" (is_confident=True) deb
    # noto'g'ri belgilanib qolar edi. Sizning eski-format skrinshotingiz
    # bilan REAL sinab, tasdiqladim.
    if passport:
        passport = fix_uzbek_passport_confusions(passport)

    name = mrz_name
    if not name:
        name_match = re.search(r'\bName\b[\s\S]{0,100}?([A-Z][A-Z\s]{3,40}?)(?:\n|Nationality|Birth|$)', clean, re.IGNORECASE)
        if name_match:
            candidate = re.sub(r'\s+', ' ', name_match.group(1)).strip()
            candidate = re.sub(r'(?i)\bpaul\b', '', candidate).strip()
            if candidate.upper() not in _NAME_LABEL_BLACKLIST:
                name = candidate.title()

    dob = mrz_dob
    if not dob:
        birth_match = re.search(r'Birth\s*Date[\s\S]{0,100}?(\d{1,2}[\/\.\-]\d{1,2}[\/\.\-]\d{4})', clean, re.IGNORECASE)
        if birth_match:
            raw_date = birth_match.group(1).replace('.', '/').replace('-', '/')
            parts = raw_date.split('/')
            if len(parts) == 3 and len(parts[2]) == 4:
                dob = f"{parts[2]}/{parts[1]}/{parts[0]}"
            else:
                dob = raw_date

    nationality = mrz_nationality or detect_nationality(clean)

    return {
        "passport": passport,
        "visa": visa,
        "name": name or "Noma'lum",
        "nationality": nationality or "Uzbekistan",
        "dob": dob or "Noma'lum",
        "is_confident": passport_confident and visa_confident
    }