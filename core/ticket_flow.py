# core/ticket_flow.py
import pyautogui
import pygetwindow as gw
import os
import time
from PIL import Image
from core.ui_utils import wait_and_click, check_text_exists, click_by_text
from utils.adb_commands import adb_keyevent

def capture_and_create_pdf(device_id, output_filename="chipta.pdf"):
    print(f"[{device_id}] 🎫 Chiptani ochish jarayoni boshlandi...")

    # 1. Asosiy ekranda chiptani topib bosish
    if not wait_and_click(device_id, "Reservation confirmed.", timeout=15):
        print(f"[{device_id}] ❌ Asosiy ekranda chipta topilmadi!")
        return False

    time.sleep(3)

    # 2. Reklama/Baholash oynasini tekshirish va yopish
    if check_text_exists(device_id, "Rate Your Experience"):
        print(f"[{device_id}] ⚠️ Baholash oynasi chiqdi, yopilmoqda...")
        click_by_text(device_id, "Remind me later", quiet=True)
        time.sleep(2)

    # 3. QR kod oynasi to'liq ochilganini tasdiqlash
    if not check_text_exists(device_id, "Cancel booking"):
        print(f"[{device_id}] ❌ QR kod sahifasi tasdiqlanmadi!")
        adb_keyevent(device_id, 4) 
        return False

    print(f"[{device_id}] ✅ QR kod ochiq! Emulyator ekrandan qidirilmoqda...")
    time.sleep(1)

    # ==========================================
    # 4. MULTI-EMULATOR UCHUN AQLLI SKRINSHOT
    # ==========================================
    try:
        # device_id (masalan: emulator-5556) dan oyna nomini hisoblab topish
        window_title = "LDPlayer"
        try:
            port = int(device_id.split('-')[1])
            index = (port - 5554) // 2
            if index > 0:
                window_title = f"LDPlayer-{index}"
        except Exception:
            pass # Agar xato bo'lsa, standart LDPlayer qolaveradi

        print(f"[{device_id}] 🔍 Windows'dan '{window_title}' oynasi axtarilmoqda...")

        # Ochiq derazalarni topish va ANIQ ismiga qarab saralash
        all_windows = gw.getWindowsWithTitle(window_title)
        exact_windows = [w for w in all_windows if w.title == window_title]

        if not exact_windows:
            print(f"[{device_id}] ❌ Ekranda '{window_title}' nomli oyna topilmadi!")
            adb_keyevent(device_id, 4)
            return False
            
        win = exact_windows[0]
        
        # Oynani barcha papkalar ostidan eng oldinga chiqarish
        try: 
            if not win.isActive:
                win.activate()
        except: 
            pass
        time.sleep(0.5)

        # Emulyatorning hozirgi qayerda turganini aniqlash (koordinatalar)
        x, y, w, h = win.left, win.top, win.width, win.height
        print(f"[{device_id}] 📍 Oyna topildi: X:{x}, Y:{y}, O'lchami: {w}x{h}")

        # Faqatgina o'sha emulyator turgan ramkani rasmga olish
        img = pyautogui.screenshot(region=(x, y, w, h))
        temp_img_name = f"temp_qr_{device_id}.png"
        img.save(temp_img_name)
            
        print(f"[{device_id}] 📸 Skrinshot olindi, PDF ga o'girilmoqda...")
        
        # Rasmni PDF ga o'tkazish
        image = Image.open(temp_img_name)
        if image.mode == 'RGBA':
            image = image.convert('RGB')
            
        image.save(output_filename, "PDF", resolution=100.0)
        
        if os.path.exists(temp_img_name):
            os.remove(temp_img_name)
            
        print(f"[{device_id}] 📄 PDF tayyor: {output_filename}")
        
        adb_keyevent(device_id, 4) # Orqaga qaytib, chiptani yopish
        time.sleep(2)
        return True
        
    except Exception as e:
        print(f"[{device_id}] ❌ Skrinshot yaratishda xatolik: {e}")
        adb_keyevent(device_id, 4)
        return False