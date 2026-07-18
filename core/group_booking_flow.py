# core/group_booking_flow.py
import time
import re
import subprocess
import xml.etree.ElementTree as ET
from data.config import ADB_PATH
from utils.adb_commands import adb_keyevent

# booking_flow.py dan faqat yordamchi mantiqlarni olamiz
from core.booking_flow import (
    _normalize_tab_label, _PRAYER_TABS_NORMALIZED, _parse_bounds, _center,
    _slot_status, _screen_size, _swipe_down, _scroll_to_top,
    _find_date_node, _dump_and_parse, _find_confirm_button_center, _tap_confirm_slots,
    TIME_SLOT_RE, CONFIRM_SLOTS_RATIO
)
from core.ui_utils import (
    wait_and_click, click_by_text, dump_ui, _dump_all_texts,
    check_text_exists, blind_tap_ratio, get_xml_path
)


def _navigate_to_companion_list(device_id):
    """Rawdah -> jins tanlash -> hamrohlar ro'yxati sahifasiga o'tadi
    (1-3-rasmlar asosida). DIQQAT: bu bosqichda jinsi ahamiyatsiz (hali
    bron qilmayapmiz, faqat hamroh qo'shyapmiz/tasdiqlayapmiz) - shu
    sabab ekranda qaysi biri ("Males"/"Females") ko'rinsa, o'shani
    bosamiz."""
    time.sleep(1)
    if not wait_and_click(device_id, "Rawdah", timeout=15):
        print(f"[{device_id}] ❌ 'Rawdah' topilmadi.")
        return False
    time.sleep(2)
    if not (wait_and_click(device_id, "Males", timeout=3) or wait_and_click(device_id, "Females", timeout=8)):
        print(f"[{device_id}] ❌ Jins tanlash ekrani topilmadi.")
        return False
    time.sleep(2)
    return True


# =====================================================================
# HAMROH QO'SHISH VA TASDIQLASH
# =====================================================================
def send_friend_request(device_id, nusuk_id):
    """Nusuk ID orqali hamrohga taklif yuboradi (1-6-rasmlar asosida)."""
    print(f"[{device_id}] ➕ Nusuk ID '{nusuk_id}' ga taklif yuborilmoqda...")

    if not _navigate_to_companion_list(device_id):
        return False

    # 3-rasm: "Add Friend +" tugmasi (companion-list sahifasi ustida)
    if not wait_and_click(device_id, "Add Friend", timeout=10):
        print(f"[{device_id}] ❌ 'Add Friend (+)' tugmasi topilmadi.")
        adb_keyevent(device_id, 4)
        adb_keyevent(device_id, 4)
        return False
    time.sleep(1.5)

    # 4-rasm: Nusuk ID kiritish maydoni
    if not wait_and_click(device_id, "Nusuk ID", timeout=5):
        print(f"[{device_id}] ❌ Nusuk ID kiritish maydoni topilmadi.")
        adb_keyevent(device_id, 4)
        adb_keyevent(device_id, 4)
        adb_keyevent(device_id, 4)
        return False

    subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "text", str(nusuk_id)])
    adb_keyevent(device_id, 4)  # klaviaturani yopish
    time.sleep(1.5)

    # 5-rasm: kiritilgan ID topilgach, pastdagi "Add Friend" (yuborish)
    # tugmasi faollashadi
    if not wait_and_click(device_id, "Add Friend", timeout=5):
        print(f"[{device_id}] ❌ Yuborish tugmasi bosilmadi - "
              f"Nusuk ID topilmagan yoki noto'g'ri bo'lishi mumkin.")
        adb_keyevent(device_id, 4)
        adb_keyevent(device_id, 4)
        adb_keyevent(device_id, 4)
        return False
    time.sleep(2)

    # 6-rasm: "Invitation sent" xabari - MUVAFFAQIYATNI TEKSHIRISH
    success = check_text_exists(device_id, "Invitation sent")
    if success:
        print(f"[{device_id}] ✅ Taklif yuborildi: {nusuk_id}")
    else:
        print(f"[{device_id}] ⚠️ 'Invitation sent' xabari chiqmadi - "
              f"taklif yuborilmagan bo'lishi mumkin.")

    # Dashboard'ga qaytish (Add Friend ekrani -> companion-list -> jins
    # tanlash -> dashboard = 3 marta Orqaga)
    for _ in range(3):
        adb_keyevent(device_id, 4)
        time.sleep(0.8)

    return success


