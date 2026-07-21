# bot/file_processor.py
import os
import threading
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

from bot.common import bot, safe_send_message, safe_edit_message_text, file_semaphore, active_upload_groups, pending_excels
from utils.extractor import extract_all_data
from utils.database import add_visa_record, is_duplicate, DB_PATH, db_lock
from utils.pdf_reader import extract_text_from_pdf
from utils.image_reader import extract_text_from_image
from utils.excel_handler import preview_excel_file, process_excel_file

# ==========================================
# OTP UCHUN KERAKLI IMPORT
# ==========================================
from utils.email_utils import fetch_otp_from_mailtm

active_sessions = {}
session_lock = threading.Lock()

def process_file(file_path, file_extension):
    if file_extension == '.pdf':
        return extract_text_from_pdf(file_path)
    else:
        return extract_text_from_image(file_path)

def end_pdf_session(chat_id):
    """Taymer tugaganda (Faqat PDF/Rasm uchun) ishga tushadi"""
    with session_lock:
        if chat_id not in active_sessions: return
        session = active_sessions.pop(chat_id)
    
    try:
        bot.unpin_chat_message(chat_id, session['msg_id'])
    except: pass
        
    group_name = active_upload_groups.get(chat_id, "Kiritilmagan")
    safe_send_message(
        chat_id,
        f"✅ <b>Fayllar qabul qilinib bazaga yozildi!</b>\n\n"
        f"📁 Guruh: <b>{group_name}</b>\n"
        f"➕ Yangi qo'shildi: <b>{session['processed']} ta</b>",
        parse_mode="HTML"
    )

