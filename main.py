import sys
import os
import time
import threading

# Papkalarni to'g'ri tanish uchun yo'llarni ulaymiz
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), 'bot')))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), 'utils')))

# Importlar
from qr_watcher import qr_watcher_worker
from bot.common import bot as tg_bot
from utils.database import init_db
from bot import file_processor, admin

if __name__ == "__main__":
    init_db()  # Bazani tayyorlaymiz
    print("🤖 Zamzam Boshqaruv Markazi ishga tushdi!")

    # 1. QR Watcher monitoringini fon rejimida ishga tushiramiz
    # daemon=True: bu jarayon bot yopilsa, u ham yopilishini ta'minlaydi
    qr_thread = threading.Thread(target=qr_watcher_worker, daemon=True)
    qr_thread.start()
    print("👀 QR Watcher kuzatuvi ishga tushdi...")

    # 2. Botning asosiy sikli (Polling)
    while True:
        try:
            print("🔄 Bot ishga tushirilmoqda...")
            tg_bot.infinity_polling(none_stop=True)
        except Exception as e:
            print(f"⚠️ Botda xatolik yuz berdi: {e}")
            print("⏳ 5 soniyadan keyin qayta ulanishga harakat qilinadi...")
            time.sleep(5)