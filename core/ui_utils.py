# core/ui_utils.py
import subprocess
import re
import xml.etree.ElementTree as ET
import os
import time
from data.config import ADB_PATH

# ARABCHA HARFLARNI LOTINGA O'GIRISH LUG'ATI
ARABIC_TO_LATIN = {
    'ا': 'A', 'أ': 'A', 'إ': 'E', 'آ': 'A', 'ب': 'B', 'ت': 'T', 'ث': 'TH',
    'ج': 'J', 'ح': 'H', 'خ': 'KH', 'د': 'D', 'ذ': 'DH', 'ر': 'R', 'ز': 'Z',
    'س': 'S', 'ش': 'SH', 'ص': 'S', 'ض': 'D', 'ط': 'T', 'ظ': 'Z', 'ع': 'A',
    'غ': 'GH', 'ف': 'F', 'ق': 'Q', 'ك': 'K', 'ل': 'L', 'م': 'M', 'ن': 'N',
    'ه': 'H', 'و': 'W', 'ي': 'Y', 'ى': 'A', 'ة': 'H', 'ئ': 'E', 'ؤ': 'O',
    ' ': ' '
}

def transliterate_arabic(text):
    if not text: return ""
    result = []
    for char in str(text):
        if char in ARABIC_TO_LATIN:
            result.append(ARABIC_TO_LATIN[char])
        elif ord(char) < 128:
            result.append(char)
    return "".join(result).strip()

def get_xml_path(device_id):
    return f"view_{device_id}.xml"

def _dump_ui_fallback(device_id, xml_path):
    try:
        if os.path.exists(xml_path): os.remove(xml_path)
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "uiautomator", "dump", "/sdcard/window_dump.xml"], capture_output=True, timeout=15)
        subprocess.run([ADB_PATH, "-s", device_id, "pull", "/sdcard/window_dump.xml", xml_path], capture_output=True, timeout=15)
        return os.path.exists(xml_path)
    except Exception:
        return False

def dump_ui(device_id):
    xml_path = get_xml_path(device_id)
    try:
        cmd = [ADB_PATH, "-s", device_id, "exec-out", "uiautomator dump /sdcard/window_dump.xml >/dev/null 2>&1; cat /sdcard/window_dump.xml"]
        result = subprocess.run(cmd, capture_output=True, timeout=8)
        if result.stdout and b"<hierarchy" in result.stdout:
            with open(xml_path, "wb") as f:
                f.write(result.stdout)
            return True
    except Exception:
        pass
    return _dump_ui_fallback(device_id, xml_path)

def find_node_coords(device_id, text_to_find):
    xml_path = get_xml_path(device_id)
    if not os.path.exists(xml_path): return None
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        exact_matches, best_match = [], None
        for node in root.iter('node'):
            node_text = str(node.get('text') or "").strip()
            node_desc = str(node.get('content-desc') or "").strip()
            if text_to_find == node_text or text_to_find == node_desc:
                exact_matches.append(node)
            elif text_to_find in node_text or text_to_find in node_desc:
                best_match = node
        target_node = exact_matches[-1] if exact_matches else best_match
        if target_node is not None:
            bounds = target_node.get('bounds')
            if bounds:
                coords = bounds.replace('][', ',').replace('[', '').replace(']', '').split(',')
                left, top, right, bottom = map(int, coords)
                return ((left + right) // 2, (top + bottom) // 2)
        return None
    except Exception:
        return None

def _dump_all_texts(device_id):
    xml_path = get_xml_path(device_id)
    if not os.path.exists(xml_path):
        return []
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        texts = []
        for node in root.iter('node'):
            t = str(node.get('text') or "").strip()
            d = str(node.get('content-desc') or "").strip()
            if t: texts.append(t)
            if d and d != t: texts.append(d)
        return texts
    except Exception:
        return []

def _extract_nusuk_id_from_texts(all_texts):
    for t in all_texts:
        m = re.search(r'Nusuk\s*ID\s*[:\-]?\s*(\d{6,})', t, re.IGNORECASE)
        if m:
            return m.group(1)
    for i, t in enumerate(all_texts):
        if re.search(r'Nusuk\s*ID', t, re.IGNORECASE) and i + 1 < len(all_texts):
            candidate = all_texts[i + 1].strip()
            if re.fullmatch(r'\d{6,}', candidate):
                return candidate
    return None

def click_by_text(device_id, text_to_find, quiet=False):
    if not dump_ui(device_id): return False
    coords = find_node_coords(device_id, text_to_find)
    if coords:
        cx, cy = coords
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe", str(cx), str(cy), str(cx), str(cy), "150"], capture_output=True, timeout=10)
        if not quiet: print(f"✅ [{device_id}] '{text_to_find}' bosildi")
        time.sleep(1)
        return True
    if not quiet: print(f"⚠️ [{device_id}] Ekranda '{text_to_find}' topilmadi.")
    return False

def wait_and_click(device_id, text_to_find, timeout=30):
    start_time = time.time()
    while time.time() - start_time < timeout:
        if click_by_text(device_id, text_to_find, quiet=True): return True
        time.sleep(0.3)
    print(f"❌ [{device_id}] '{text_to_find}' {timeout}s ichida chiqmadi!")
    return False

def check_text_exists(device_id, text_to_find):
    dump_ui(device_id)
    return find_node_coords(device_id, text_to_find) is not None

def wait_for_text(device_id, text_to_find, timeout=30):
    start_time = time.time()
    while time.time() - start_time < timeout:
        if check_text_exists(device_id, text_to_find): return True
        time.sleep(0.3)
    return False

def escape_adb_text(text):
    safe_text = str(text).replace("'", "\\'").replace(" ", "%s") 
    for char in ['&', '<', '>', '|', ';', '*', '\\', '~', '"', '(', ')', '+', '$']:
        safe_text = safe_text.replace(char, f"\\{char}")
    return safe_text

def format_name(full_name):
    if not full_name: return ""
    name_clean = transliterate_arabic(full_name)
    name_clean = name_clean.replace("'", "").replace("-", " ").strip()
    if len(name_clean) > 14: name_clean = name_clean[:14].strip()
    return name_clean if name_clean else "Ahmad"

def type_text(device_id, text):
    try:
        safe_text = escape_adb_text(text)
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "text", safe_text], capture_output=True, timeout=10)
        print(f"✍️ [{device_id}] Yozildi: {text}")
        return True
    except Exception as e:
        print(f"[{device_id}] ❌ Yozishda xatolik: {e}")
        return False