def accept_friend_requests(device_id):
    """Hamroh profiliga kirib, do'stlik so'rovlarini tasdiqlaydi.

    MUHIM: BU FUNKSIYA HAR BIR HAMROHNING O'Z AKKAUNTIDA (o'z emulyatorida
    - login_to_nusuk orqali o'sha hamrohning email/parolisi bilan kirilgach)
    chaqirilishi kerak - taklif yuborgan bosh (leader) akkauntda EMAS."""
    print(f"[{device_id}] 🤝 Do'stlik so'rovi tekshirilmoqda...")

    blind_tap_ratio(device_id, 0.9, 0.08)  # Profil ikonkasi (7-rasm)
    time.sleep(2)

    if check_text_exists(device_id, "Friend request"):
        blind_tap_ratio(device_id, 0.75, 0.25)  # Qabul (✓) tugmasi (8-rasm)
        time.sleep(1.5)

        if check_text_exists(device_id, "Friend request"):
            print(f"[{device_id}] ⚠️ Bosildi, lekin so'rov hali ham ko'rinmoqda - "
                  f"ehtimol tugma noto'g'ri joyga bosilgan.")
            adb_keyevent(device_id, 4)
            time.sleep(1)
            return False
        else:
            print(f"[{device_id}] ✅ So'rov qabul qilindi!")
            adb_keyevent(device_id, 4)
            time.sleep(1)
            return True
    else:
        print(f"[{device_id}] ℹ️ Tasdiqlanmagan so'rov topilmadi.")
        adb_keyevent(device_id, 4)
        time.sleep(1)
        return None


def _select_group_members(device_id, target_count):
    """Companion-list sahifasida (hamrohlar tasdiqlangandan keyin)
    TARGET_COUNT (odatda 4) kishi tanlanguncha, hali TANLANMAGAN 'Friend'
    qatorlarini birma-bir bosadi (1-2-rasmlar asosida)."""
    xml_path = get_xml_path(device_id)
    tried_rows = set()

    def _read_count():
        dump_ui(device_id)
        try:
            root = ET.parse(xml_path).getroot()
        except Exception:
            return None, None
        for node in root.iter('node'):
            text = str(node.get('text') or node.get('content-desc') or "")
            m = re.search(r'(\d+)\s+of\s+(\d+)', text)
            if m:
                return int(m.group(1)), root
        return None, None

    selected_count, root = _read_count()
    if selected_count is None:
        print(f"[{device_id}] ❌ 'X of Y' hisoblagichi topilmadi.")
        return False

    print(f"[{device_id}] 👥 Boshlang'ich holat: {selected_count} of {target_count}")

    size = _screen_size(device_id)
    toggle_x = int(size[0] * 0.85) if size else 420

    max_taps = 8  # xavfsizlik cheklovi
    for attempt in range(max_taps):
        if selected_count >= target_count:
            break

        selected_count, root = _read_count()
        if root is None:
            break

        target_row_y = None
        for node in root.iter('node'):
            if str(node.get('text') or '').strip() != "Friend":
                continue
            fb = _parse_bounds(node.get('bounds'))
            if fb is None:
                continue
            row_y = (fb[1] + fb[3]) // 2
            if any(abs(row_y - ty) < 15 for ty in tried_rows):
                continue
            target_row_y = row_y
            break

        if target_row_y is None:
            print(f"[{device_id}] ⚠️ Yangi (hali sinalmagan) hamroh qatori topilmadi.")
            break

        tried_rows.add(target_row_y)
        subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(toggle_x), str(target_row_y)])
        # TUZATILDI (tezlashtirish): 1.0s -> 0.4s
        time.sleep(0.4)

        new_count, _ = _read_count()
        if new_count and new_count > selected_count:
            selected_count = new_count
            print(f"[{device_id}] ✅ Hamroh tanlandi ({selected_count} of {target_count})")
        else:
            print(f"[{device_id}] ⚠️ Bu qatorni bosish son o'zgartirmadi - keyingisiga urinamiz.")

    if selected_count >= target_count:
        print(f"[{device_id}] 🎉 {target_count} kishi muvaffaqiyatli tanlandi!")
        return True
    else:
        print(f"[{device_id}] ❌ Faqat {selected_count} kishi tanlandi, {target_count} kerak edi.")
        return False


