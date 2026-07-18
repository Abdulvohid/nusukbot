# utils/telegram_utils.py
import requests
from data.config import TELEGRAM_TOKEN, CHAT_ID

def send_to_telegram(message):
    """Xabarni to'g'ridan-to'g'ri Telegramga yuboradi"""
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("⚠️ Telegram sozlamalari topilmadi. Xabar yuborilmadi.")
        return

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML" # Matnni chiroyli qilib yuborish uchun
    }
    try:
        requests.post(url, data=payload)
    except Exception as e:
        print(f"Telegramga yuborishda xato: {e}")