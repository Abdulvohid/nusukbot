# bot/admin.py
import os
import logging
import threading
import sqlite3
import time
import subprocess

from core.ui_utils import extract_profile_data, check_text_exists, dump_ui
from telebot.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from core.booking_flow import start_sniper
from core.ticket_flow import capture_and_create_pdf

# Guruhli bron funksiyalari
from core.group_booking_flow import start_group_sniper, send_friend_request, accept_friend_requests

from bot.common import (
    bot, bot_state, safe_send_message, safe_reply_to, get_main_menu, safe_edit_message_text, active_upload_groups
)
from utils.email_utils import generate_email, wait_for_otp, clear_inbox
from utils.adb_commands import get_connected_devices
from core.app_actions import run_nusuk_registration, handle_post_registration
from core.takeover_flow import prepare_takeover, complete_takeover
from core.login_flow import login_to_nusuk
from utils.database import build_global_excel_report, build_group_excel_report, get_groups_summary, DB_PATH, db_lock, normalize_firma_name, clear_group_data
from data.config import ADB_PATH

# YANGLIK: Arabcha millatni inglizchaga o'giruvchi funksiya chaqirildi
from utils.excel_handler import _normalize_arabic_nationality

ADMIN_IDS = [1228701120] 

# ==========================================
# EMULYATORLARNI NAZORAT QILISH (QULF TIZIMI)
# ==========================================
busy_emulators = set()
emulator_lock = threading.Lock()

def get_free_emulator():
    with emulator_lock:
        devices = get_connected_devices()
        for d in devices:
            if d not in busy_emulators:
                busy_emulators.add(d)
                return d
    return None

def release_emulator(device_id):
    with emulator_lock:
        if device_id in busy_emulators:
            busy_emulators.remove(device_id)

def set_visa_status(visa_id, new_status, email=None, password=None, gender=None, nusuk_id=None):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        query = "UPDATE visas SET status=?"
        params = [new_status]
        
        if email:
            query += ", email=?"
            params.append(email)
        if password:
            query += ", password=?"
            params.append(password)
        if gender:
            query += ", gender=?"
            params.append(gender)
        if nusuk_id:
            query += ", nusuk_id=?"
            params.append(nusuk_id)
            
        query += " WHERE id=?"
        params.append(visa_id)
        
        c.execute(query, tuple(params))
        conn.commit()
        conn.close()

def claim_next_visa(group_name, from_status):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT id, name, passport, nationality, visa, email, password, gender, nusuk_id FROM visas WHERE status=? AND group_name=? LIMIT 1", (from_status, group_name))
        row = c.fetchone()
        if row:
            c.execute("UPDATE visas SET status='Jarayonda' WHERE id=?", (row[0],))
            conn.commit()
        conn.close()
    return row

def claim_group_visas(group_name, from_status, limit=4):
    with db_lock:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        c.execute("SELECT gender FROM visas WHERE status=? AND group_name=? LIMIT 1", (from_status, group_name))
        first_row = c.fetchone()
        if not first_row:
            conn.close()
            return []
            
        target_gender = first_row[0]
        
        c.execute("""
            SELECT id, name, passport, nationality, visa, email, password, gender, nusuk_id 
            FROM visas 
            WHERE status=? AND group_name=? AND gender=? 
            LIMIT ?
        """, (from_status, group_name, target_gender, limit))
        
        rows = c.fetchall()
        if rows:
            ids = [str(r[0]) for r in rows]
            placeholders = ",".join("?" * len(ids))
            c.execute(f"UPDATE visas SET status='Jarayonda' WHERE id IN ({placeholders})", tuple(ids))
            conn.commit()
        conn.close()
    return rows

def is_already_booked(device_id):
    dump_ui(device_id)
    if check_text_exists(device_id, "Visit Rawdah") or check_text_exists(device_id, "Awaiting Confirmation") or check_text_exists(device_id, "Upcoming"):
        return True
    return False

# ==========================================
# SALOMLASHUV 
# ==========================================
@bot.message_handler(commands=['start'])
def send_welcome(message):
    safe_send_message(
        message.chat.id,
        "🤖 <b>Assalomu alaykum! Men Zamzam Nusuk Bot (Boshqaruv Markazi) man!</b>\n\n"
        "Men orqali siz yuzlab vizalarni avtomatik tarzda Nusuk tizimidan ro'yxatdan o'tkazishingiz, "
        "band bo'lganlarini o'zlashtirishingiz va chiroyli hisobotlar olishingiz mumkin.\n\n"
        "👇 <i>Ishni boshlash uchun pastdagi menyulardan birini tanlang:</i>",
        parse_mode="HTML",
        reply_markup=get_main_menu()
    )

