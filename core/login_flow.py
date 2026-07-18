# core/login_flow.py
import time
import subprocess
from data.config import ADB_PATH
from utils.adb_commands import force_stop_app, start_app, clear_app_data, adb_keyevent
from utils.email_utils import wait_for_otp
from core.ui_utils import (
    wait_and_click, type_text, click_by_text, disable_animations, 
    tap_bottom_right, blind_tap_ratio, check_text_exists, wait_for_text
)

def login_to_nusuk(device_id, email, password):
    """Mavjud akkauntga pochta va parol orqali kiradi va Hujumga tayyor turadi"""
    print(f"[{device_id}] 🔐 Akkauntga kirish jarayoni boshlandi...")
    disable_animations(device_id)
    
    pkg = "com.moh.nusukapp"
    
    force_stop_app(device_id, pkg)
    clear_app_data(device_id, pkg)
    
    permissions = [
        "android.permission.POST_NOTIFICATIONS",
        "android.permission.ACCESS_FINE_LOCATION",
        "android.permission.ACCESS_COARSE_LOCATION"
    ]
    for perm in permissions:
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "grant", pkg, perm], capture_output=True)
    
    start_app(device_id, pkg)
    
    print(f"[{device_id}] ⚡️ Boshlang'ich oynalar 'Snayper' usulida o'tkazilmoqda...")
    time.sleep(2)
    
    for _ in range(6):
        tap_bottom_right(device_id)
        blind_tap_ratio(device_id, 0.5, 0.895)
        time.sleep(0.4)

    if not wait_and_click(device_id, "Login with Email", timeout=10):
        if wait_and_click(device_id, "Login Or Register", timeout=5):
            wait_and_click(device_id, "Login with Email", timeout=5)
        else:
            print(f"[{device_id}] ❌ Login tugmasi topilmadi.")
            return False

    if not wait_and_click(device_id, "Email Address", timeout=10): return False
    type_text(device_id, email)
    adb_keyevent(device_id, 4)
    time.sleep(0.5)
    
    if not wait_and_click(device_id, "Password", timeout=5): return False
    type_text(device_id, password)
    adb_keyevent(device_id, 4)
    time.sleep(1)
    
    if not click_by_text(device_id, "Login"): return False
    
    print(f"[{device_id}] 📧 OTP kod kutilmoqda (Yangi qurilma bo'lgani uchun)...")
    
    otp = wait_for_otp(email, timeout=90)
    
    if otp:
        print(f"[{device_id}] 🎯 OTP keldi: {otp}, odamdek kiritilmoqda...")
        
        # 1. Fokusni aniq ushlash uchun birinchi katakka yaqin joyga ko'r-ko'rona bir marta bosamiz
        blind_tap_ratio(device_id, 0.2, 0.35) 
        time.sleep(0.5)
        
        # 2. Kodni butunligicha emas, bittadan harf qilib yozamiz
        for digit in str(otp):
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "text", digit])
            time.sleep(0.25)
            
        time.sleep(1.5)
        # 3. Tugmaning to'liq nomiga bosamiz
        click_by_text(device_id, "Verify Your Email", quiet=True) 
    else:
        print(f"[{device_id}] ❌ OTP kod kelmadi, login bekor qilindi.")
        return False

    if wait_for_text(device_id, "Allow Nusuk", timeout=3):
        click_by_text(device_id, "DON'T ALLOW", quiet=True)

    print(f"[{device_id}] Asosiy sahifa yuklanishi kutilmoqda...")
    if wait_for_text(device_id, "Rawdah", timeout=20) or wait_for_text(device_id, "Umrah", timeout=2):
        print(f"[{device_id}] ✅ Akkauntga muvaffaqiyatli kirildi! Hujumga tayyor.")
        return True
        
    print(f"[{device_id}] ❌ Asosiy sahifa yuklanmadi.")
    return False