@bot.message_handler(content_types=['document', 'photo'])
def handle_files(message):
    chat_id = message.chat.id
    
    group_name = active_upload_groups.get(chat_id, "Kiritilmagan")
    
    file_extension = ""
    if message.content_type == 'document':
        file_extension = os.path.splitext(message.document.file_name)[1].lower()
    elif message.content_type == 'photo':
        file_extension = '.jpg'

    if file_extension not in ['.pdf', '.jpg', '.jpeg', '.png', '.xlsx']:
        return

    # ==========================================
    # 1. EXCEL FAYL PREVIEW REJIMI
    # ==========================================
    if file_extension == '.xlsx':
        msg = safe_send_message(chat_id, "⏳ <i>Excel fayl o'qilib tahlil qilinmoqda...</i>", parse_mode="HTML")
        try:
            if chat_id in pending_excels:
                try: os.remove(pending_excels[chat_id]["file_path"])
                except: pass
                del pending_excels[chat_id]

            file_info = bot.get_file(message.document.file_id)
            downloaded_file = bot.download_file(file_info.file_path)
            file_path = f"temp_{chat_id}_{message.message_id}.xlsx"
            with open(file_path, 'wb') as f:
                f.write(downloaded_file)
            
            preview = preview_excel_file(file_path)
            
            if not preview["valid"]:
                safe_edit_message_text(preview["error"], chat_id, msg.message_id, parse_mode="HTML")
                os.remove(file_path)
                return
            
            pending_excels[chat_id] = {"file_path": file_path, "group_name": group_name}
            
            gender_info = f"🧔 Erkak: {preview['male']} ta\n🧕 Ayol: {preview['female']} ta\n❓ Noma'lum: {preview['unknown']} ta"
            if preview["male"] == 0 and preview["female"] == 0:
                gender_info = "⚠️ Jinsi aniqlanmadi (Barchasi Noma'lum deb olinadi)"

            detected_lines = [f"Pasport = <code>{preview.get('pass_col_name')}</code>", f"Viza = <code>{preview.get('visa_col_name')}</code>"]
            if preview.get("name_col_name"):
                detected_lines.append(f"Ism = <code>{preview.get('name_col_name')}</code>")
            if preview.get("nat_col_name"):
                detected_lines.append(f"Millat = <code>{preview.get('nat_col_name')}</code>")
            if preview.get("gender_col_name"):
                detected_lines.append(f"Jinsi = <code>{preview.get('gender_col_name')}</code>")

            text = (
                f"📊 <b>Excel fayl tahlil qilindi!</b>\n\n"
                f"📁 Guruh: <b>{group_name}</b>\n"
                f"📝 Jami qatorlar: <b>{preview['total']} ta</b>\n\n"
                f"<b>Jinsi bo'yicha:</b>\n{gender_info}\n\n"
                f"<i>Aniqlangan ustunlar:</i>\n" + "\n".join(detected_lines) + "\n\n"
                f"❓ <b>Barchasi to'g'rimi? Bazaga saqlaymizmi?</b>"
            )
            
            markup = InlineKeyboardMarkup()
            markup.add(
                InlineKeyboardButton("✅ Tasdiqlash va Saqlash", callback_data="confirm_excel"),
                InlineKeyboardButton("❌ Bekor qilish", callback_data="cancel_excel")
            )
            
            safe_edit_message_text(text, chat_id, msg.message_id, parse_mode="HTML", reply_markup=markup)
        except Exception as e:
            safe_edit_message_text(f"❌ Xato: {e}", chat_id, msg.message_id if msg else None, parse_mode="HTML")
        return

    # ==========================================
    # 2. PDF / RASMLAR UCHUN JONLI QABUL QILISH
    # ==========================================
    with session_lock:
        if chat_id not in active_sessions:
            msg = safe_send_message(chat_id, f"⏳ <b>{group_name}</b> guruhi uchun qabul boshlandi...", parse_mode="HTML")
            msg_id = msg.message_id if msg else None
            if msg_id:
                try: bot.pin_chat_message(chat_id, msg_id, disable_notification=True)
                except: pass
            active_sessions[chat_id] = {"count": 0, "processed": 0, "msg_id": msg_id, "timer": None}
        
        session = active_sessions[chat_id]
        session['count'] += 1
        
        if session['timer']: session['timer'].cancel()
        session['timer'] = threading.Timer(3.0, end_pdf_session, args=[chat_id])
        session['timer'].start()
        
        safe_edit_message_text(f"⏳ <b>{group_name}</b> guruhi uchun qabul qilinmoqda...\nJarayonda: {session['count']} ta fayl.", chat_id, session['msg_id'], parse_mode="HTML")

    def process_pdf_task():
        with file_semaphore:
            temp_path = None
            try:
                file_info = bot.get_file(message.document.file_id) if message.content_type == 'document' else bot.get_file(message.photo[-1].file_id)
                downloaded_file = bot.download_file(file_info.file_path)
                temp_path = f"temp_{chat_id}_{message.message_id}{file_extension}"
                
                with open(temp_path, 'wb') as new_file:
                    new_file.write(downloaded_file)

                text_ext = process_file(temp_path, file_extension)
                text_str = "\n".join(str(item) for item in text_ext) if isinstance(text_ext, list) else str(text_ext)
                data = extract_all_data(text_str)

                if data['passport'] and data['visa']:
                    if not is_duplicate(data['passport'], data['visa']):
                        add_visa_record(
                            str(chat_id), data['passport'], data['visa'], data['name'], 
                            data['nationality'], data['dob'], 1, group_name
                        )
                        with session_lock:
                            if chat_id in active_sessions:
                                active_sessions[chat_id]['processed'] += 1
                    else:
                        safe_send_message(
                            chat_id, 
                            f"⚠️ <b>Diqqat! Takroriy Viza</b>\n\n"
                            f"🛂 Pasport: <code>{data['passport']}</code>\n"
                            f"💳 Viza: <code>{data['visa']}</code>\n\n"
                            f"<i>Bu ziyoratchi bazada allaqachon mavjud bo'lgani uchun saqlanmadi.</i>",
                            parse_mode="HTML"
                        )
                else:
                    # TUZATILDI: avval bu holatda (pasport/viza umuman
                    # topilmasa) HECH QANDAY xabar yuborilmasdi - "sokin"
                    # (sababsiz) muvaffaqiyatsizlik bo'lib qolardi. Endi
                    # NIMA topilgani (agar biror narsa topilgan bo'lsa
                    # ham) aniq ko'rsatiladi - bu orqali sabab (rasm
                    # sifati past, yoki format tanish emas) tezroq
                    # aniqlanadi.
                    safe_send_message(
                        chat_id,
                        f"❌ <b>Fayldan pasport/viza raqamini topa olmadim.</b>\n\n"
                        f"🛂 Topilgan pasport: <code>{data['passport'] or '—'}</code>\n"
                        f"💳 Topilgan viza: <code>{data['visa'] or '—'}</code>\n\n"
                        f"<i>Fayl saqlanmadi. Sabab: rasm sifati past yoki hujjat "
                        f"formati tanilmagan bo'lishi mumkin.</i>",
                        parse_mode="HTML"
                    )

                try: bot.delete_message(chat_id, message.message_id)
                except: pass
            except Exception as e:
                print(f"Fayl o'qishda xato: {e}")
                # TUZATILDI: eski kod bu yerda FAQAT konsolga (print)
                # yozardi - bu FAQAT serverni ko'rayotgan odamga
                # ko'rinadi, Telegram orqali sizga HECH NARSA yetib
                # bormasdi. Endi sizga ham xabar boradi.
                safe_send_message(chat_id, f"❌ Faylni qayta ishlashda kutilmagan xato yuz berdi:\n<code>{e}</code>", parse_mode="HTML")
            finally:
                if temp_path and os.path.exists(temp_path):
                    os.remove(temp_path)

    threading.Thread(target=process_pdf_task).start()