@bot.message_handler(content_types=['text'])
def handle_text(message):
    user_id = message.from_user.id
    text = message.text

    admin_commands = [
        "📥 Viza Qo'shish", "🔍 Viza Tekshirish (Saralash)", "✉️ Akkaunt Ochish", "♻️ Akkaunt O'zlashtirish",
        "🕋 Bron Qilish", "❌ Bronni Bekor Qilish", "🎫 QR Kodlarni Olish", "📋 Guruhlar Ro'yxati",
        "⚙️ Emulyatorlar Holati", "📊 Umumiy Baza", "👥 Menejerlar", "🛑 Jarayonni To'xtatish",
        "🔄 Qotib qolganlarni tiklash", "🗑 Guruhni O'chirish"
    ]

    if text in admin_commands and user_id not in ADMIN_IDS:
        safe_reply_to(message, "❌ Kechirasiz, bu funksiyaga faqat Adminlarda huquq bor.")
        return

    if text == "📥 Viza Qo'shish":
        with db_lock:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("SELECT DISTINCT group_name FROM visas WHERE group_name != 'Kiritilmagan' LIMIT 10")
            groups = [row[0] for row in c.fetchall()]
            conn.close()
            
        markup = InlineKeyboardMarkup(row_width=2)
        for g in groups: 
            markup.add(InlineKeyboardButton(g, callback_data=f"addvisa|{g}"[:64]))
        
        msg = safe_reply_to(message, "✍️ <b>Qaysi guruhga viza qo'shamiz?</b>\n\nQuyidagi mavjud guruhni bosing yoki <b>yangi nom yozib yuboring</b>:", parse_mode="HTML", reply_markup=markup)
        
        def set_upload_group(m):
            if not m.text:
                safe_send_message(m.chat.id, "❌ Iltimos, yangi guruh nomini yozuv orqali yuboring!", reply_markup=get_main_menu())
                return
            if m.text in admin_commands: 
                handle_text(m)
                return
            group_name = normalize_firma_name(m.text)
            active_upload_groups[m.chat.id] = group_name
            safe_reply_to(m, f"✅ <b>Guruh tayyor: {group_name}</b>\n\n📁 Endi shu guruhga tegishli <b>PDF, Rasm</b> yoki <b>Excel</b> tashlang!", parse_mode="HTML", reply_markup=get_main_menu())
            
        bot.register_next_step_handler(msg, set_upload_group)
        return

    elif text == "✉️ Akkaunt Ochish":
        with db_lock:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("SELECT group_name, COUNT(*) FROM visas WHERE status='Kutmoqda' GROUP BY group_name")
            group_counts = c.fetchall()
            conn.close()

        msg_text = "✉️ <b>Qaysi guruhni ochishni boshlaymiz?</b>\n\n"
        markup = None
        
        if group_counts:
            markup = InlineKeyboardMarkup(row_width=1)
            for g_name, count in group_counts:
                markup.add(InlineKeyboardButton(f"▪️ {g_name} — {count} ta kutmoqda", callback_data=f"reg|{g_name}"[:64]))
            msg_text += "\n<i>Tugmalardan birini tanlang (yoki navbatsiz ochish uchun shu yerga PDF/Rasm tashlang):</i>"
        else:
            msg_text += "<i>Hozircha bazada toza guruhlar yo'q.</i>\n\n<i>Navbatsiz ochish uchun shu yerga PDF/Rasm tashlang.</i>"

        msg = safe_reply_to(message, msg_text, parse_mode="HTML", reply_markup=markup)

        def vip_register_motor(m):
            if m.content_type in ['document', 'photo']:
                tezkor_group = f"Tezkor_Ochish_{m.chat.id}_{int(time.time())}"
                if m.content_type == 'document' and m.document.file_name.lower().endswith('.xlsx'):
                    safe_reply_to(m, "⚠️ <b>Excel fayl yukladingiz!</b>\nUni tasdiqlagach, 'Akkaunt Ochish' orqali guruhni qo'lda tanlang.", parse_mode="HTML", reply_markup=get_main_menu())
                    from bot.file_processor import handle_files
                    active_upload_groups[m.chat.id] = tezkor_group
                    handle_files(m)
                    return

                from bot.file_processor import handle_files
                active_upload_groups[m.chat.id] = tezkor_group
                safe_reply_to(m, "⚡️ <b>Tezkor (VIP) qabul!</b>\nFayl qabul qilinmoqda... 5 soniyadan so'ng motor avtomatik ishga tushadi!", parse_mode="HTML", reply_markup=get_main_menu())
                handle_files(m)
                
                def delayed_start():
                    time.sleep(5)
                    device_id = get_free_emulator()
                    if not device_id:
                        safe_send_message(m.chat.id, f"❌ Barcha emulyatorlar band! Tizim bo'shagach '{tezkor_group}' guruhini qo'lda oching.", parse_mode="HTML")
                        return
                    safe_send_message(m.chat.id, f"🚀 <b>{tezkor_group}</b> guruhi uchun VIP jarayon <b>{device_id}</b> da boshlandi!", parse_mode="HTML")
                    bot_state["is_running"] = True
                    auto_register_worker(m.chat.id, tezkor_group, device_id)
                    
                threading.Thread(target=delayed_start).start()
            elif m.text:
                handle_text(m)

        bot.register_next_step_handler(msg, vip_register_motor)

    elif text == "♻️ Akkaunt O'zlashtirish":
        with db_lock:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("SELECT group_name, COUNT(*) FROM visas WHERE status='Band qilingan' GROUP BY group_name")
            group_counts = c.fetchall()
            conn.close()

        msg_text = "♻️ <b>Qaysi guruhni o'zlashtiramiz?</b>\n\n"
        markup = None
        
        if group_counts:
            markup = InlineKeyboardMarkup(row_width=1)
            for g_name, count in group_counts:
                markup.add(InlineKeyboardButton(f"▪️ {g_name} — {count} ta band", callback_data=f"take|{g_name}"[:64]))
            msg_text += "\n<i>Tugmalardan birini tanlang (yoki navbatsiz o'zlashtirish uchun PDF/Rasm tashlang):</i>"
        else:
            msg_text += "<i>Hozircha bazada band vizalar yo'q.</i>\n\n<i>Navbatsiz o'zlashtirish uchun PDF/Rasm tashlang.</i>"

        msg = safe_reply_to(message, msg_text, parse_mode="HTML", reply_markup=markup)

        def vip_takeover_motor(m):
            if m.content_type in ['document', 'photo']:
                tezkor_group = f"Tezkor_Ozlashtirish_{m.chat.id}_{int(time.time())}"
                if m.content_type == 'document' and m.document.file_name.lower().endswith('.xlsx'):
                    safe_reply_to(m, "⚠️ <b>Excel fayl yukladingiz!</b>\nTasdiqlagach, guruhni qo'lda tanlang.", parse_mode="HTML", reply_markup=get_main_menu())
                    from bot.file_processor import handle_files
                    active_upload_groups[m.chat.id] = tezkor_group
                    handle_files(m)
                    return

                from bot.file_processor import handle_files
                active_upload_groups[m.chat.id] = tezkor_group
                safe_reply_to(m, "⚡️ <b>Tezkor (VIP) O'zlashtirish!</b>\nFayl qabul qilinmoqda... 5 soniyadan so'ng motor avtomatik ishga tushadi!", parse_mode="HTML", reply_markup=get_main_menu())
                handle_files(m)
                
                def delayed_takeover():
                    time.sleep(5)
                    with db_lock:
                        conn = sqlite3.connect(DB_PATH)
                        c = conn.cursor()
                        c.execute("UPDATE visas SET status='Band qilingan' WHERE group_name=? AND status='Kutmoqda'", (tezkor_group,))
                        conn.commit()
                        conn.close()
                        
                    device_id = get_free_emulator()
                    if not device_id:
                        safe_send_message(m.chat.id, f"❌ Barcha emulyatorlar band! Tizim bo'shagach '{tezkor_group}' guruhini qo'lda o'zlashtiring.", parse_mode="HTML")
                        return
                    safe_send_message(m.chat.id, f"♻️ <b>{tezkor_group}</b> guruhi uchun VIP jarayon <b>{device_id}</b> da boshlandi!", parse_mode="HTML")
                    bot_state["is_running"] = True
                    auto_takeover_worker(m.chat.id, tezkor_group, device_id)
                    
                threading.Thread(target=delayed_takeover).start()
            elif m.text:
                handle_text(m)

        bot.register_next_step_handler(msg, vip_takeover_motor)

    elif text == "🕋 Bron Qilish":
        with db_lock:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("SELECT group_name, COUNT(*) FROM visas WHERE status='Akkaunt ochildi' GROUP BY group_name")
            group_counts = c.fetchall()
            conn.close()

        msg_text = "🕋 <b>Bron qilish rejimini tanlang:</b>\n\n"
        markup = None
        
        if group_counts:
            markup = InlineKeyboardMarkup(row_width=1)
            for g_name, count in group_counts:
                markup.add(
                    InlineKeyboardButton(f"👤 Yakka: {g_name} ({count})", callback_data=f"book|{g_name}"[:64]),
                    InlineKeyboardButton(f"👥 Guruh (4ta): {g_name}", callback_data=f"bookgrp|{g_name}"[:64])
                )
        else:
            msg_text += "<i>Hozircha bazada ochilgan akkauntlar yo'q. (Agar jarayonda qotib qolgan vizalar bo'lsa, 'Qotib qolganlarni tiklash' tugmasini bosing).</i>\n"

        safe_reply_to(message, msg_text, parse_mode="HTML", reply_markup=markup)

    elif text == "📋 Guruhlar Ro'yxati":
        groups = get_groups_summary()
        if not groups:
            safe_reply_to(message, "<i>Bazada hali hech qanday guruh yo'q.</i>", parse_mode="HTML")
            return
        lines = ["📋 <b>Bazadagi guruhlar:</b>\n"]
        markup = InlineKeyboardMarkup(row_width=1)
        for g_name in sorted(groups.keys()):
            stats = dict(groups[g_name])
            total = stats.pop("total")
            breakdown = ", ".join(f"{k}: {v}" for k, v in sorted(stats.items()))
            lines.append(f"▪️ <b>{g_name}</b> — jami {total} ta ({breakdown})")
            markup.add(InlineKeyboardButton(f"📥 {g_name} (Excel)", callback_data=f"excel|{g_name}"[:64]))
        safe_reply_to(message, "\n".join(lines), parse_mode="HTML", reply_markup=markup)

    elif text == "🗑 Guruhni O'chirish":
        groups = get_groups_summary()
        if not groups:
            safe_reply_to(message, "<i>Bazada guruhlar yo'q.</i>", parse_mode="HTML")
            return
        markup = InlineKeyboardMarkup(row_width=1)
        for g_name in sorted(groups.keys()):
            total = dict(groups[g_name]).get("total", 0)
            markup.add(InlineKeyboardButton(f"🗑 {g_name} ({total} ta)", callback_data=f"delgrp|{g_name}"[:64]))
        safe_reply_to(
            message,
            "🗑 <b>Qaysi guruhni butunlay o'chiramiz?</b>\n\n"
            "⚠️ <i>O'chirishdan oldin avtomatik Excel zaxira nusxasi olinadi va sizga yuboriladi.</i>",
            parse_mode="HTML", reply_markup=markup
        )

    elif text == "🛑 Jarayonni To'xtatish":
        bot_state["is_running"] = False
        safe_reply_to(message, "🛑 Barcha emulyatorlarga <b>STOP</b> komandasi yuborildi.", parse_mode="HTML")

    elif text == "🔄 Qotib qolganlarni tiklash":
        with db_lock:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            
            c.execute("""
                UPDATE visas 
                SET status='Akkaunt ochildi' 
                WHERE status='Jarayonda' AND email IS NOT NULL AND nusuk_id IS NOT NULL
            """)
            recovered_ready = c.rowcount
            
            c.execute("""
                UPDATE visas 
                SET status='Kutmoqda' 
                WHERE status='Jarayonda' AND email IS NULL
            """)
            recovered_empty = c.rowcount
            
            conn.commit()
            conn.close()
            
        safe_reply_to(
            message, 
            f"✅ <b>Baza tozalandi va vizalar tiklandi!</b>\n\n"
            f"🔹 Bron qilishga qaytarildi (Akkaunt ochildi): <b>{recovered_ready} ta</b>\n"
            f"🔹 Qayta ro'yxatdan o'tishga (Kutmoqda): <b>{recovered_empty} ta</b>\n\n"
            f"<i>Endi kerakli motorni bemalol qayta ishga tushirishingiz mumkin.</i>", 
            parse_mode="HTML"
        )

    elif text == "📊 Umumiy Baza":
        xlsx_path = build_global_excel_report()
        if xlsx_path:
            with open(xlsx_path, 'rb') as f:
                bot.send_document(message.chat.id, f)
            os.remove(xlsx_path)

    elif text == "⚙️ Emulyatorlar Holati":
        devices = get_connected_devices()
        dev_text = "\n".join([f"📱 {d} - {'Band🔴' if d in busy_emulators else 'Bo\'sh🟢'}" for d in devices])
        safe_reply_to(message, f"📊 <b>Emulyatorlar Holati:</b>\n\n{dev_text if dev_text else 'Ulanmagan!'}", parse_mode="HTML")

    elif text == "🎫 QR Kodlarni Olish":
        devices = get_connected_devices()
        if not devices: return
        test_device = devices[0]
        capture_and_create_pdf(test_device, f"QR_Chipta_{test_device}.pdf")
        with open(f"QR_Chipta_{test_device}.pdf", 'rb') as pdf_file:
            bot.send_document(message.chat.id, pdf_file)

