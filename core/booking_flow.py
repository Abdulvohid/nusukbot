# core/booking_flow.py
import time
import re
import subprocess
import xml.etree.ElementTree as ET
from data.config import ADB_PATH
from utils.adb_commands import adb_keyevent
from core.ui_utils import (
    wait_and_click, click_by_text, dump_ui, _dump_all_texts,
    check_text_exists, blind_tap_ratio, get_xml_path
)

PRAYER_TABS = ["Midnight", "Fajir", "Dhuhr", "Asr", "Maghrib", "Isha"]
TIME_SLOT_RE = re.compile(r'^\d{1,2}:\d{2}\s*[AaPp][Mm]$')
CONFIRM_SLOTS_RATIO = (0.5, 0.93)

def _normalize_tab_label(text):
    return re.sub(r'\s+', ' ', text.strip()).lower()

_PRAYER_TABS_NORMALIZED = {_normalize_tab_label(t): t for t in PRAYER_TABS}

def _parse_bounds(bounds_str):
    if not bounds_str:
        return None
    try:
        coords = bounds_str.replace('][', ',').replace('[', '').replace(']', '').split(',')
        if len(coords) != 4:
            return None
        return tuple(int(c) for c in coords)
    except (ValueError, AttributeError):
        return None

def _center(bounds_str):
    b = _parse_bounds(bounds_str)
    if b is None:
        return None
    return (b[0] + b[2]) // 2, (b[1] + b[3]) // 2

# =====================================================================
# MUKAMMAL RADAR: Soat atrofidagi har qanday kichik shaklni stiker deb taniydi
# =====================================================================
def _slot_status(time_node, root):
    tb = _parse_bounds(time_node.get('bounds'))
    if not tb: 
        return "open"
    
    tcx, tcy = (tb[0] + tb[2]) // 2, (tb[1] + tb[3]) // 2
    
    for node in root.iter('node'):
        if node is time_node: 
            continue
        
        ib = _parse_bounds(node.get('bounds'))
        if not ib: 
            continue
        
        icx, icy = (ib[0] + ib[2]) // 2, (ib[1] + ib[3]) // 2
        iw, ih = ib[2] - ib[0], ib[3] - ib[1]
        
        # 1. Soat yozuviga yaqinlikni tekshiramiz (X: 250px, Y: 120px radius)
        if abs(icx - tcx) < 250 and abs(icy - tcy) < 120:
            
            cls = str(node.get('class') or '').lower()
            text = str(node.get('text') or '').strip().lower()
            desc = str(node.get('content-desc') or '').strip().lower()
            full_content = text + " " + desc
            
            # Agar bu topilgan detalning o'zi qandaydir matn/soat bo'lsa, uni stiker demaymiz
            if re.search(r'\d', full_content) or 'am' in full_content or 'pm' in full_content:
                continue
                
            # 2. Agar u aniq rasm bo'lsa -> YOPIQ
            if 'image' in cls or 'icon' in cls:
                return "closed"
                
            # 3. Yoki uning o'lchami kichkina bo'lsa (Masalan 150x150 dan kichik shakllar qumsoat hisoblanadi)
            # Katta fon (button background) larni e'tiborga olmaymiz
            if 0 < iw <= 150 and 0 < ih <= 150:
                return "closed"
                
    return "open"

def _screen_size(device_id):
    try:
        res = subprocess.run([ADB_PATH, "-s", device_id, "shell", "wm", "size"], capture_output=True, text=True)
        w, h = map(int, res.stdout.strip().split(":")[-1].strip().split("x"))
        return w, h
    except Exception:
        return None

