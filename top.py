import subprocess
from data.config import ADB_PATH

print("Ekranni o'qiyapman...")
result = subprocess.run([ADB_PATH, 'shell', 'dumpsys', 'window'], capture_output=True, text=True)

for line in result.stdout.split('\n'):
    if 'mCurrentFocus' in line:
        print("✅ NUSUKNING HAQIQIY NOMI:", line.strip())