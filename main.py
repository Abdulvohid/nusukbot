# main.py
import sys
import os
import time

# Papkalarni to'g'ri tanish uchun yo'llarni ulaymiz
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), 'bot')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), 'utils')))

# 1. Telegram obyektini "tg_bot" degan nom ostida chaqirib olamiz (papka bilan adashmasligi uchun)
from bot.common import bot as tg_bot
from utils.database import init_db

# 2. Handlerlarni papka nomini aralashtirmasdan tortib olamiz
from bot import file_processor
from bot import admin

if __name__ == "__main__":
    init_db()  # Bazani tayyorlaymiz
    print("🤖 Zamzam Boshqaruv Markazi ishga tushdi!")

    # KUCHAYTIRISH: agar polling tarmoq xatosi (masalan sizda oldin bo'lgan
    # ConnectTimeout) yoki boshqa kutilmagan sabab bilan to'xtab qolsa,
    # avvalgi kodda bot butunlay o'chib qolardi. Endi 5 soniyadan keyin
    # o'zi qayta ulanishga harakat qiladi va cheksiz ishlab turadi.
    while True:
        try:
            tg_bot.polling(none_stop=True)
        except Exception as e:
            print(f"⚠️ Botda xatolik yuz berdi: {e}")
            print("⏳ 5 soniyadan keyin qayta ulanishga harakat qilinadi...")
            time.sleep(5)