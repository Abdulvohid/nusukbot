# core/takeover_flow.py
import time
import subprocess
from data.config import ADB_PATH
from utils.adb_commands import force_stop_app, start_app, clear_app_data, adb_keyevent
from core.ui_utils import (
    wait_and_click, type_text, click_by_text, disable_animations, 
    tap_bottom_right, blind_tap_ratio, check_text_exists
)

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

def prepare_takeover(device_id, passport, visa_number, nationality, new_email, new_password):
    """Eski akkauntni topib, o'zlashtirish bosqichigacha olib boradi"""
    # YANGILIK: Millatni lug'atdan tekshiramiz
    mapped_nationality = COUNTRY_MAP.get(nationality.strip().upper(), nationality)

    disable_animations(device_id)
    print(f"[{device_id}] O'zlashtirish jarayoni boshlandi...")
    
    pkg = "com.moh.nusukapp"
    force_stop_app(device_id, pkg)
    clear_app_data(device_id, pkg)
    
    # Ilovaga ruxsatlar berish
    permissions = [
        "android.permission.POST_NOTIFICATIONS", 
        "android.permission.ACCESS_FINE_LOCATION", 
        "android.permission.ACCESS_COARSE_LOCATION"
    ]
    for perm in permissions:
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "grant", pkg, perm], capture_output=True)
    
    start_app(device_id, pkg)
    
    # TUZATILDI (tezlashtirish): eski kod HAR BIR aylanishda
    # check_text_exists (ADB orqali ekranni qayta o'qish) chaqirardi -
    # bu login_flow.py dagi "Snayper" usuliga nisbatan SEZILARLI sekinroq
    # edi. Endi login_flow.py bilan AYNAN BIR XIL, tekshirmasdan
    # FIKSIRLANGAN 6 marta bosadigan tezkor naqshga almashtirildi.
    print(f"[{device_id}] ⚡️ Boshlang'ich oynalar 'Snayper' usulida o'tkazilmoqda...")
    for _ in range(6):
        tap_bottom_right(device_id)
        blind_tap_ratio(device_id, 0.5, 0.895)
        time.sleep(0.4)

    # Menyu orqali o'zlashtirish bo'limiga kirish
    if not wait_and_click(device_id, "Login with Email", timeout=10): return False
    if not wait_and_click(device_id, "Have an Issue in Login?", timeout=10): return False
    if not wait_and_click(device_id, "Recover your account", timeout=10): return False
    if not wait_and_click(device_id, "GCC Visitor", timeout=15): return False
    
    # Millat tanlash
    time.sleep(1.5) 
    if not wait_and_click(device_id, "Search", timeout=5): 
        click_by_text(device_id, "Nationality", quiet=True)
        time.sleep(1)
        if not wait_and_click(device_id, "Search", timeout=5): return False
    
    # YANGILIK: Endi 'mapped_nationality' orqali to'liq ism yoziladi
    type_text(device_id, mapped_nationality[:5])
    time.sleep(1)
    if not wait_and_click(device_id, mapped_nationality, timeout=10): return False
    if not wait_and_click(device_id, "Confirm Selection", timeout=10): return False
    time.sleep(1)
    
    # Pasport va Viza ma'lumotlarini kiritish
    if not wait_and_click(device_id, "Passport", timeout=10): return False
    type_text(device_id, passport)
    adb_keyevent(device_id, 4) # Klaviaturani yopish
    time.sleep(0.5)
    
    click_by_text(device_id, "Visa Number", quiet=True)
    time.sleep(1)
    if not wait_and_click(device_id, "Visa Number", timeout=5): return False
    type_text(device_id, visa_number)
    adb_keyevent(device_id, 4) # Klaviaturani yopish
    time.sleep(1)
    
    # Verifikatsiya tugmasini bosish
    print(f"[{device_id}] 'Verify Your Account' bosilmoqda...")
    if not wait_and_click(device_id, "Verify Your Account", timeout=10): return False
    
    # Agar klaviatura siljishi sababli tugma bosilmay qolgan bo'lsa, qayta bosadi
    time.sleep(1.5)
    if check_text_exists(device_id, "Verify Your Account"):
        click_by_text(device_id, "Verify Your Account", quiet=True)
        
    print(f"[{device_id}] Akkaunt tekshirilmoqda...")
    
    # --- YANGILIK: Kuchaytirilgan natijani kutish (Parallel poylash) ---
    start_time = time.time()
    email_found = False
    while time.time() - start_time < 20:
        if check_text_exists(device_id, "Email Address") or check_text_exists(device_id, "Адрес электронной почты"):
            email_found = True
            break
            
        # 3 xil so'z bilan xatolik popupini izlaymiz (100% ushlashi uchun)
        if check_text_exists(device_id, "Create a New Account") or check_text_exists(device_id, "No account") or check_text_exists(device_id, "Back to Sign In"):
            print(f"[{device_id}] ⚠️ Akkaunt topilmadi! Bu viza toza ekan.")
            
            # Xatolik oynasini yopamiz
            click_by_text(device_id, "Back to Sign In", quiet=True) 
            time.sleep(1)
            return "NO_ACCOUNT"
            
        time.sleep(1)
        
    if not email_found: return False
    # ------------------------------------------------------------------
    
    # Emailni kiritish
    print(f"[{device_id}] Yangi pochta kiritilmoqda...")
    wait_and_click(device_id, "Email Address", timeout=5) 
    time.sleep(1)
    type_text(device_id, new_email)
    adb_keyevent(device_id, 4) 
    time.sleep(1)
    
    # Parolni kiritish
    print(f"[{device_id}] Parol maydoni kiritilmoqda...")
    if not wait_and_click(device_id, "Password", timeout=5):
        blind_tap_ratio(device_id, 0.5, 0.55)
    
    time.sleep(1)
    type_text(device_id, new_password)
    adb_keyevent(device_id, 4) 
    time.sleep(1)
    
    # So'nggi tasdiqlash
    if not click_by_text(device_id, "Verify Your Email"): 
        blind_tap_ratio(device_id, 0.5, 0.7) 
        
    print(f"[{device_id}] 📧 OTP kod kutilmoqda...")
    return True

def complete_takeover(device_id, otp_code):
    """Kelgan OTP kodni kiritib o'zlashtirishni yakunlaydi"""
    type_text(device_id, otp_code)
    time.sleep(2) 
    
    click_by_text(device_id, "Verify Your Email", quiet=True)
    
    if wait_and_click(device_id, "Continue Exploring", timeout=15): 
        print(f"[{device_id}] ✅ Akkaunt muvaffaqiyatli o'zlashtirildi!")
        return True
        
    return False