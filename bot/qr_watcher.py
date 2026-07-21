# qr_watcher.py
import time
import sqlite3
import datetime
import subprocess
from utils.database import DB_PATH, db_lock
from core.ticket_flow import capture_and_create_pdf
from core.login_flow import login_to_nusuk
from data.config import ADB_PATH

def qr_watcher_worker():
    print("👀 QR Monitor ishga tushdi...")
    while True:
        try:
            with db_lock:
                conn = sqlite3.connect(DB_PATH)
                c = conn.cursor()
                # Endi email va passwordni ham bazadan olamiz
                c.execute("SELECT id, nusuk_id, permit_time, device_id, email, password FROM visas WHERE status='Bron qilingan' AND permit_time IS NOT NULL")
                rows = c.fetchall()
                conn.close()

            now = datetime.datetime.now()
            
            for row in rows:
                visa_id, nusuk_id, permit_time_str, device_id, email, password = row
                
                try:
                    # Excel format: "19 Jul 2026 11:40 AM" -> %d %b %Y %I:%M %p
                    permit_dt = datetime.datetime.strptime(permit_time_str, "%d %b %Y %I:%M %p")
                    
                    # 11:40 bo'lsa, 11:43 da urinib ko'radi (3 daqiqa bufer)
                    trigger_time = permit_dt + datetime.timedelta(minutes=3)
                    
                    if now >= trigger_time and now < permit_dt + datetime.timedelta(hours=1):
                        print(f"⏰ {permit_time_str} uchun QR olinmoqda (Mijoz: {email})...")
                        
                        # 1. Ilovani tozalash (eski sessiyani o'chirish)
                        subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "clear", "com.moh.nusukapp"], check=True)
                        time.sleep(2)
                        
                        # 2. Login qilish
                        login_success = login_to_nusuk(device_id, email, password)
                        
                        if login_success:
                            time.sleep(3) # Ilova ochilishini kutish
                            file_name = f"QR_{nusuk_id}.pdf"
                            
                            # 3. Screenshot olish
                            success = capture_and_create_pdf(device_id, file_name)
                            
                            if success:
                                with db_lock:
                                    conn = sqlite3.connect(DB_PATH)
                                    c = conn.cursor()
                                    c.execute("UPDATE visas SET status='QR tayyor' WHERE id=?", (visa_id,))
                                    conn.commit()
                                    conn.close()
                                print(f"✅ QR muvaffaqiyatli olindi!")
                        else:
                            print(f"❌ Login xatosi: {email}")
                            
                except Exception as e:
                    print(f"❌ QR xato: {e}")
                    
        except Exception as e:
            print(f"❌ Monitor umumiy xato: {e}")
            
        time.sleep(60)