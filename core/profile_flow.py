# core/profile_flow.py
import time
from utils.adb_commands import adb_keyevent
from core.ui_utils import wait_and_click, wait_for_text, click_by_text, type_text, check_text_exists

# YANGILIK: Barcha davlatlar qisqartmalarini to'liq nomiga o'tkazadigan xalqaro lug'at
COUNTRY_MAP = {
    # Markaziy Osiyo va MDH
    "UZB": "Uzbekistan",
    "TJK": "Tajikistan",
    "KGZ": "Kyrgyzstan",
    "KAZ": "Kazakhstan",
    "TKM": "Turkmenistan",
    "RUS": "Russia",
    "AZE": "Azerbaijan",
    "ARM": "Armenia",
    "GEO": "Georgia",
    "BLR": "Belarus",
    "UKR": "Ukraine",
    "MDA": "Moldova",
    
    # Yaqin Sharq va Osiyo
    "AFG": "Afghanistan",
    "PAK": "Pakistan",
    "IND": "India",
    "BGD": "Bangladesh",
    "LKA": "Sri Lanka",
    "CHN": "China",
    "JPN": "Japan",
    "KOR": "South Korea",
    "IDN": "Indonesia",
    "MYS": "Malaysia",
    "PHL": "Philippines",
    "THA": "Thailand",
    "VNM": "Vietnam",
    "TUR": "Turkey",
    "IRN": "Iran",
    "IRQ": "Iraq",
    "SAU": "Saudi Arabia",
    "ARE": "United Arab Emirates",
    "QAT": "Qatar",
    "KWT": "Kuwait",
    "OMN": "Oman",
    "BHR": "Bahrain",
    "YEM": "Yemen",
    "SYR": "Syria",
    "LBN": "Lebanon",
    "JOR": "Jordan",
    "ISR": "Israel",

    # Yevropa
    "GBR": "United Kingdom",
    "FRA": "France",
    "DEU": "Germany",
    "ITA": "Italy",
    "ESP": "Spain",
    "PRT": "Portugal",
    "NLD": "Netherlands",
    "BEL": "Belgium",
    "CHE": "Switzerland",
    "AUT": "Austria",
    "SWE": "Sweden",
    "NOR": "Norway",
    "DNK": "Denmark",
    "FIN": "Finland",
    "POL": "Poland",
    "CZE": "Czechia",
    "HUN": "Hungary",
    "GRC": "Greece",
    "ROU": "Romania",
    "BGR": "Bulgaria",
    "SRB": "Serbia",
    "HRV": "Croatia",

    # Afrika
    "EGY": "Egypt",
    "MAR": "Morocco",
    "DZA": "Algeria",
    "TUN": "Tunisia",
    "LBY": "Libya",
    "SDN": "Sudan",
    "SOM": "Somalia",
    "NGA": "Nigeria",
    "ZAF": "South Africa",
    "KEN": "Kenya",
    "UGA": "Uganda",
    "ETH": "Ethiopia",
    "TZA": "Tanzania",
    "GHA": "Ghana",
    "SEN": "Senegal",

    # Amerika va boshqalar
    "USA": "United States",
    "CAN": "Canada",
    "MEX": "Mexico",
    "BRA": "Brazil",
    "ARG": "Argentina",
    "COL": "Colombia",
    "CHL": "Chile",
    "PER": "Peru",
    "VEN": "Venezuela",
    "AUS": "Australia",
    "NZL": "New Zealand"
}

def verify_and_complete_profile(device_id, otp_code, nationality, passport, visa_number):
    # YANGILIK: Millatni lug'atdan tekshiramiz
    mapped_nationality = COUNTRY_MAP.get(nationality.strip().upper(), nationality)

    type_text(device_id, otp_code)
    
    if wait_for_text(device_id, "Allow Nusuk", timeout=2):
        click_by_text(device_id, "DON'T ALLOW", quiet=True)
        
    print(f"[{device_id}] Asosiy sahifa kutilmoqda...")
    
    if not wait_and_click(device_id, "Rawdah", timeout=20): return False
    print(f"[{device_id}] Verifikatsiya jarayoni boshlandi...")
    
    if not wait_and_click(device_id, "Complete Profile", timeout=10): return False
    if not wait_and_click(device_id, "International or GCC Visitor", timeout=10): return False
    if not wait_and_click(device_id, "Nationality", timeout=10): return False
    time.sleep(1)
    
    # YANGILIK: Endi 'mapped_nationality' orqali to'liq ism yoziladi
    type_text(device_id, mapped_nationality[:5]) 
    time.sleep(1)
    if not wait_and_click(device_id, mapped_nationality, timeout=5): return False
    if not wait_and_click(device_id, "Confirm Selection", timeout=5): return False
    time.sleep(1)
    
    if not wait_and_click(device_id, "Passport", timeout=5): return False
    type_text(device_id, passport)
    adb_keyevent(device_id, 4) 
    time.sleep(0.5)
    
    if not wait_and_click(device_id, "Visa Number", timeout=5): return False
    type_text(device_id, visa_number)
    adb_keyevent(device_id, 4) 
    time.sleep(1)
    
    if not wait_and_click(device_id, "Verify Your Account", timeout=5): return False
    
    # Natijani kutish (ikkala holatni ham bir vaqtda poylaymiz)
    print(f"[{device_id}] Natija kutilmoqda (Success yoki Already Exists)...")
    start_time = time.time()
    
    while time.time() - start_time < 20:
        # 1. Muvaffaqiyatli ochilganligini tekshirish
        if check_text_exists(device_id, "Information Updated"):
            click_by_text(device_id, "Continue Exploring", quiet=True)
            print(f"[{device_id}] ✅ Akkaunt to'liq ochildi va Verifikatsiyadan o'tdi!")
            return True
            
        # 2. Band qilinganligini tekshirish (Ishonchli bo'lishi uchun 3 xil yozuvdan birini qidiramiz)
        if check_text_exists(device_id, "This ID Already Exists") or \
           check_text_exists(device_id, "linked to another account") or \
           check_text_exists(device_id, "Logout & Recover"):
            
            print(f"[{device_id}] ⚠️ Bu ID/pasport allaqachon boshqa akkauntga bog'langan (Band qilingan).")
            
            # Keyingi amallarga (masalan, O'zlashtirish motoriga) xalaqit bermasligi uchun pop-upni yopib qo'yamiz
            click_by_text(device_id, "Close", quiet=True) 
            return "ALREADY_EXISTS"
            
        # Har 1 soniyada ekranni yangilab tekshiradi
        time.sleep(1) 
        
    print(f"[{device_id}] ⚠️ Natija noaniq — 'Information Updated' ham, 'ID Already Exists' ham chiqmadi.")
    return False