# ==========================================
# INLINE TUGMALARNI QABUL QILISH (CALLBACK)
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data.startswith(("reg|", "take|", "book|", "bookgrp|", "excel|", "addvisa|")))
def handle_inline_groups(call):
    bot.clear_step_handler_by_chat_id(call.message.chat.id) 
    bot.answer_callback_query(call.id)
    try: action, group_name = call.data.split("|", 1)
    except: return
        
    if action == "addvisa":
        active_upload_groups[call.message.chat.id] = group_name
        safe_edit_message_text(f"✅ <b>Guruh tayyor: {group_name}</b>\n\n📁 Fayllarni tashlang!", call.message.chat.id, call.message.message_id, parse_mode="HTML")
        
    elif action in ["reg", "take", "book", "bookgrp"]:
        # YANGILIK: Barcha bo'sh emulyatorlarni yig'ib olib, baravariga ommaviy ishga tushiramiz!
        free_devices = []
        while True:
            dev = get_free_emulator()
            if dev: free_devices.append(dev)
            else: break
            
        if not free_devices:
            safe_send_message(call.message.chat.id, "❌ Barcha emulyatorlar band! Iltimos kuting.")
            return
            
        bot_state["is_running"] = True
        
        # Qaysi jarayon ketayotganini chiroyli yozib berish uchun
        action_names = {"reg": "Akkaunt Ochish", "take": "O'zlashtirish", "book": "Yakka Bron", "bookgrp": "Guruhli Bron"}
        safe_edit_message_text(
            f"🚀 <b>{group_name}</b> guruhiga <b>{len(free_devices)} ta</b> emulyator bilan <i>{action_names[action]}</i> motorlari ishga tushdi!\n\n"
            f"Qatnashmoqda: {', '.join(free_devices)}", 
            call.message.chat.id, call.message.message_id, parse_mode="HTML"
        )
        
        # Har bir bo'sh emulyator uchun alohida jarayon (thread) ochamiz
        for device_id in free_devices:
            if action == "reg":
                threading.Thread(target=auto_register_worker, args=(call.message.chat.id, group_name, device_id)).start()
            elif action == "take":
                threading.Thread(target=auto_takeover_worker, args=(call.message.chat.id, group_name, device_id)).start()
            elif action == "book":
                threading.Thread(target=auto_booking_worker, args=(call.message.chat.id, group_name, device_id)).start()
            elif action == "bookgrp":
                threading.Thread(target=auto_group_booking_worker, args=(call.message.chat.id, group_name, device_id)).start()
            
            # Kompyuter protsessoriga og'irlik tushmasligi uchun 
            # motorlarni bir vaqtda emas, 1.5 soniya ketma-ketlikda yondiramiz
            time.sleep(1.5) 
        
    elif action == "excel":
        xlsx_path = build_group_excel_report(group_name)
        if xlsx_path:
            with open(xlsx_path, 'rb') as f:
                bot.send_document(call.message.chat.id, f)
            os.remove(xlsx_path)


