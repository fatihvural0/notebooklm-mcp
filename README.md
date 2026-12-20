# NotebookLM MCP (API anahtarı gerekmez)

Claude'un Google **NotebookLM**'i (yeni adı Gemini Notebook) senin Google hesabınla kullanmasını sağlar. API anahtarı ve ücret yok; sınır, NotebookLM'in kendi kullanım sınırıdır.

*MCP, yapay zekâ uygulamasına yeni araçlar eklemenin yoludur.*

**Nasıl çalışır:** Bilgisayarında bu araca ayrılmış bir Chrome profili açılır (günlük kullandığın Chrome'a dokunmaz). O profilde Google'a bir kez sen giriş yaparsın. Sonra Claude siteyi ekran dışındaki bu pencereden kullanır.

## Neler yapar

| Araç | Ne yapar |
| --- | --- |
| `notebooklm_defterler` | Not defterlerini listeler |
| `notebooklm_kaynaklar` | Bir defterin kaynaklarını gösterir |
| `notebooklm_klonla` | Senin defterinin gizli kopyasını Claude için açar |
| `notebooklm_olustur` | Yeni defter açıp kaynak ekler (dosya, web ya da YouTube bağlantısı, metin) |
| `notebooklm_kaynak_ekle` | Claude'un defterine kaynak ekler |
| `notebooklm_sor` | Claude'un defterine soru sorar; cevap yalnız o kaynaklara dayanır |
| `notebooklm_devret` | Sohbet uzayınca aynı kaynaklarla yeni deftere geçer |
| `notebooklm_studyo` | Sesli özet, video, slayt, rapor, test, bilgi kartı, zihin haritası, infografik üretir |
| `notebooklm_studyo_listesi` | Üretilenleri listeler |
| `notebooklm_studyo_indir` | Üretileni bilgisayara indirir |
| `notebooklm_sil` | Yalnız Claude'un açtığı defteri kalıcı siler |
| `notebooklm_kapat` | Aracın açtığı Chrome'u kapatır |

**Senin defterlerin korunur:** Claude senin açtığın defterlerde yalnız listeye, kaynaklara ve üretilmiş çıktılara bakabilir. Soru sormak, kaynak eklemek, üretmek ve silmek yalnız kendi açtığı, adı `[Ajan] ` ile başlayan defterlerde çalışır. Senin defterinle çalışması gerekirse gizli kopyasını alır.

## Gerekenler

- Windows 10 ya da 11 (macOS ve Linux denenmedi)
- [Google Chrome](https://www.google.com/chrome/)
- [Python](https://www.python.org/downloads/) 3.10 ya da üstü: `winget install Python.Python.3.12`
- [Git](https://git-scm.com/download/win): `winget install Git.Git` (istemezsen bu sayfadaki **Code > Download ZIP** ile de indirebilirsin)
- Claude Code ya da Claude masaüstü uygulaması
- NotebookLM kullanabilen bir Google hesabı (hesabın dili fark etmez, araç siteyi Türkçe açar)

## Kurulum

PowerShell aç (Başlat menüsüne "PowerShell" yaz). Klasörü kalıcı duracağı bir yere indir:

```powershell
git clone https://github.com/fatihvural0/notebooklm-mcp.git
```

```powershell
cd notebooklm-mcp
```

Kurulumu çalıştır:

```powershell
powershell -ExecutionPolicy Bypass -File .\kur.ps1
```

1. Betik gerekli paketleri kurar.
2. Bir Chrome penceresi açılır. **Kendi Google hesabınla** gir, defter listesi görününce pencereyi kapat ve PowerShell'de Enter'a bas. Hesabında hiç not defteri yoksa kapatmadan önce orada bir tane oluştur.
3. Claude'u tamamen kapatıp yeniden aç.
4. Dene: "NotebookLM defterlerimi listele".

### Claude masaüstü uygulaması (claude komutu yoksa)

Betik sana eklenecek metni ekrana yazar. Uygulamada **Settings > Developer > Edit Config** ile açılan dosyaya ekle, kaydet, uygulamayı yeniden aç. Örnek:

```json
{
  "mcpServers": {
    "notebooklm": {
      "command": "C:\\Araclar\\notebooklm-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\Araclar\\notebooklm-mcp\\sunucu.py"]
    }
  }
}
```

Dosyada zaten `mcpServers` varsa yalnız içindeki `notebooklm` bölümünü ekle.

### Elle kurulum

```powershell
py -3 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
.\.venv\Scripts\python.exe giris.py
```

```powershell
claude mcp add notebooklm -s user '--' "$PWD\.venv\Scripts\python.exe" "$PWD\sunucu.py"
```

## Ayarlar (isteğe bağlı)

| Ortam değişkeni | Ne işe yarar | Varsayılan |
| --- | --- | --- |
| `NOTEBOOKLM_CIKTI` | İndirilenlerin klasörü | Masaüstü\NotebookLM |
| `NOTEBOOKLM_PORT` | Chrome'la konuşulan yerel kapı (port) | 9333 |
| `NOTEBOOKLM_CHROME` | Chrome'un yolu | Kendiliğinden bulunur |
| `NOTEBOOKLM_PROFIL` | Chrome profilinin klasörü | `profil/` |

Claude Code'da ayar, ekleme komutuna `-e AD=DEĞER` ile verilir.

## Sorun çıkarsa

- **"Google girişi yok ya da düşmüş"** ya da **"not defteri listesi açılmadı":** bu klasörde `.\.venv\Scripts\python.exe giris.py` çalıştır, giriş yap, pencereyi kapat.
- **"Chrome açılmadı":** port başka programda olabilir; `NOTEBOOKLM_PORT` ile başka sayı ver (örneğin 9444).
- **İş bekleyip duruyor:** yarıda kesilen bir işten kalan `.calisiyor` dosyasını sil.
- **Güncelleme:** `git pull`, sonra `kur.ps1`'i `-GirisAtla -KayitAtla` ile yeniden çalıştır.
- **Klasörü taşıdıysan:** `claude mcp remove notebooklm -s user`, sonra `kur.ps1`'i yeniden çalıştır.

## Gizlilik ve uyarı

- `profil/` klasörü **Google oturumunu** taşır. Kimseye gönderme, depoya ekleme (`.gitignore` içinde).
- `ajan-defterleri.json` Claude'un açtığı defterlerin kaydıdır, bilgisayarında kalır.
- Deftere eklediğin her belge Google'a yüklenir.
- Bu, Google'ın resmî aracı değildir. Google siteyi değiştirirse bazı işlemler çalışmayabilir (hata açıkça söylenir). Kullanım Google'ın kullanım şartlarına tabidir.
