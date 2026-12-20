"""Google hesabına bir kez elle giriş: otomasyonsuz, gerçek Chrome penceresi, bu araca ayrılmış profil.

    .venv\\Scripts\\python.exe giris.py
Açılan pencerede Google'a gir, NotebookLM defter listesi görününce pencereyi kapat.
"""
import subprocess

import tarayici

URL = "https://notebook.google.com/?hl=tr"

if __name__ == "__main__":
    tarayici.kapat()  # aracın açık bıraktığı pencere varsa kapat: giriş temiz Chrome'da yapılır
    tarayici.PROFIL.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([
        tarayici.chrome_yolu(), f"--user-data-dir={tarayici.PROFIL}", "--no-first-run", "--no-default-browser-check",
        "--password-store=basic", "--window-position=0,0", URL,
    ])
    print("Chrome açıldı: Google'a gir, NotebookLM defter listesi görününce pencereyi kapat.")
