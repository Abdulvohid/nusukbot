# utils/adb_commands.py
import subprocess
import time
from data.config import ADB_PATH

def get_connected_devices():
    try:
        result = subprocess.run([ADB_PATH, "devices"], capture_output=True, text=True)
        lines = result.stdout.strip().split('\n')[1:] 
        devices = []
        for line in lines:
            if 'device' in line and 'offline' not in line:
                device_id = line.split()[0]
                devices.append(device_id)
        return devices
    except Exception:
        return []

def adb_tap(device_id, x, y):
    subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "tap", str(x), str(y)])

def adb_input_text(device_id, text):
    safe_text = str(text).replace(" ", "%s")
    subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "text", safe_text])

def adb_keyevent(device_id, keycode):
    subprocess.run([ADB_PATH, "-s", device_id, "shell", "input", "keyevent", str(keycode)])

def force_stop_app(device_id, package_name):
    subprocess.run([ADB_PATH, "-s", device_id, "shell", "am", "force-stop", package_name], capture_output=True)

def clear_app_data(device_id, package_name):
    subprocess.run([ADB_PATH, "-s", device_id, "shell", "pm", "clear", package_name], capture_output=True)

def is_app_in_foreground(device_id, package_name):
    """Ilova haqiqatda ekranda ochiqligini tekshiradi (2 xil usul bilan, ishonchliroq)"""
    try:
        result = subprocess.run(
            [ADB_PATH, "-s", device_id, "shell", "dumpsys", "window", "windows"],
            capture_output=True, text=True, timeout=3
        )
        for line in result.stdout.splitlines():
            if ("mCurrentFocus" in line or "mFocusedApp" in line) and package_name in line:
                return True
    except Exception:
        pass

    # Zaxira usul: ba'zi qurilma/emulyatorlarda "dumpsys window windows" kerakli
    # mCurrentFocus/mFocusedApp qatorini bermasligi mumkin. Aynan shu holatda
    # start_app() ilova aslida ochilgan bo'lsa ham buni "muvaffaqiyatsiz" deb hisoblab,
    # bir nechta paket nomini behuda qayta-qayta ochishga urinib, o'nlab soniya
    # (kuzatilgan holatda ~1 daqiqagacha) vaqt yo'qotgan edi.
    try:
        result = subprocess.run(
            [ADB_PATH, "-s", device_id, "shell", "dumpsys", "activity", "activities"],
            capture_output=True, text=True, timeout=3
        )
        for line in result.stdout.splitlines():
            if ("mResumedActivity" in line or "topResumedActivity" in line or "mFocusedActivity" in line) and package_name in line:
                return True
    except Exception:
        pass

    return False

def get_installed_package(device_id, candidate_packages):
    """
    Bir nechta nomzod paket nomidan qaysi biri qurilmada haqiqatda o'rnatilganini
    BITTA 'pm list packages' so'rovi bilan aniqlaydi. Shu orqali start_app()
    mavjud bo'lmagan paket nomlarini to'liq retries bilan (har biri ~10-13s)
    behuda urinib, vaqt yo'qotmaydi.
    """
    try:
        result = subprocess.run(
            [ADB_PATH, "-s", device_id, "shell", "pm", "list", "packages"],
            capture_output=True, text=True, timeout=5
        )
        installed = result.stdout
        for pkg in candidate_packages:
            if pkg in installed:
                return pkg
    except Exception:
        pass
    return None

def get_launcher_activity(device_id, package_name):
    """Ilovaning asosiy (launcher) activity nomini topadi -> 'pkg/.Activity'"""
    try:
        result = subprocess.run(
            [ADB_PATH, "-s", device_id, "shell", "cmd", "package", "resolve-activity", "--brief", package_name],
            capture_output=True, text=True, timeout=2
        )
        for line in result.stdout.splitlines():
            line = line.strip()
            if "/" in line and "No activity" not in line:
                return line
    except Exception:
        pass
    return None

def start_app(device_id, package_name, retries=3):
    """Ilovani ochadi: avval aniq (explicit) activity orqali, muvaffaqiyatsiz bo'lsa monkey bilan, natijani tasdiqlab qayta urinadi"""
    activity = get_launcher_activity(device_id, package_name)
    for attempt in range(retries):
        if activity:
            subprocess.run(
                [ADB_PATH, "-s", device_id, "shell", "am", "start", "-n", activity],
                capture_output=True, timeout=2
            )
        else:
            subprocess.run(
                [ADB_PATH, "-s", device_id, "shell", "monkey", "-p", package_name, 
                 "-c", "android.intent.category.LAUNCHER", "1"],
                capture_output=True, timeout=2
            )
        time.sleep(2.5)
        
        # Haqiqatda ochildimi yo'qmi tekshiramiz
        if is_app_in_foreground(device_id, package_name):
            return True
            
    return False