@bot.callback_query_handler(func=lambda call: call.data.startswith("delgrp|"))
def handle_delete_group_confirm(call):
    bot.answer_callback_query(call.id)
    group_name = call.data.split("|", 1)[1]
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("✅ Ha, o'chirish", callback_data=f"delgrpok|{group_name}"[:64]),
        InlineKeyboardButton("❌ Bekor qilish", callback_data="delgrpno|x")
    )
    safe_edit_message_text(
        f"⚠️ <b>'{group_name}'</b> guruhini BUTUNLAY o'chirish tasdiqlanaydimi?\n"
        f"Bu amalni ORQAGA qaytarib bo'lmaydi (faqat zaxira Excel orqali tiklash mumkin).",
        call.message.chat.id, call.message.message_id, parse_mode="HTML", reply_markup=markup
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith(("delgrpok|", "delgrpno|")))
def handle_delete_group_final(call):
    bot.answer_callback_query(call.id)
    if call.data.startswith("delgrpno|"):
        safe_edit_message_text("❌ Bekor qilindi, guruh o'chirilmadi.", call.message.chat.id, call.message.message_id)
        return

    group_name = call.data.split("|", 1)[1]
    safe_edit_message_text(f"⏳ '{group_name}' o'chirilmoqda...", call.message.chat.id, call.message.message_id)

    count, backup_path = clear_group_data(group_name, create_backup=True)

    if backup_path:
        with open(backup_path, 'rb') as f:
            bot.send_document(call.message.chat.id, f, caption=f"💾 '{group_name}' zaxira nusxasi (o'chirishdan oldin)")
        os.remove(backup_path)

    safe_send_message(call.message.chat.id, f"✅ <b>'{group_name}'</b> guruhidan <b>{count} ta</b> yozuv butunlay o'chirildi.", parse_mode="HTML")

