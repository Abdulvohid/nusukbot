# core/ticket_flow.py
import os
import time
import subprocess
from PIL import Image
from core.ui_utils import wait_and_click, check_text_exists, click_by_text
from utils.adb_commands import adb_keyevent
from data.config import ADB_PATH # ADB_PATH ni configdan olamiz

def capture_and_create_pdf(device_id, output_filename="chipta.pdf"):
    print(f"[{device_id}] 🎫 Chiptani ochish jarayoni boshlandi...")

    # 1. Asosiy ekranda chiptani topib bosish
    if not wait_and_click(device_id, "Reservation confirmed.", timeout=15):
        print(f"[{device_id}] ❌ Asosiy ekranda chipta topilmadi!")
        return False

    time.sleep(3)

    # 2. QR kod oynasi to'liq ochilganini tasdiqlash
    if not check_text_exists(device_id, "Cancel booking"):
        print(f"[{device_id}] ❌ QR kod sahifasi tasdiqlanmadi!")
        adb_keyevent(device_id, 4) 
        return False

    print(f"[{device_id}] ✅ QR kod ochiq! ADB orqali rasm olindi...")
    time.sleep(1)

    # ==========================================
    # 4. ADB ORQALI "PRO" SKRINSHOT (QORA EKRAN BO'LMAYDI)
    # ==========================================
    try:
        temp_img_name = f"temp_qr_{device_id}.png"
        
        # 1. Emulyator ichida screenshot olish
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "screencap", "-p", "/sdcard/temp_qr.png"], check=True)
        # 2. Rasmni kompyuterga tortib olish
        subprocess.run([ADB_PATH, "-s", device_id, "pull", "/sdcard/temp_qr.png", temp_img_name], check=True)
        
        print(f"[{device_id}] 📸 Skrinshot olindi, PDF ga o'girilmoqda...")
        
        # Rasmni PDF ga o'tkazish
        image = Image.open(temp_img_name)
        if image.mode == 'RGBA':
            image = image.convert('RGB')
            
        image.save(output_filename, "PDF", resolution=100.0)
        
        if os.path.exists(temp_img_name):
            os.remove(temp_img_name)
            
        print(f"[{device_id}] 📄 PDF tayyor: {output_filename}")
        
        adb_keyevent(device_id, 4) # Orqaga qaytish
        return True
        
    except Exception as e:
        print(f"[{device_id}] ❌ Skrinshot yaratishda xatolik: {e}")
        return False