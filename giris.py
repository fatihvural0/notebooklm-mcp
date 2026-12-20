"""Google hesabına bir kez elle giriş: otomasyonsuz, gerçek Chrome penceresi, bu araca ayrılmış profil.

    .venv\\Scripts\\python.exe giris.py
Açılan pencerede Google'a gir, NotebookLM defter listesi görününce pencereyi kapat.
"""
import subprocess

import tarayici

# doğrudan Google giriş ekranı; girişten sonra NotebookLM açılır (girişsiz NotebookLM yalnız tanıtım sayfası gösterir)
URL = "https://accounts.google.com/ServiceLogin?hl=tr&continue=https%3A%2F%2Fnotebook.google.com%2F%3Fhl%3Dtr"

if __name__ == "__main__":
    tarayici.kapat()  # aracın açık bıraktığı pencere varsa kapat: giriş temiz Chrome'da yapılır
    tarayici.PROFIL.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([
        tarayici.chrome_yolu(), f"--user-data-dir={tarayici.PROFIL}", "--no-first-run", "--no-default-browser-check",
        "--password-store=basic", "--window-position=0,0", URL,
    ])
    print("Chrome açıldı: Google'a gir, NotebookLM defter listesi görününce pencereyi kapat.")