# ==========================================
# 3. EXCEL TASDIQLASH TUGMALARI MANTIQI
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data in ["confirm_excel", "cancel_excel"])
def handle_excel_confirmation(call):
    chat_id = call.message.chat.id
    
    if call.data == "cancel_excel":
        if chat_id in pending_excels:
            try: os.remove(pending_excels[chat_id]["file_path"])
            except: pass
            del pending_excels[chat_id]
        safe_edit_message_text("❌ <b>Bekor qilindi.</b> Excel fayl saqlanmadi.", chat_id, call.message.message_id, parse_mode="HTML")
        return
        
    if call.data == "confirm_excel":
        if chat_id not in pending_excels:
            bot.answer_callback_query(call.id, "Fayl topilmadi yoki allaqachon saqlangan!", show_alert=True)
            return
            
        safe_edit_message_text("⏳ <i>Barchasi bazaga saqlanmoqda, biroz kuting... (bu 5-10 soniya olishi mumkin)</i>", chat_id, call.message.message_id, parse_mode="HTML")
        
        data = pending_excels.pop(chat_id)

        def save_task():
            success, result_msg = process_excel_file(data["file_path"], data["group_name"], chat_id=chat_id)
            try: os.remove(data["file_path"])
            except: pass
            safe_edit_message_text(result_msg, chat_id, call.message.message_id, parse_mode="HTML")

        threading.Thread(target=save_task).start()

# ==========================================
# 4. YANGI QO'SHILGAN: OTP KOD QABUL QILISH
# ==========================================
OTP_GROUP_ID = -5355661828

@bot.message_handler(func=lambda message: message.chat.id == OTP_GROUP_ID)
def handle_otp_request(message):
    if not message.text:
        return
        
    email_text = message.text.strip()
    
    # Xabar ichida email formati (misol uchun "@" va ".") borligini tekshiramiz
    if "@" in email_text and "." in email_text.split("@")[-1]:
        wait_msg = bot.reply_to(message, "⏳ Tizimga ulanilmoqda, OTP kod qidirilyapti...")
        
        # Pochtaga kirib kodni olib kelish funksiyasini ishga tushiramiz
        otp_result = fetch_otp_from_mailtm(email_text)
        
        try:
            bot.edit_message_text(
                chat_id=message.chat.id, 
                message_id=wait_msg.message_id, 
                text=otp_result
            )
        except Exception as e:
            pass