def _swipe_down(device_id):
    size = _screen_size(device_id)
    if size:
        w, h = size
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe",
                         str(w // 2), str(int(h * 0.7)), str(w // 2), str(int(h * 0.3)), "150"])
    else:
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe", "500", "1400", "500", "500", "150"])
    # TUZATILDI (tezlashtirish): 1.5s -> 0.4s. Bu funksiya HAR BIR bo'sh
    # (band) tab uchun chaqiriladi - ya'ni bitta kunni skanerlashda
    # eng ko'p marta takrorlanadigan, demak ENG KO'P vaqt yeyayotgan
    # joy edi. disable_animations() tizim darajasida yoqilgani uchun,
    # scroll harakati deyarli DARHOL to'xtashi kerak.
    time.sleep(0.4)

def _scroll_to_top(device_id, attempts=3):
    size = _screen_size(device_id)
    for _ in range(attempts):
        if size:
            w, h = size
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe",
                             str(w // 2), str(int(h * 0.25)), str(w // 2), str(int(h * 0.85)), "150"])
        else:
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe", "500", "500", "500", "1600", "150"])
        # TUZATILDI (tezlashtirish): 0.8s -> 0.3s
        time.sleep(0.3)

def _find_date_node(root):
    for node in root.iter('node'):
        full_text = str(node.get('text') or node.get('content-desc') or "").strip()
        if re.search(r'\d{1,2}\s[A-Za-z]+\s\d{4}', full_text):
            return node
    return None

def _dump_and_parse(device_id, xml_path):
    dump_ui(device_id)
    try:
        return ET.parse(xml_path).getroot()
    except Exception:
        return None

def _find_confirm_button_center(device_id, xml_path):
    root = _dump_and_parse(device_id, xml_path)
    if root is None: return None
    for node in root.iter('node'):
        text = str(node.get('text') or node.get('content-desc') or "").strip().lower()
        if "confirm" in text and "slot" in text:
            c = _center(node.get('bounds'))
            if c: return c
    return None

def _tap_confirm_slots(device_id, xml_path):
    center = _find_confirm_button_center(device_id, xml_path)
    if center:
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(center[0]), str(center[1])])
        return "matn"
    blind_tap_ratio(device_id, *CONFIRM_SLOTS_RATIO)
    return "nisbat(blind)"

