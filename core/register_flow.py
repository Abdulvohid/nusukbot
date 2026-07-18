# core/register_flow.py
import time
from utils.adb_commands import adb_keyevent
from core.ui_utils import wait_and_click, type_text, click_by_text, format_name

def fill_registration_form(device_id, full_name, email, password):
    if not wait_and_click(device_id, "Full Name", timeout=10): return False
    type_text(device_id, format_name(full_name))
    adb_keyevent(device_id, 4)  
    time.sleep(1)
    
    if not click_by_text(device_id, "Email Address"): return False
    type_text(device_id, email)
    adb_keyevent(device_id, 4)
    time.sleep(1)
    
    if not click_by_text(device_id, "Password"): return False
    type_text(device_id, password)
    adb_keyevent(device_id, 4)
    time.sleep(1.5)
    
    if not click_by_text(device_id, "Create Your Account"): return False
    
    print(f"[{device_id}] Ma'lumotlar yuborildi, OTP kutilmoqda...")
    return True