# =====================================================================
# GURUH UCHUN SNAYPER (To'liq Radar bilan)
# =====================================================================
def start_group_sniper(device_id, gender, members_count):
    print(f"[{device_id}] 👥 Guruhli Snayper ishga tushdi ({members_count} kishi)!")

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

    print(f"[{device_id}] 👥 Hamrohlar ro'yxatdan belgilanmoqda...")

    if not _select_group_members(device_id, members_count):
        print(f"[{device_id}] ❌ Hamrohlar to'liq tanlanmadi, bron bekor qilinmoqda.")
        return None

    # "X of Y" tasdiqlangandan keyin, davom etish uchun pastdagi qora
    # tugmani bosamiz (3-rasmdagi "4 of 4 →" bar)
    blind_tap_ratio(device_id, 0.5, 0.9)
    # TUZATILDI (tezlashtirish): 3s -> 1.5s
    time.sleep(1.5)

    print(f"[{device_id}] ⏳ Bo'sh sanalar qidirilmoqda (Guruhli rejim)...")
    
    success = False
    permit_time = "Noma'lum"
    start_time = time.time()

    # RADAR SIKLI (booking_flow.py bilan bir xil, sinalgan mantiq)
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
                    print(f"[{device_id}] 📅 Guruh uchun olingan vaqt: {permit_time}")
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
                                    
                            if not is_valid: continue 

                            status = _slot_status(t_node, slot_root)
                            if status == "open":
                                open_slots.append(t_node)
                            else:
                                closed_count += 1

                        if open_slots:
                            tab_had_open_slot = True

                        if open_slots:
                            c_bounds = _parse_bounds(c_btn.get('bounds')) if c_btn else None

                            for t_node in open_slots:
                                s_center = _center(t_node.get('bounds'))
                                if s_center is None: continue
                                sx, sy = s_center

                                if c_bounds and sy > c_bounds[1] - 10: continue

                                subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(sx), str(sy)])
                                # TUZATILDI (tezlashtirish): 0.6s -> 0.3s
                                time.sleep(0.3)

                                method = _tap_confirm_slots(device_id, xml_path)
                                # Server so'roviga ehtiyot: 1.0s -> 0.6s (boshqalarga
                                # nisbatan kamroq qisqartirildi)
                                time.sleep(0.6)

                                dump_ui(device_id)
                                check_texts = " ".join(_dump_all_texts(device_id))
                                if "Confirm Booking" in check_texts:
                                    print(f"[{device_id}] 🎉 GURUH UCHUN BO'SH SLOT USHLANDI ({tab_name})!")
                                    success = True
                                    date_m = re.search(r'\d{1,2}\s[A-Za-z]+\s\d{4}', check_texts)
                                    time_m = re.search(r'\d{1,2}:\d{2}\s[AP]M', check_texts)
                                    if date_m and time_m:
                                        permit_time = f"{date_m.group()} {time_m.group()}"
                                    break
                                else:
                                    for dismiss_text in ("OK", "Close", "Cancel", "Try Again"):
                                        if check_text_exists(device_id, dismiss_text):
                                            click_by_text(device_id, dismiss_text, quiet=True)
                                            time.sleep(0.4)
                                            break
                                    
                        if success: break
                        if scroll_pass == 0: _swipe_down(device_id)
                            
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

        if success: break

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
                            if arrow_x is None or nx > arrow_x: arrow_x = nx
            except Exception: pass
            
            if arrow_x is None:
                size = _screen_size(device_id)
                arrow_x = int(size[0] * 0.86) if size else 920
            
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(arrow_x), str(dy_center)])
        else:
            blind_tap_ratio(device_id, 0.86, 0.18)
            
        # TUZATILDI (tezlashtirish): 2s -> 0.8s (yangi kun ma'lumoti
        # yuklanishi uchun boshqalarga nisbatan biroz ehtiyotkorroq)
        time.sleep(0.8)

    if not success:
        print(f"[{device_id}] ⚠️ Belgilangan vaqt ichida guruh uchun bo'sh joy topilmadi.")
        return None

    print(f"[{device_id}] ✅ 'Confirm Booking' bosilmoqda...")
    if not wait_and_click(device_id, "Confirm Booking", timeout=5): pass
    time.sleep(5)

    for dismiss in ["Close", "Add to Calendar", "Remind me later"]:
        if check_text_exists(device_id, dismiss):
            click_by_text(device_id, dismiss, quiet=True)
            time.sleep(2)

    blind_tap_ratio(device_id, 0.1, 0.08) 
    time.sleep(1)
    adb_keyevent(device_id, 4) 
    
    return permit_time