def start_sniper(device_id, gender):
    print(f"[{device_id}] 🎯 Snayper ishga tushdi! Jinsi: {gender}")

    time.sleep(1)
    if not wait_and_click(device_id, "Rawdah", timeout=15):
        print(f"[{device_id}] ❌ Asosiy sahifada 'Rawdah' topilmadi!")
        return None

    time.sleep(1)
    if gender == "Ayol":
        if not wait_and_click(device_id, "Females", timeout=10): return None
    else:
        if not wait_and_click(device_id, "Males", timeout=10): return None

    time.sleep(1)
    print(f"[{device_id}] 👥 Shaxs tanlanib davom etilmoqda...")
    blind_tap_ratio(device_id, 0.5, 0.9) 
    time.sleep(1.5)

    print(f"[{device_id}] ⏳ Bo'sh sanalar qidirilmoqda (Pulemyot rejimi)...")
    success = False
    permit_time = "Noma'lum"
    start_time = time.time()

    while time.time() - start_time < 3600: 
        checked_tabs = set()
        date_node = None
        
        for swipe_attempt in range(3):
            xml_path = get_xml_path(device_id)
            dump_ui(device_id)
            
            try:
                tree = ET.parse(xml_path)
                root = tree.getroot()
            except Exception:
                time.sleep(1)
                continue

            visible_tabs = []
            
            for node in root.iter('node'):
                full_text = str(node.get('text') or node.get('content-desc') or "").strip()
                if re.search(r'\d{1,2}\s[A-Za-z]+\s\d{4}', full_text):
                    date_node = node
                norm = _normalize_tab_label(full_text)
                if norm in _PRAYER_TABS_NORMALIZED:
                    p_tab = _PRAYER_TABS_NORMALIZED[norm]
                    if p_tab not in checked_tabs:
                        visible_tabs.append((p_tab, node))

            text_str = " ".join([str(n.get('text') or n.get('content-desc') or "") for n in root.iter('node')])
            if "Confirm Booking" in text_str:
                success = True
                date_match = re.search(r'\d{1,2}\s[A-Za-z]+\s\d{4}', text_str)
                time_match = re.search(r'\d{1,2}:\d{2}\s[AP]M', text_str)
                if date_match and time_match:
                    permit_time = f"{date_match.group()} {time_match.group()}"
                    print(f"[{device_id}] 📅 Olingan vaqt: {permit_time}")
                break

            for tab_name, tab_node in visible_tabs:
                center = _center(tab_node.get('bounds'))
                if center:
                    tx, ty = center
                    subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(tx), str(ty)])
                    checked_tabs.add(tab_name)
                    # TUZATILDI (tezlashtirish): 0.8s -> 0.3s
                    time.sleep(0.3)
                    
                    tab_had_any_slot = False
                    tab_had_open_slot = False

                    for scroll_pass in range(2):
                        dump_ui(device_id)
                        slot_root = None
                        for _retry in range(3):
                            try:
                                slot_tree = ET.parse(xml_path)
                                slot_root = slot_tree.getroot()
                                break
                            except Exception:
                                time.sleep(0.3)
                                dump_ui(device_id)
                        if slot_root is None:
                            if scroll_pass == 0:
                                _swipe_down(device_id)
                            continue

                        time_nodes = []
                        c_btn = None
                        men_y = None
                        women_y = None
                        
                        for snode in slot_root.iter('node'):
                            stext = str(snode.get('text') or snode.get('content-desc') or "").strip()
                            if TIME_SLOT_RE.match(stext):
                                time_nodes.append(snode)
                            if "confirm" in stext.lower() and "slot" in stext.lower():
                                c_btn = snode
                                
                            if "الرجال" in stext:
                                c = _center(snode.get('bounds'))
                                if c: men_y = c[1]
                            if "النساء" in stext:
                                c = _center(snode.get('bounds'))
                                if c: women_y = c[1]

                        if time_nodes:
                            tab_had_any_slot = True

                        open_slots = []
                        closed_count = 0
                        
                        for t_node in time_nodes:
                            center = _center(t_node.get('bounds'))
                            if center is None: continue
                            sy = center[1]
                            
                            is_valid = True
                            if gender == "Ayol":
                                if women_y is not None:
                                    if sy < women_y: is_valid = False 
                                elif men_y is not None:
                                    is_valid = False 
                                elif scroll_pass == 1:
                                    is_valid = False 
                            else: 
                                if women_y is not None:
                                    if sy > women_y: is_valid = False 
                                if men_y is None and women_y is None and scroll_pass == 1:
                                    is_valid = False 
                                    
                            if not is_valid:
                                continue 

                            # BARCHA KICHIK OBYEKTLARNI TEKSHIRUVCHI RADAR
                            status = _slot_status(t_node, slot_root)
                            if status == "open":
                                open_slots.append(t_node)
                            else:
                                closed_count += 1

                        if open_slots:
                            tab_had_open_slot = True

                        if time_nodes:
                            print(f"[{device_id}] 🔎 DIAGNOSTIKA ('{tab_name}', pass={scroll_pass}): Jinsga mos {len(open_slots)} ta ochiq, {closed_count} ta yopiq topildi.")

                        if open_slots:
                            c_bounds = _parse_bounds(c_btn.get('bounds')) if c_btn else None

                            for t_node in open_slots:
                                s_center = _center(t_node.get('bounds'))
                                if s_center is None: continue
                                sx, sy = s_center

                                if c_bounds and sy > c_bounds[1] - 10:
                                    continue

                                subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(sx), str(sy)])
                                # TUZATILDI (tezlashtirish): 0.6s -> 0.3s
                                time.sleep(0.3)

                                method = _tap_confirm_slots(device_id, xml_path)
                                # DIQQAT: bu kutish ATAYLAB unchalik qisqartirilmadi
                                # (1.0s -> 0.6s, boshqalarga nisbatan ehtiyotkorroq) -
                                # chunki "Confirm Slots" bosilgach, Nusuk SERVERGA
                                # so'rov yuborishi kerak (sof lokal UI emas) - juda
                                # tez o'qib olsak, hali server javob bermagan holatni
                                # "band" deb noto'g'ri xulosa chiqarib qo'yishimiz mumkin.
                                time.sleep(0.6)

                                dump_ui(device_id)
                                check_texts = " ".join(_dump_all_texts(device_id))
                                if "Confirm Booking" in check_texts:
                                    print(f"[{device_id}] 🎉 BO'SH SLOT USHLANDI ({tab_name}, usul={method})!")
                                    success = True
                                    date_m = re.search(r'\d{1,2}\s[A-Za-z]+\s\d{4}', check_texts)
                                    time_m = re.search(r'\d{1,2}:\d{2}\s[AP]M', check_texts)
                                    if date_m and time_m:
                                        permit_time = f"{date_m.group()} {time_m.group()}"
                                        print(f"[{device_id}] 📅 Olingan vaqt: {permit_time}")
                                    break
                                else:
                                    print(f"[{device_id}] ⚠️ '{tab_name}': slot band bo'lib qoldi yoki tugma bosilmadi (usul={method}), keyingisiga o'tilmoqda...")
                                    for dismiss_text in ("OK", "Close", "Cancel", "Try Again"):
                                        if check_text_exists(device_id, dismiss_text):
                                            click_by_text(device_id, dismiss_text, quiet=True)
                                            time.sleep(0.4)
                                            break
                                    
                        if success: break
                        
                        if scroll_pass == 0:
                            _swipe_down(device_id)

                    if tab_had_any_slot and not tab_had_open_slot and not success:
                        print(f"[{device_id}] ℹ️ '{tab_name}': barcha vaqtlar band (yopiq).")
                            
                if success: break 
            if success: break 
            
            if not success:
                _scroll_to_top(device_id)
                fresh_root = _dump_and_parse(device_id, xml_path)
                if fresh_root is not None:
                    fresh_date = _find_date_node(fresh_root)
                    if fresh_date is not None:
                        date_node = fresh_date
                        root = fresh_root

                if date_node is not None:
                    d_bounds = _parse_bounds(date_node.get('bounds'))
                    if d_bounds:
                        tabs_y = d_bounds[3] + 100
                        size = _screen_size(device_id)
                        if size:
                            w, _h = size
                            subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "swipe", str(int(w*0.8)), str(tabs_y), str(int(w*0.2)), str(tabs_y), "150"])
                            # TUZATILDI (tezlashtirish): 1.5s -> 0.4s
                            time.sleep(0.4)

        if success:
            break

        print(f"[{device_id}] ➡️ Kunning barcha qismlari yopiq. Keyingi kunga o'tilmoqda...")

        _scroll_to_top(device_id)
        fresh_root = _dump_and_parse(device_id, xml_path)
        if fresh_root is not None:
            fresh_date = _find_date_node(fresh_root)
            if fresh_date is not None:
                date_node = fresh_date
                root = fresh_root

        if date_node:
            d_bounds = _parse_bounds(date_node.get('bounds'))
            if d_bounds is None:
                blind_tap_ratio(device_id, 0.86, 0.18)
                time.sleep(1)
                continue
            dx_center = (d_bounds[0] + d_bounds[2]) // 2
            dy_center = (d_bounds[1] + d_bounds[3]) // 2
            
            arrow_x = None
            try:
                for n in root.iter('node'):
                    c = _parse_bounds(n.get('bounds'))
                    if c:
                        nx = (c[0] + c[2]) // 2
                        ny = (c[1] + c[3]) // 2
                        if abs(ny - dy_center) < 60 and nx > dx_center + 100:
                            if arrow_x is None or nx > arrow_x:
                                arrow_x = nx
            except Exception:
                pass
            
            if arrow_x is None:
                size = _screen_size(device_id)
                arrow_x = int(size[0] * 0.86) if size else 920
            
            print(f"[{device_id}] 🎯 Strelka bosilmoqda: X={arrow_x}, Y={dy_center}")
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(arrow_x), str(dy_center)])
        else:
            blind_tap_ratio(device_id, 0.86, 0.18)
            
        # TUZATILDI (tezlashtirish): 2s -> 0.8s. Boshqalarga nisbatan bir oz
        # ehtiyotkorroq qoldirildi, chunki bu YANGI KUNNING butun ma'lumotini
        # (barcha tablar/slotlar) qayta yuklashi kerak - sof kichik UI
        # o'zgarish emas.
        time.sleep(0.8)

    if not success:
        print(f"[{device_id}] ⚠️ Belgilangan vaqt ichida bo'sh joy topilmadi.")
        return None

    print(f"[{device_id}] ✅ 'Confirm Booking' bosilmoqda...")
    if not wait_and_click(device_id, "Confirm Booking", timeout=5):
        print(f"[{device_id}] ⚠️ 'Confirm Booking' tugmasi topilmadi — bron yakunlanmagan bo'lishi mumkin!")
    time.sleep(5)

    if check_text_exists(device_id, "Close"):
        click_by_text(device_id, "Close", quiet=True)
        time.sleep(2)
    elif check_text_exists(device_id, "Add to Calendar"):
        click_by_text(device_id, "Add to Calendar", quiet=True)
        time.sleep(2)

    if check_text_exists(device_id, "Rate Your Experience"):
        click_by_text(device_id, "Remind me later", quiet=True)
        time.sleep(2)

    blind_tap_ratio(device_id, 0.1, 0.08) 
    time.sleep(1)
    
    adb_keyevent(device_id, 4) 
    
    return permit_time