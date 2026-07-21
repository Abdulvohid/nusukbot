# bot/common.py
import re
import time
import logging
import threading
import telebot
from telebot.types import ReplyKeyboardMarkup, KeyboardButton
from data.config import TELEGRAM_TOKEN

bot = telebot.TeleBot(TELEGRAM_TOKEN)
bot_state = {"is_running": False}

active_sessions = {}
session_lock = threading.Lock()
visas_lock = threading.Lock()

# "Viza Qo'shish" oqimi uchun - qaysi chat hozir qaysi guruhga fayl
# yuklayotganini eslab turadi (admin.py yozadi, file_processor.py o'qiydi).
active_upload_groups = {}

# Tasdiqlanishini kutayotgan Excel fayllar - {chat_id: {"file_path":.., "group_name":..}}
pending_excels = {}

MAX_CONCURRENT_FILES = 3
file_semaphore = threading.Semaphore(MAX_CONCURRENT_FILES)

def _extract_retry_after(exception, default=5) -> int:
    match = re.search(r'retry after (\d+)', str(exception))
    return int(match.group(1)) if match else default

def safe_send_message(chat_id, text, max_retries=3, **kwargs):
    for attempt in range(max_retries + 1):
        try:
            return bot.send_message(chat_id, text, **kwargs)
        except telebot.apihelper.ApiTelegramException as e:
            if getattr(e, "error_code", None) == 429 and attempt < max_retries:
                time.sleep(_extract_retry_after(e) + 1)
                continue
            return None
        except Exception:
            return None

def safe_reply_to(message, text, max_retries=3, **kwargs):
    for attempt in range(max_retries + 1):
        try:
            return bot.reply_to(message, text, **kwargs)
        except telebot.apihelper.ApiTelegramException as e:
            if getattr(e, "error_code", None) == 429 and attempt < max_retries:
                time.sleep(_extract_retry_after(e) + 1)
                continue
            return None
        except Exception:
            return None

def safe_edit_message_text(text, chat_id, message_id, max_retries=3, **kwargs):
    for attempt in range(max_retries + 1):
        try:
            return bot.edit_message_text(text, chat_id, message_id, **kwargs)
        except telebot.apihelper.ApiTelegramException as e:
            if "message is not modified" in str(e).lower():
                return None
            if getattr(e, "error_code", None) == 429 and attempt < max_retries:
                time.sleep(_extract_retry_after(e) + 1)
                continue
            return None
        except Exception:
            return None

def get_main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.row(KeyboardButton("📥 Viza Qo'shish"))
    markup.row(KeyboardButton("✉️ Akkaunt Ochish"), KeyboardButton("♻️ Akkaunt O'zlashtirish"))
    markup.row(KeyboardButton("🕋 Bron Qilish"), KeyboardButton("❌ Bronni Bekor Qilish"))
    markup.row(KeyboardButton("🎫 QR Kodlarni Olish"), KeyboardButton("📊 Umumiy Baza"))
    markup.row(KeyboardButton("📋 Guruhlar Ro'yxati"), KeyboardButton("🗑 Guruhni O'chirish"))
    markup.row(KeyboardButton("⚙️ Emulyatorlar Holati"), KeyboardButton("🛑 Jarayonni To'xtatish"))
    markup.row(KeyboardButton("👥 Menejerlar"), KeyboardButton("🔄 Qotib qolganlarni tiklash"))
    return markup