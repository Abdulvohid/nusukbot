# utils/email_utils.py
import requests
import time
import re
import string
import random

API_URL = "https://api.mail.tm"
accounts_db = {}


def get_domain():
    try:
        res = requests.get(f"{API_URL}/domains", timeout=10)
        if res.status_code == 200:
            return res.json()['hydra:member'][0]['domain']
    except Exception as e:
        print(f"Domen olishda xato: {e}")
    return None


def generate_email():
    domain = get_domain()
    if not domain:
        return None

    name = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
    address = f"{name}@{domain}"
    password = "ZamzamPassword123!"

    payload = {"address": address, "password": password}
    try:
        res = requests.post(f"{API_URL}/accounts", json=payload, timeout=10)
        if res.status_code in [200, 201]:
            accounts_db[address] = password
            return address
    except Exception as e:
        print(f"Pochta yaratishda xato: {e}")
    return None


def get_token(address):
    password = accounts_db.get(address, "ZamzamPassword123!")

    try:
        res = requests.post(f"{API_URL}/token", json={"address": address, "password": password}, timeout=10)
        if res.status_code == 200:
            return res.json()['token']
    except Exception:
        pass
    return None


def clear_inbox(email):
    """Yangi OTP so'rashdan oldin pochtadagi barcha eski xatlarni o'chirib, bo'shatib qo'yadi"""
    token = get_token(email)
    if not token: return
    headers = {"Authorization": f"Bearer {token}"}
    try:
        res = requests.get(f"{API_URL}/messages", headers=headers, timeout=10)
        if res.status_code == 200:
            messages = res.json().get('hydra:member', [])
            for msg in messages:
                # Topilgan barcha eski xatlarni o'chiramiz
                requests.delete(f"{API_URL}/messages/{msg['id']}", headers=headers, timeout=5)
            if messages:
                print(f"🧹 [{email}] qutisi eski xatlardan tozalandi.")
    except:
        pass


def _extract_otp_code(text):
    """4 xonali OTP kodni matndan ajratib oladi."""
    patterns = [
        r'(?:code|verif|otp|kod|tasdiqlash)\D{0,80}(\d{4})\b',   # "your code is 1234"
        r'\b(\d{4})\D{0,40}(?:code|verif|otp|kod|tasdiqlash)',   # "1234 is your code"
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(1)

    fallback = re.search(r'\b\d{4}\b', text)
    if fallback:
        print("⚠️ OTP kalit so'zsiz, oddiy 4-xonali raqam sifatida topildi (past ishonch)")
        return fallback.group(0)
    return None


def wait_for_otp(email, timeout=120):
    token = get_token(email)
    if not token:
        print(f"[{email}] uchun token ololmadim!")
        return None

    headers = {"Authorization": f"Bearer {token}"}

    seen_ids = set()
    try:
        res = requests.get(f"{API_URL}/messages", headers=headers, timeout=10)
        if res.status_code == 200:
            for msg in res.json().get('hydra:member', []):
                seen_ids.add(msg['id'])
    except Exception:
        pass

    start_time = time.time()
    print(f"[{email}] uchun YANGI OTP kod kutilmoqda...")

    while time.time() - start_time < timeout:
        try:
            res = requests.get(f"{API_URL}/messages", headers=headers, timeout=10)
            if res.status_code == 200:
                messages = res.json().get('hydra:member', [])

                new_messages = [m for m in messages if m['id'] not in seen_ids]
                new_messages.sort(key=lambda m: m.get('createdAt', ''), reverse=True)

                for msg in new_messages:
                    msg_id = msg['id']
                    try:
                        full_msg = requests.get(f"{API_URL}/messages/{msg_id}", headers=headers, timeout=10)
                        if full_msg.status_code == 200:
                            text = full_msg.json().get('text', '')
                            print(f"[{email}] Xat matni: {text[:200]!r}")

                            otp_code = _extract_otp_code(text)
                            if otp_code:
                                print(f"🎉 Yangi kod topildi: {otp_code}")
                                return otp_code
                            else:
                                print(f"[{email}] ⚠️ Bu xatdan 4 xonali kod topilmadi, keyingisini tekshiramiz...")
                    finally:
                        seen_ids.add(msg_id)
        except Exception as e:
            print(f"[{email}] OTP tekshirishda xato: {e}")

        time.sleep(5)

    print("⏳ Vaqt tugadi, kod kelmadi.")
    return None


# ==========================================
# YANGI QO'SHILGAN FUNKSIYA (TELEGRAM BOT UCHUN)
# ==========================================
def fetch_otp_from_mailtm(email_address):
    """
    Telegram guruhiga pochta tashlanganda tezkor 
    eng so'nggi xatni o'qib OTP qaytaradigan funksiya.
    """
    token = get_token(email_address)
    if not token:
        return "❌ Pochtaga kirib bo'lmadi. Email yoki parol xato bo'lishi mumkin!"
        
    headers = {"Authorization": f"Bearer {token}"}
    
    try:
        res = requests.get(f"{API_URL}/messages", headers=headers, timeout=10)
        if res.status_code == 200:
            messages = res.json().get('hydra:member', [])
            
            if not messages:
                return "📭 Hozircha xat kelmadi. 5-10 soniya kutib yana xuddi shu pochtani yuborib ko'ring."
            
            # Eng so'nggi xatni olamiz
            latest_msg_id = messages[0]['id']
            full_msg = requests.get(f"{API_URL}/messages/{latest_msg_id}", headers=headers, timeout=10)
            
            if full_msg.status_code == 200:
                text = full_msg.json().get('text', '')
                
                # Siz yozgan mukammal regex orqali kodni ajratamiz
                otp_code = _extract_otp_code(text)
                
                if otp_code:
                    return f"✅ Nusuk OTP Kod: {otp_code}"
                else:
                    return "⚠️ Xat kelgan, lekin ichidan 4 xonali Nusuk kodi topilmadi."
        
        return "❌ Xatlarni o'qishda xatolik yuz berdi."
    except Exception as e:
        return f"❌ Tizimda xatolik yuz berdi: {e}"