# ==========================================
# WORKER (ISCHI) FUNKSIYALAR - JONLI MONITOR BILAN
# ==========================================

def auto_register_worker(chat_id, group_name, device_id):
    stats = {"success": 0, "error": 0, "band": 0}
    
    dash_msg = safe_send_message(chat_id, f"🚀 <b>{group_name}</b> guruhi tayyorlanmoqda...", parse_mode="HTML")
    if dash_msg:
        try: bot.pin_chat_message(chat_id, dash_msg.message_id, disable_notification=True)
        except: pass

    def update_dash(status_text, current_name="-", current_pass="-"):
        text = (
            f"⚙️ <b>MOTOR: {device_id}</b> | 📁 {group_name}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Natija:</b>\n"
            f"✅ Ochildi: {stats['success']} | ⚠️ Band: {stats['band']} | ❌ Xato: {stats['error']}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🔄 <b>Hozirgi mijoz:</b> {current_name}\n"
            f"🛂 <b>Pasport:</b> {current_pass}\n\n"
            f"ℹ️ <b>Holat:</b> <i>{status_text}</i>"
        )
        safe_edit_message_text(text, chat_id, dash_msg.message_id if dash_msg else None, parse_mode="HTML")

    try:
        while bot_state.get("is_running", True):
            row = claim_next_visa(group_name, 'Kutmoqda')

            if not row:
                update_dash("✅ Barcha vizalar tugadi! Jarayon yakunlandi.")
                try: bot.unpin_chat_message(chat_id, dash_msg.message_id)
                except: pass
                break
                
            visa_id, full_name, passport, nationality, visa_num, _, _, gender, _ = row
            
            # YANGLIK: Bazadagi arabcha millat nomini inglizchaga o'girish!
            nationality = _normalize_arabic_nationality(nationality)
            
            safe_name = str(full_name).replace("<", "").replace(">", "").replace("&", "")
            
            try:
                update_dash("Pochta yaratilmoqda...", safe_name, passport)
                email = generate_email()
                password = "ZamzamPassword123!"
                if not email:
                    raise Exception("Pochta yaratib bo'lmadi (Mail.tm)")

                update_dash(f"Pochta: {email}\nNusuk'ga yozilmoqda...", safe_name, passport)
                is_success = run_nusuk_registration(device_id, full_name, email, password)
                
                if not is_success:
                    raise Exception("Nusuk formasini to'ldirishda xato")
                
                update_dash(f"Pochta: {email}\n📥 OTP kod kutilmoqda...", safe_name, passport)
                otp = wait_for_otp(email, timeout=120)
                
                if otp:
                    update_dash(f"🎯 Kod keldi: {otp}\nVerifikatsiya qilinmoqda...", safe_name, passport)
                    ver_result = handle_post_registration(device_id, otp, nationality, passport, visa_num)
                    
                    if ver_result == "ALREADY_EXISTS":
                        set_visa_status(visa_id, 'Band qilingan', gender=gender)
                        stats["band"] += 1
                        update_dash("⚠️ Band qilingan (O'tkazib yuborildi)", safe_name, passport)
                    elif ver_result:
                        final_gender = gender
                        final_nusuk_id = None
                        if gender == "Noma'lum":
                            update_dash("🔍 Jinsi va ID aniqlanmoqda...", safe_name, passport)
                            final_gender, final_nusuk_id = extract_profile_data(device_id)
                            
                        set_visa_status(visa_id, 'Akkaunt ochildi', email, password, gender=final_gender, nusuk_id=final_nusuk_id)
                        stats["success"] += 1
                        update_dash("✅ Akkaunt muvaffaqiyatli ochildi!", safe_name, passport)
                    else:
                        raise Exception("Verifikatsiyada noma'lum xato")
                else:
                    raise Exception("OTP kod vaqtida kelmadi")

            except Exception as e:
                set_visa_status(visa_id, 'Xatolik', gender=gender)
                stats["error"] += 1
                update_dash(f"❌ Xato: {str(e)}\n(Keyingisiga o'tilmoqda...)", safe_name, passport)
            
            time.sleep(2) 

    finally:
        release_emulator(device_id)

