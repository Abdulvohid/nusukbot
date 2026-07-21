# core/auth_flow.py
import time
import subprocess
from data.config import ADB_PATH
from utils.adb_commands import force_stop_app, start_app, get_installed_package, clear_app_data
from core.ui_utils import (
    dump_ui, find_node_coords, check_text_exists, tap_bottom_right,
    blind_tap_ratio, wait_and_click, disable_animations
)

def launch_and_reach_register(device_id):
    disable_animations(device_id)
    print(f"[{device_id}] Nusuk ilovasi tozalanib, butunlay yangitdan ochilmoqda...")
    
    PACKAGES = ["com.moh.nusukapp", "com.sejel.eatamarna", "com.sejel.nusuk", "sa.gov.haj.nusuk"]
    
    for pkg in PACKAGES:
        force_stop_app(device_id, pkg)
        clear_app_data(device_id, pkg)
        
        permissions = [
            "android.permission.POST_NOTIFICATIONS",
            "android.permission.ACCESS_FINE_LOCATION",
            "android.permission.ACCESS_COARSE_LOCATION"
        ]
        for perm in permissions:
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "grant", pkg, perm], capture_output=True)
            
    time.sleep(1)      
    
    real_pkg = get_installed_package(device_id, PACKAGES)
    packages_to_try = [real_pkg] if real_pkg else PACKAGES
    
    started = False
    for pkg in packages_to_try:
        if start_app(device_id, pkg):
            print(f"[{device_id}] ✅ {pkg} muvaffaqiyatli ochildi.")
            started = True
            break
            
    if not started:
        print(f"[{device_id}] ⚠️ Tizim o'ziga xos oyna ochdi, davom etyapmiz...")
    
    time.sleep(0.4)
    
    print(f"[{device_id}] ⚡️ Boshlang'ich oynalar 'Snayper' usulida o'tkazilmoqda...")
    
    # YANGILIK: Aqlli Tormoz (Radar) tizimi
    for _ in range(8):
        # Ekranda maqsadli yozuvlardan biri chiqsa, snayperni darhol to'xtatamiz
        if check_text_exists(device_id, "Register New Account") or check_text_exists(device_id, "Log In to Continue"):
            print(f"[{device_id}] 🛑 Asosiy oyna keldi! Snayper to'xtatildi.")
            break
            
        tap_bottom_right(device_id) # Faqat 'Skip/Next' uchun o'ng burchak bosiladi
        time.sleep(0.5)

    if not wait_and_click(device_id, "Register New Account", timeout=15):
        return False
    time.sleep(0.4)
    return True