def tap_bottom_right(device_id):
    try:
        res = subprocess.run([ADB_PATH, "-s", device_id, "shell", "wm", "size"], capture_output=True, text=True, timeout=5)
        w, h = map(int, res.stdout.strip().split(":")[-1].strip().split("x"))
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(int(w * 0.85)), str(int(h * 0.92))], capture_output=True, timeout=5)
    except:
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", "610", "1170"], capture_output=True, timeout=5)

def blind_tap_ratio(device_id, x_ratio, y_ratio):
    try:
        res = subprocess.run([ADB_PATH, "-s", device_id, "shell", "wm", "size"], capture_output=True, text=True, timeout=5)
        w, h = map(int, res.stdout.strip().split(":")[-1].strip().split("x"))
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(int(w * x_ratio)), str(int(h * y_ratio))], capture_output=True, timeout=5)
        return True
    except Exception:
        return False

def disable_animations(device_id):
    for setting in ["window_animation_scale", "transition_animation_scale", "animator_duration_scale"]:
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "settings", "put", "global", setting, "0"])

def extract_profile_data(device_id):
    print(f"[{device_id}] 🔍 Profil ma'lumotlari (Jinsi, Nusuk ID) o'qilmoqda...")

    # ==============================================================
    # 0. YANGILANGAN XAVFSIZLIK QATLAMI (Xatolikka sabab bo'lgan "Rawdah" so'zi olib tashlandi)
    # ==============================================================
    time.sleep(2) 
    dump_ui(device_id)
    texts = _dump_all_texts(device_id)
    text_str = " ".join(texts)
    
    # Faqat noto'g'ri sahifalarning o'zida uchraydigan maxsus yozuvlarni qidiramiz
    if "A Step Toward" in text_str or "Support Center" in text_str or "Who would you like to book for" in text_str:
        print(f"[{device_id}] ⚠️ Xato sahifa aniqlandi. Asosiy oynaga qaytilmoqda...")
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "keyevent", "4"]) 
        time.sleep(3) 
    # ==============================================================

    # 1. Profil (yumaloq) tugmasi - "Cards & Permits" sahifasiga olib boradi
    blind_tap_ratio(device_id, 0.9, 0.08)
    time.sleep(2.5)

    # 2. Nusuk ID shu sahifaning yuqori qismida ko'rinadi.
    dump_ui(device_id)
    nusuk_id = _extract_nusuk_id_from_texts(_dump_all_texts(device_id))
    if nusuk_id:
        print(f"[{device_id}] 🆔 Nusuk ID topildi: {nusuk_id}")
    else:
        print(f"[{device_id}] ⚠️ Nusuk ID topilmadi.")

    # 3. Pastga suramiz - "Personal Information" havolasini ko'rish uchun
    w, h = 1080, 1920
    try:
        res = subprocess.run([ADB_PATH, "-s", device_id, "shell", "wm", "size"], capture_output=True, text=True, timeout=5)
        w, h = map(int, res.stdout.strip().split(":")[-1].strip().split("x"))
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe", str(int(w/2)), str(int(h*0.8)), str(int(w/2)), str(int(h*0.3)), "300"])
    except Exception:
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe", "500", "1500", "500", "500", "300"])
    time.sleep(1.5)

    # 4. Personal Information tugmasi
    gender = "Noma'lum"
    if not wait_and_click(device_id, "Personal Information", timeout=5):
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "keyevent", "4"])
        return gender, nusuk_id

    time.sleep(2.5)  

    for attempt in range(2):
        dump_ui(device_id)
        if check_text_exists(device_id, "Female"):
            gender = "Ayol"
            break
        elif check_text_exists(device_id, "Male"):
            gender = "Erkak"
            break
        time.sleep(1)

    if gender == "Noma'lum":
        seen_texts = _dump_all_texts(device_id)
        print(f"[{device_id}] ⚠️ 'Female'/'Male' topilmadi. Ekranda ko'ringan matnlar: {seen_texts}")

    print(f"[{device_id}] 👤 Jinsi: {gender}")

    # 5. Ortga (Dashboardgacha) qaytish
    subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "keyevent", "4"])
    time.sleep(1)
    subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "keyevent", "4"])
    time.sleep(1)

    return gender, nusuk_id