def auto_takeover_worker(chat_id, group_name, device_id):
    stats = {"success": 0, "error": 0}
    
    dash_msg = safe_send_message(chat_id, f"♻️ <b>{group_name}</b> guruhini o'zlashtirish tayyorlanmoqda...", parse_mode="HTML")
    if dash_msg:
        try: bot.pin_chat_message(chat_id, dash_msg.message_id, disable_notification=True)
        except: pass

    def update_dash(status_text, current_name="-", current_pass="-"):
        text = (
            f"♻️ <b>O'ZLASHTIRISH MOTOR: {device_id}</b> | 📁 {group_name}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Natija:</b>\n"
            f"✅ Tiklandi: {stats['success']} | ❌ Xato: {stats['error']}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🔄 <b>Hozirgi mijoz:</b> {current_name}\n"
            f"🛂 <b>Pasport:</b> {current_pass}\n\n"
            f"ℹ️ <b>Holat:</b> <i>{status_text}</i>"
        )
        safe_edit_message_text(text, chat_id, dash_msg.message_id if dash_msg else None, parse_mode="HTML")

    try:
        while bot_state.get("is_running", True):
            row = claim_next_visa(group_name, 'Band qilingan')

            if not row:
                update_dash("✅ Barcha band vizalar tugadi! Jarayon yakunlandi.")
                try: bot.unpin_chat_message(chat_id, dash_msg.message_id)
                except: pass
                break
                
            visa_id, full_name, passport, nationality, visa_num, _, _, gender, _ = row
            
            # YANGLIK: Bazadagi arabcha millat nomini inglizchaga o'girish!
            nationality = _normalize_arabic_nationality(nationality)
            
            safe_name = str(full_name).replace("<", "").replace(">", "").replace("&", "")
            
            try:
                update_dash("Pochta yaratilmoqda...", safe_name, passport)
                new_email = generate_email()
                new_password = "ZamzamPassword123!"
                if not new_email: raise Exception("Pochta muammosi")

                update_dash(f"Pochta: {new_email}\nNusuk'da qidirilmoqda...", safe_name, passport)
                is_ready = prepare_takeover(device_id, passport, visa_num, nationality, new_email, new_password)
                
                if is_ready == "NO_ACCOUNT":
                    set_visa_status(visa_id, 'Kutmoqda', gender=gender)
                    update_dash("⚠️ Toza viza! 'Kutmoqda' holatiga qaytarildi.", safe_name, passport)
                    time.sleep(2)
                    continue 
                
                if not is_ready: raise Exception("Akkaunt topilmadi yoki kiritilmadi")
                
                update_dash(f"Pochta kiritildi!\n📥 OTP kodi kutilmoqda...", safe_name, passport)
                otp = wait_for_otp(new_email, timeout=120)
                
                if otp:
                    update_dash(f"🎯 Kod keldi: {otp}\nTasdiqlanmoqda...", safe_name, passport)
                    success = complete_takeover(device_id, otp)
                    if success:
                        final_gender = gender
                        final_nusuk_id = None
                        if gender == "Noma'lum":
                            update_dash("🔍 Jinsi va ID aniqlanmoqda...", safe_name, passport)
                            final_gender, final_nusuk_id = extract_profile_data(device_id)

                        set_visa_status(visa_id, 'Akkaunt ochildi', new_email, new_password, gender=final_gender, nusuk_id=final_nusuk_id)
                        stats["success"] += 1
                        update_dash("🎉 Muvaffaqiyatli o'zlashtirildi!", safe_name, passport)
                    else:
                        raise Exception("Kod noto'g'ri yoki qabul qilinmadi")
                else:
                    raise Exception("OTP kod kelmadi")

            except Exception as e:
                set_visa_status(visa_id, 'Band qilingan', gender=gender) 
                stats["error"] += 1
                update_dash(f"❌ Xato: {str(e)}\n(Keyingisiga o'tilmoqda...)", safe_name, passport)
            
            time.sleep(2)

    finally:
        release_emulator(device_id)

def auto_booking_worker(chat_id, group_name, device_id):
    dash_msg = safe_send_message(chat_id, f"🕋 <b>{group_name}</b> guruhi bron qilishga tayyorlanmoqda...", parse_mode="HTML")
    if dash_msg:
        try: bot.pin_chat_message(chat_id, dash_msg.message_id, disable_notification=True)
        except: pass

    def update_dash(status_text, current_name="-", current_pass="-"):
        text = (
            f"🕋 <b>SNAYPER (YAKKA): {device_id}</b> | 📁 {group_name}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🔄 <b>Hozirgi mijoz:</b> {current_name}\n"
            f"🛂 <b>Pasport:</b> {current_pass}\n\n"
            f"ℹ️ <b>Holat:</b> <i>{status_text}</i>"
        )
        safe_edit_message_text(text, chat_id, dash_msg.message_id if dash_msg else None, parse_mode="HTML")

    try:
        while bot_state.get("is_running", True):
            row = claim_next_visa(group_name, 'Akkaunt ochildi')

            if not row:
                update_dash("✅ Ushbu guruhda barcha vizalar tekshirildi/bron qilindi!")
                try: bot.unpin_chat_message(chat_id, dash_msg.message_id)
                except: pass
                break
                
            visa_id, full_name, passport, nationality, visa_num, email, password, gender, db_nusuk_id = row
            safe_name = str(full_name).replace("<", "").replace(">", "").replace("&", "")
            
            if not email or not password:
                set_visa_status(visa_id, 'Xatolik', gender=gender)
                update_dash("❌ Xato: Akkaunt pochtasi yoki paroli topilmadi!", safe_name, passport)
                time.sleep(2)
                continue

            update_dash(f"Pochta: {email}\nTizimga kirilmoqda... ({gender})", safe_name, passport)
            
            success = login_to_nusuk(device_id, email, password)
            
            if success:
                time.sleep(4)
                if is_already_booked(device_id):
                    update_dash("⚠️ Akkauntda allaqachon bron mavjud! Keyingisiga o'tilmoqda...", safe_name, passport)
                    set_visa_status(visa_id, 'Bron qilingan', email, password, gender=gender, nusuk_id=db_nusuk_id)
                    time.sleep(3)
                    continue

                final_gender = gender
                final_nusuk_id = db_nusuk_id
                if final_gender == "Noma'lum":
                    update_dash("🔍 Jinsi Noma'lum, profildan aniqlanmoqda...", safe_name, passport)
                    final_gender, final_nusuk_id = extract_profile_data(device_id)
                
                update_dash(f"🎯 Snayper bo'sh joylarni izlamoqda... ({final_gender})", safe_name, passport)
                permit_time = start_sniper(device_id, final_gender)

                if permit_time:
                    set_visa_status(visa_id, 'Bron qilingan', email, password, gender=final_gender, nusuk_id=final_nusuk_id)
                    with db_lock:
                        conn = sqlite3.connect(DB_PATH)
                        c = conn.cursor()
                        c.execute("UPDATE visas SET permit_time=? WHERE id=?", (permit_time, visa_id))
                        conn.commit()
                        conn.close()
                    update_dash(f"✅ Muvaffaqiyatli bron qilindi!\n📅 Vaqti: {permit_time}", safe_name, passport)
                else:
                    set_visa_status(visa_id, 'Akkaunt ochildi', email, password, gender=final_gender, nusuk_id=final_nusuk_id)
                    update_dash(f"⚠️ Bo'sh joy topilmadi. Keyingisiga o'tilmoqda...", safe_name, passport)
            else:
                set_visa_status(visa_id, 'Akkaunt ochildi', email, password, gender=gender) 
                update_dash("❌ Kirishda xatolik yuz berdi. Keyingisiga o'tilmoqda...", safe_name, passport)

            time.sleep(3)

    except Exception as e:
        update_dash(f"❌ Xato: {str(e)}")
    finally:
        release_emulator(device_id)

# ==========================================
# YANGI: GURUHLI BRON QILISH WORKER
# ==========================================
def auto_group_booking_worker(chat_id, group_name, device_id):
    dash_msg = safe_send_message(chat_id, f"👥 <b>{group_name}</b> guruhi guruhli bron qilishga tayyorlanmoqda...", parse_mode="HTML")
    
    def update_dash(status_text, current_leader="-"):
        text = (
            f"👥 <b>GURUHLI SNAYPER: {device_id}</b> | 📁 {group_name}\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"👑 <b>Leader:</b> {current_leader}\n\n"
            f"ℹ️ <b>Holat:</b> <i>{status_text}</i>"
        )
        safe_edit_message_text(text, chat_id, dash_msg.message_id if dash_msg else None, parse_mode="HTML")

    try:
        while bot_state.get("is_running", True):
            rows = claim_group_visas(group_name, 'Akkaunt ochildi', limit=4)
            if not rows:
                update_dash("✅ Ushbu guruhda barcha vizalar guruhli tekshirildi!")
                break
                
            leader = rows[0]
            members = rows[1:]
            leader_name = leader[1]
            members_count = len(rows)

            update_dash(f"Ilovani tozalash va Leaderga kirish...", leader_name)
            
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "clear", "com.moh.nusukapp"])
            time.sleep(2)
            if not login_to_nusuk(device_id, leader[5], leader[6]):
                for r in rows: set_visa_status(r[0], 'Akkaunt ochildi', r[5], r[6], r[7], r[8])
                update_dash("❌ Leader profiliga kirib bo'lmadi. Keyingi guruhga o'tilmoqda...", leader_name)
                time.sleep(2)
                continue
            
            time.sleep(4)
            if is_already_booked(device_id):
                update_dash("⚠️ Leader akkauntida allaqachon bron mavjud! Guruh tarqatilmoqda...", leader_name)
                set_visa_status(leader[0], 'Bron qilingan', leader[5], leader[6], leader[7], leader[8])
                for m in members:
                    set_visa_status(m[0], 'Akkaunt ochildi', m[5], m[6], m[7], m[8])
                time.sleep(3)
                continue

            update_dash(f"Hamrohlar qo'shilmoqda ({len(members)} ta)...", leader_name)
            for m in members:
                if m[8]:
                    send_friend_request(device_id, m[8])
            
            update_dash("Hamrohlarning profillaridan so'rovlar tasdiqlanmoqda...", leader_name)
            for m in members:
                subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "clear", "com.moh.nusukapp"])
                time.sleep(2)
                if login_to_nusuk(device_id, m[5], m[6]):
                    accept_friend_requests(device_id)

            update_dash("Snayper uchun Leader profiliga qaytilmoqda...", leader_name)
            subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "clear", "com.moh.nusukapp"])
            time.sleep(2)
            
            if login_to_nusuk(device_id, leader[5], leader[6]):
                update_dash(f"🎯 Snayper ishga tushdi ({members_count} kishi uchun)!", leader_name)
                permit_time = start_group_sniper(device_id, leader[7], members_count)

                if permit_time:
                    update_dash(f"🎉 GURUHLI BRON MUVAFFAQIYATLI!\n📅 Vaqti: {permit_time}", leader_name)
                    for r in rows:
                        set_visa_status(r[0], 'Bron qilingan', r[5], r[6], r[7], r[8])
                        with db_lock:
                            conn = sqlite3.connect(DB_PATH)
                            c = conn.cursor()
                            c.execute("UPDATE visas SET permit_time=? WHERE id=?", (permit_time, r[0]))
                            conn.commit()
                            conn.close()
                else:
                    update_dash(f"⚠️ Bo'sh joy topilmadi. Tizimga qaytarilmoqda...", leader_name)
                    for r in rows: set_visa_status(r[0], 'Akkaunt ochildi', r[5], r[6], r[7], r[8])
            else:
                update_dash("❌ Leader profiliga qaytishda xato!", leader_name)
                for r in rows: set_visa_status(r[0], 'Akkaunt ochildi', r[5], r[6], r[7], r[8])

            time.sleep(3)

    except Exception as e:
        update_dash(f"❌ Xato: {str(e)}")
    finally:
        release_emulator(device_id)