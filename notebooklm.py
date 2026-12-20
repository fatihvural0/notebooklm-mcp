"""NotebookLM (yeni adı Gemini Notebook, notebook.google.com) işleri: API anahtarı yok, site kullanıcının kendi Google
hesabıyla kendi üzerinden kullanılır. Chrome bu araca ayrılmış profille açılır (giriş bir kez `giris.py` ile);
işler tek kilitle sıraya girer.

AJAN DEFTERLERİ: ajan kullanıcının defterlerine yazmaz, soru sormaz, Stüdyo çıktısı üretmez, silmez. Bu işler yalnız
ajanın açtığı defterlerde çalışır: başlık "[Ajan] " ile başlar, kimlik yerel kayıttadır (`ajan-defterleri.json`) ve
sitede "Ajan defterleri" koleksiyonuna konur. Kullanıcının bir defteri gerekirse sitenin "Not defterini kopyalayın"
seçeneğiyle gizli kopyası alınır (kaynaklar ve Stüdyo öğeleri gelir, sohbet geçmişi gelmez); kopya ajan defteri olur.
Defterin sohbeti şişince aynı yolla " · 2", " · 3" alt defterine devredilir; eski adla gelen istek en yeni alt
deftere gider.

Sayfa Türkçe arayüzle sürülür (düğme adları: "Kaynak ekle", "Hemen oluştur", "İndir"...). Arayüz değişirse
hata açıkça döner, sessizce yanlış sonuç verilmez.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from pathlib import Path

from oturum import oturum

KOK_URL = "https://notebook.google.com/"
DIL = "?hl=tr"   # düğmeler Türkçe adlarıyla bulunur: hesabın dili ne olursa olsun arayüz Türkçe açılır


def _masaustu() -> Path:
    """Masaüstü klasörü (OneDrive'a taşınmışsa da doğru yer)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as a:
            return Path(os.path.expandvars(winreg.QueryValueEx(a, "Desktop")[0]))
    except (ImportError, OSError):
        return Path.home() / "Desktop"


# indirilenlerin klasörü (NOTEBOOKLM_CIKTI ortam değişkeniyle değiştirilebilir)
CIKTI = Path(os.environ.get("NOTEBOOKLM_CIKTI") or _masaustu() / "NotebookLM")
HAZIR_SN = 45
KIMLIK_RE = re.compile(r"/notebook/([0-9a-f-]{36})")

STUDYO = {   # araç adı -> Stüdyo kutusunun etiketi
    "sesli_ozet": "Sesli Özet", "video": "Videolu Özet", "slayt": "Slayt Sunusu", "zihin_haritasi": "Zihin Haritası",
    "rapor": "Raporlar", "bilgi_kartlari": "Bilgi kartları", "test": "Test", "infografik": "İnfografik",
    "cizgi_roman": "Çizgi Romanlar",
}
INEN = {"sesli_ozet", "video", "slayt", "infografik", "cizgi_roman"}   # sonucu dosya olarak inenler

ONEK = "[Ajan] "                     # ajan defterinin başlık öneki
KOLEKSIYON = "Ajan defterleri"       # ana sayfada ajan defterlerinin toplandığı koleksiyon
KAYIT = Path(__file__).parent / "ajan-defterleri.json"
DEVIR_ESIK = 40   # defterde bu kadar sohbet balonu (soru + cevap) birikince yeni soru alt deftere gider


class NotebookHatasi(RuntimeError):
    pass


# ------------------------------------------------------------------ yardımcılar

async def _bekle(page, kosul_js: str, sn: float, aralik_ms: int = 700):
    son = time.monotonic() + sn
    while time.monotonic() < son:
        try:
            deger = await page.evaluate(kosul_js)
        except Exception:
            deger = None
        if deger:
            return deger
        await page.wait_for_timeout(aralik_ms)
    return None


async def _defter_hazir(page) -> None:
    if not await _bekle(page, "document.querySelectorAll('textarea.query-box-input').length", HAZIR_SN):
        if "accounts.google.com" in page.url:
            raise NotebookHatasi("Google girişi yok ya da düşmüş: giris.py ile profile gir (README)")
        raise NotebookHatasi(f"not defteri sayfası açılmadı ({page.url})")
    await page.wait_for_timeout(1200)


async def _liste_gorunumu(page) -> None:
    """Satırlar yalnız liste görünümünde var: kart görünümü açıksa listeye geç."""
    await page.wait_for_timeout(1500)
    if await page.evaluate("document.querySelectorAll('tr[data-testid=notebook-row]').length"):
        return
    dugme = page.locator('button[aria-label="Liste görünümü"]')
    if await dugme.count():
        await dugme.first.click()
        await page.wait_for_timeout(1500)


async def _ana_sayfa(page) -> None:
    await page.goto(KOK_URL + DIL, wait_until="domcontentloaded")
    satir_js = "document.querySelectorAll('a.project-table-title, [data-testid=notebook-row]').length"
    # site son açık sekmeyi hatırlar (ör. Koleksiyonlar): satır gelmezse "Tümü" sekmesine geç
    if not await _bekle(page, satir_js, 12):
        tumu = page.get_by_role("tab", name="Tümü")
        if await tumu.count():
            await tumu.first.click()
        await _liste_gorunumu(page)
    if not await _bekle(page, satir_js, HAZIR_SN):
        if "accounts.google.com" in page.url:
            raise NotebookHatasi("Google girişi yok ya da düşmüş: giris.py ile profile gir (README)")
        raise NotebookHatasi("not defteri listesi açılmadı (giris.py ile giriş yapıldı mı? README)")


async def _liste(page) -> list[dict]:
    await _ana_sayfa(page)
    # "Tümü" yalnız son 10 defteri ve sitenin öne çıkardığı başkalarının defterlerini gösterir; "Not defterlerim"
    # sekmesi (varsa) kullanıcının bütün defterlerini verir
    benim = page.get_by_role("tab", name="Not defterlerim")
    try:   # sekme sayfadan birkaç saniye sonra gelir
        await benim.first.wait_for(timeout=12000)
    except Exception:  # noqa: BLE001  sekme yoksa "Tümü" listesiyle devam
        pass
    if await benim.count():
        await benim.first.click()
        await page.wait_for_timeout(2500)
        await _liste_gorunumu(page)
        onceki = -1
        for _ in range(10):   # uzun liste kaydırdıkça gelir
            n = await page.evaluate("document.querySelectorAll('tr[data-testid=notebook-row]').length")
            if n == onceki:
                break
            onceki = n
            await page.mouse.wheel(0, 6000)
            await page.wait_for_timeout(1000)
    return await page.evaluate("""[...document.querySelectorAll('tr[data-testid=notebook-row]')].map(r => {
        const a = r.querySelector('a.project-table-title');
        const h = c => (r.querySelector(c)?.innerText || '').trim();
        return {baslik: a ? a.title : '', kimlik: a ? (a.getAttribute('href').match(/[0-9a-f-]{36}/) || [''])[0] : '',
                kaynak: h('.cdk-column-numSources'), olusturma: h('.cdk-column-createdTime') ||
                [...r.querySelectorAll('td')].map(t => t.innerText.trim())[2] || ''};
    }).filter(x => x.kimlik)""")


async def _ac(page, defter: str) -> dict:
    """Not defterini kimlik, bağlantı ya da başlığın bir parçasıyla açar."""
    m = KIMLIK_RE.search(defter or "") or re.fullmatch(r"[0-9a-f-]{36}", (defter or "").strip())
    if m:
        kimlik = m.group(1) if m.re is KIMLIK_RE else m.group(0)
    else:
        aranan = (defter or "").strip().casefold()
        adaylar = [d for d in await _liste(page) if aranan and aranan in d["baslik"].casefold()]
        tam = [d for d in adaylar if d["baslik"].casefold() == aranan]
        if tam:
            adaylar = tam
        if not adaylar:
            raise NotebookHatasi(f"'{defter}' adlı not defteri yok (notebooklm_defterler ile bak)")
        if len(adaylar) > 1:
            raise NotebookHatasi("birden çok not defteri eşleşti: " + "; ".join(
                f"{d['baslik']} ({d['kimlik']})" for d in adaylar[:6]) + " — kimlikle ver")
        kimlik = adaylar[0]["kimlik"]
    # her iş sayfayı baştan yükler: önceki işten açık kalan pencere ya da görüntüleyici kalmaz
    await page.goto(f"{KOK_URL}notebook/{kimlik}{DIL}", wait_until="domcontentloaded")
    await _defter_hazir(page)
    await _katmanlari_kapat(page)
    await _bekle(page, "document.querySelector('input.title-input')?.value", 15, 300)
    return {"kimlik": kimlik, "baslik": await _baslik(page), "url": f"{KOK_URL}notebook/{kimlik}"}


async def _katmanlari_kapat(page) -> None:
    """Önceki işten açık kalan pencere ya da menü yeni tıklamayı engellemesin."""
    for _ in range(4):
        if not await page.evaluate("document.querySelectorAll('.cdk-overlay-backdrop, mat-dialog-container').length"):
            return
        kapat = page.locator('mat-dialog-container button[aria-label="Kapat"], '
                             'mat-dialog-container button[aria-label="İletişim kutusunu kapat"]')
        if await kapat.count():
            try:
                await kapat.first.click(timeout=2000)
            except Exception:
                await page.keyboard.press("Escape")
        else:
            await page.keyboard.press("Escape")
        await page.wait_for_timeout(600)


async def _baslik(page) -> str:
    try:
        return (await page.evaluate("document.querySelector('input.title-input')?.value || "
                                    "document.querySelector('.title-label-inner')?.innerText || "
                                    "document.title.replace(/ - Gemini Notebook$/, '').replace(/^Gemini Notebook$/, '')"
                                    "")).strip()
    except Exception:
        return ""


async def _kaynak_adlari(page) -> list[str]:
    return await page.evaluate("""[...document.querySelectorAll('.source-stretched-button')]
        .map(b => (b.getAttribute('aria-label') || b.innerText || '').trim()).filter(Boolean)""")


async def _kaynak_penceresi(page) -> None:
    if not await page.evaluate("document.querySelectorAll('mat-dialog-container').length"):
        await page.locator('button[aria-label="Kaynak ekle"]').first.click(timeout=10000)
    if not await _bekle(page, "document.querySelector('mat-dialog-container button.source-ac, "
                              "mat-dialog-container [class*=source-ac]') ? 1 : "
                              "[...document.querySelectorAll('mat-dialog-container button')].some("
                              "b => b.innerText.includes('Dosya yükle'))", 10):
        raise NotebookHatasi("kaynak ekleme penceresi açılmadı")


async def _kaynak_bekle(page, onceki: int, sn: float = 180) -> int:
    """Pencere kapanıp kaynak sayısı artana ve yükleme dönen simgesi bitene kadar."""
    js = f"""(() => {{
        const n = document.querySelectorAll('.source-stretched-button').length;
        const yukleniyor = document.querySelectorAll('mat-progress-spinner, .source-loading, [class*=loading-spinner]').length;
        return n > {onceki} && !document.querySelector('mat-dialog-container') && !yukleniyor ? n : 0;
    }})()"""
    n = await _bekle(page, js, sn, 1000)
    if not n:
        hata = await page.evaluate("(document.querySelector('mat-dialog-container mat-error, .mat-mdc-snack-bar-label')"
                                   "?.innerText || '').trim()")
        raise NotebookHatasi("kaynak eklenemedi" + (f": {hata}" if hata else " (süre doldu)"))
    return n


async def _kaynaklari_ekle(page, dosyalar: list[str] | None, urller: list[str] | None,
                           metin: str | None) -> list[str]:
    eklenen = []
    for yol in dosyalar or ():
        p = Path(yol)
        if not p.is_file():
            raise NotebookHatasi(f"dosya yok: {yol}")
        onceki = len(await _kaynak_adlari(page))
        await _kaynak_penceresi(page)
        async with page.expect_file_chooser(timeout=15000) as fc:
            await page.locator('mat-dialog-container button:has-text("Dosya yükle")').first.click()
        await (await fc.value).set_files(str(p))
        await _kaynak_bekle(page, onceki, 600)
        eklenen.append(p.name)
    if urller:
        onceki = len(await _kaynak_adlari(page))
        await _kaynak_penceresi(page)
        await page.locator('mat-dialog-container button:has-text("Web siteleri")').first.click()
        kutu = page.locator('mat-dialog-container textarea, mat-dialog-container input[type=url]').first
        await kutu.wait_for(timeout=10000)
        await kutu.fill("\n".join(urller))
        await page.wait_for_timeout(400)
        await page.locator('mat-dialog-container button:has-text("Ekle")').last.click()
        await _kaynak_bekle(page, onceki, 300)
        eklenen.extend(urller)
    if metin:
        onceki = len(await _kaynak_adlari(page))
        await _kaynak_penceresi(page)
        await page.locator('mat-dialog-container button:has-text("Kopyalanan metin")').first.click()
        kutu = page.locator('mat-dialog-container textarea').last
        await kutu.wait_for(timeout=10000)
        await kutu.fill(metin)
        await page.wait_for_timeout(400)
        await page.locator('mat-dialog-container button:has-text("Ekle")').last.click()
        await _kaynak_bekle(page, onceki, 180)
        eklenen.append("yapıştırılan metin")
    return eklenen


# ------------------------------------------------------------------ ajan defterleri (koruma)

def _kayit() -> dict:
    try:
        k = json.loads(KAYIT.read_text(encoding="utf-8"))
        if isinstance(k, dict) and isinstance(k.get("defterler"), dict):
            return k
    except (OSError, ValueError):
        pass
    return {"defterler": {}}


def _kayit_yaz(k: dict) -> None:
    gecici = KAYIT.with_suffix(".tmp")
    gecici.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(gecici, KAYIT)


def _kayda_ekle(kimlik: str, baslik: str, **ek) -> None:
    k = _kayit()
    k["defterler"][kimlik] = {"baslik": baslik, "olusturma": time.strftime("%Y-%m-%dT%H:%M:%S"),
                              **{a: v for a, v in ek.items() if v}}
    _kayit_yaz(k)


def _kimlik_coz(defter: str) -> str | None:
    m = KIMLIK_RE.search(defter or "") or re.fullmatch(r"[0-9a-f-]{36}", (defter or "").strip())
    if not m:
        return None
    return m.group(1) if m.re is KIMLIK_RE else m.group(0)


def _onekli(baslik: str) -> str:
    baslik = (baslik or "").strip()
    return baslik if baslik.startswith(ONEK.strip()) else ONEK + (baslik or "Ajan defteri")


KULLANICININ = ("bu defter kullanıcının (ajan kaydında yok): soru, kaynak ekleme, Stüdyo ve silme yalnız ajan "
                "defterlerinde çalışır. Önce notebooklm_klonla ile gizli kopyasını al, işi kopyada yap.")


def ajan_kimligi(defter: str) -> str:
    """Ajan defterinin kimliği (devredildiyse en yeni alt defter). Kullanıcının defteri ya da bilinmeyen ad: hata."""
    k = _kayit()["defterler"]
    kimlik = _kimlik_coz(defter)
    if kimlik is None:
        aranan = (defter or "").strip().casefold()
        if not aranan:
            raise NotebookHatasi("defter verilmedi")
        adaylar = [i for i, d in k.items() if aranan in d.get("baslik", "").casefold()]
        tam = [i for i in adaylar if k[i].get("baslik", "").casefold() in (aranan, (ONEK + aranan).casefold())]
        adaylar = tam or adaylar
        kokler = {i for i in adaylar if not k[i].get("ust") or k[i]["ust"] not in adaylar}   # zincirin başı
        if not adaylar:
            raise NotebookHatasi(f"'{defter}' adlı ajan defteri yok. " + KULLANICININ)
        if len(kokler) > 1:
            raise NotebookHatasi("birden çok ajan defteri eşleşti: " + "; ".join(
                f"{k[i]['baslik']} ({i})" for i in sorted(kokler)[:6]) + " — kimlikle ver")
        kimlik = next(iter(kokler)) if kokler else adaylar[0]
    if kimlik not in k:
        raise NotebookHatasi(KULLANICININ)
    gorulen = {kimlik}
    while k[kimlik].get("devir") in k and k[kimlik]["devir"] not in gorulen:   # alt deftere devredildiyse
        kimlik = k[kimlik]["devir"]
        gorulen.add(kimlik)
    return kimlik


async def _ajan_ac(page, defter: str) -> dict:
    kimlik = ajan_kimligi(defter)
    bilgi = await _ac(page, kimlik)
    if not bilgi["baslik"].startswith(ONEK.strip()):
        raise NotebookHatasi(f"kayıttaki defterin başlığı '{ONEK.strip()}' ile başlamıyor ({bilgi['baslik']}); "
                             "kullanıcının defteri olabilir, dokunulmadı")
    return bilgi


async def _sohbet_boyu(page, sabit_sn: float = 3.0, en_cok_sn: float = 12.0) -> int:
    """Sohbet balonu sayısı (soru + cevap). Geçmiş sayfa açıldıktan ~2 sn sonra yüklenir: sayı `sabit_sn` boyunca
    değişmeyene kadar beklenir (erken sayılırsa eski cevap yeni sanılır)."""
    js = "document.querySelectorAll('.message-text-content').length"
    t0 = time.monotonic()
    son, son_degisim = await page.evaluate(js), time.monotonic()
    while time.monotonic() - t0 < en_cok_sn:
        await page.wait_for_timeout(500)
        n = await page.evaluate(js)
        if n != son:
            son, son_degisim = n, time.monotonic()
        elif time.monotonic() - son_degisim >= sabit_sn:
            break
    return son


async def _kopyala(page, baslik: str) -> str:
    """Açık defterin gizli kopyasını alır (sitenin kendi seçeneği). Döner: kopyanın kimliği."""
    eski = _kimlik_coz(page.url)
    await _katmanlari_kapat(page)
    await page.locator('button[aria-label="Not defteri yapılandırması"]').first.click(timeout=10000)
    await page.wait_for_timeout(800)
    await page.locator('.cdk-overlay-pane button:has-text("Not defterini kopyalayın")').first.click(timeout=10000)
    kutu = page.locator("mat-dialog-container input").first
    await kutu.wait_for(timeout=10000)
    await kutu.fill(baslik)
    await page.wait_for_timeout(400)
    await page.locator('mat-dialog-container button:has-text("Oluştur")').last.click()
    js = f"""(() => {{ const m = location.pathname.match(/notebook\\/([0-9a-f-]{{36}})/);
                     return m && m[1] !== '{eski}' ? m[1] : ''; }})()"""
    yeni = await _bekle(page, js, 120, 1000)
    if not yeni:
        # sayfa kopyaya geçmediyse listede başlıkla bul
        bulunan = [d for d in await _liste(page) if d["baslik"] == baslik and d["kimlik"] != eski]
        if len(bulunan) != 1:
            raise NotebookHatasi("kopya oluşturulamadı ya da bulunamadı")
        yeni = bulunan[0]["kimlik"]
        await page.goto(f"{KOK_URL}notebook/{yeni}{DIL}", wait_until="domcontentloaded")
    await _defter_hazir(page)
    return yeni


async def _koleksiyona_ekle(page, kimlik: str) -> str | None:
    """Ajan defterini ana sayfadaki "Ajan defterleri" koleksiyonuna koyar. Döner: uyarı ya da None."""
    try:
        await _ana_sayfa(page)
        satir = page.locator(f'tr[data-testid=notebook-row]:has(a[href*="{kimlik}"])').first
        if not await satir.count():
            return "defter ana sayfanın son kullanılanlar listesinde yok; koleksiyona eklenmedi"
        await satir.locator('button[aria-label="Proje işlemleri"], button:has-text("more_vert")').first.click()
        await page.wait_for_timeout(800)
        await page.locator('.cdk-overlay-pane button:has-text("Koleksiyona ekle")').first.click()
        await page.wait_for_timeout(1800)
        var = page.locator(f'mat-dialog-container :is(mat-checkbox, [role=checkbox], [role=option], label, '
                           f'button, li):has-text("{KOLEKSIYON}")')
        if await var.count():
            await var.first.click()
            await page.wait_for_timeout(600)
            await page.locator('mat-dialog-container button:has-text("Kaydet")').last.click()
        else:
            await page.locator('mat-dialog-container button:has-text("Yeni oluştur")').first.click()
            await page.wait_for_timeout(1200)
            await page.locator("mat-dialog-container input").first.fill(KOLEKSIYON)
            await page.wait_for_timeout(2000)
            await page.locator('mat-dialog-container button:has-text("Oluştur")').last.click()
        if not await _bekle(page, "!document.querySelector('mat-dialog-container')", 15):
            await _katmanlari_kapat(page)
            return "koleksiyon penceresi kapanmadı; koleksiyona eklenmemiş olabilir"
        return None
    except Exception as e:  # noqa: BLE001  koleksiyon yalnız düzen: asıl işi bozmaz
        await _katmanlari_kapat(page)
        return f"koleksiyona eklenemedi: {type(e).__name__}: {str(e)[:160]}"


def _devir_adi(baslik: str) -> str:
    m = re.fullmatch(r"(.*) · (\d+)", baslik.strip())
    return f"{m.group(1)} · {int(m.group(2)) + 1}" if m else f"{baslik.strip()} · 2"


async def _devret(page, bilgi: dict) -> dict:
    """Açık ajan defterinin kopyasını alt defter olarak açar (aynı kaynaklar, boş sohbet)."""
    yeni_ad = _devir_adi(bilgi["baslik"])
    yeni = await _kopyala(page, yeni_ad)
    k = _kayit()
    eski = k["defterler"].get(bilgi["kimlik"], {})
    eski["devir"] = yeni
    k["defterler"][bilgi["kimlik"]] = eski
    k["defterler"][yeni] = {"baslik": yeni_ad, "olusturma": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            "ust": bilgi["kimlik"], **({"kaynak": eski["kaynak"]} if eski.get("kaynak") else {})}
    _kayit_yaz(k)
    uyari = await _koleksiyona_ekle(page, yeni)
    return {"kimlik": yeni, "baslik": yeni_ad, "url": f"{KOK_URL}notebook/{yeni}", "ust": bilgi["kimlik"],
            **({"uyari": uyari} if uyari else {})}


# ------------------------------------------------------------------ araçlar

async def defterler() -> list[dict]:
    async with oturum() as page:
        satirlar = await _liste(page)
    k = _kayit()["defterler"]
    for d in satirlar:   # ajan: ajanın kendi defteri; gerisi kullanıcının (yalnız okunur)
        d["ajan"] = d["kimlik"] in k and d["baslik"].startswith(ONEK.strip())
        if d["ajan"] and k[d["kimlik"]].get("devir"):
            d["devredildi"] = k[d["kimlik"]]["devir"]
    return satirlar


async def kaynaklar(defter: str) -> dict:
    async with oturum() as page:
        bilgi = await _ac(page, defter)
        return dict(bilgi, kaynaklar=await _kaynak_adlari(page))


async def olustur(baslik: str | None = None, dosyalar: list[str] | None = None, urller: list[str] | None = None,
                  metin: str | None = None) -> dict:
    async with oturum() as page:
        await _ana_sayfa(page)
        await page.get_by_role("button", name="Yeni not defteri").first.click()
        kimlik = await _bekle(page, "(location.pathname.match(/notebook\\/([0-9a-f-]{36})/) || [])[1] || ''", 60)
        if not kimlik:
            raise NotebookHatasi("yeni not defteri açılmadı")
        await _defter_hazir(page)
        # kayıt hemen: kaynak eklerken hata çıksa da defter ajanındır (silinebilir, kullanıcının sanılmaz)
        _kayda_ekle(kimlik, _onekli(baslik or ""))
        eklenen = await _kaynaklari_ekle(page, dosyalar, urller, metin)
        if not baslik:
            await page.wait_for_timeout(3000)   # site kaynaktan kendi başlığını verir; önek onun önüne gelir
        ad = _onekli(baslik or await _baslik(page))
        kutu = page.locator("input.title-input").first
        await kutu.click()
        await kutu.fill(ad)
        await kutu.press("Enter")
        await page.wait_for_timeout(1500)
        if await page.evaluate("document.querySelectorAll('mat-dialog-container').length"):
            await page.keyboard.press("Escape")
        _kayda_ekle(kimlik, ad)
        sonuc = {"kimlik": kimlik, "url": f"{KOK_URL}notebook/{kimlik}", "baslik": await _baslik(page),
                 "eklenen": eklenen, "kaynaklar": await _kaynak_adlari(page)}
        uyari = await _koleksiyona_ekle(page, kimlik)
        return dict(sonuc, **({"uyari": uyari} if uyari else {}))


async def klonla(defter: str, baslik: str | None = None) -> dict:
    """Kullanıcının defterinin gizli kopyasını ajan defteri olarak açar. Asıl deftere hiçbir şey yazılmaz: yalnız açılır
    ve sitenin "Not defterini kopyalayın" seçeneği kullanılır (kaynaklar ve Stüdyo öğeleri gelir, sohbet gelmez)."""
    async with oturum() as page:
        asil = await _ac(page, defter)
        ad = _onekli(baslik or asil["baslik"])
        yeni = await _kopyala(page, ad)
        _kayda_ekle(yeni, ad, kaynak=asil["kimlik"])
        kaynaklar_ = await _kaynak_adlari(page)
        uyari = await _koleksiyona_ekle(page, yeni)
        return {"kimlik": yeni, "url": f"{KOK_URL}notebook/{yeni}", "baslik": ad, "kaynak_defter": asil,
                "kaynaklar": kaynaklar_, **({"uyari": uyari} if uyari else {})}


async def devret(defter: str) -> dict:
    """Ajan defterini aynı kaynaklarla yeni alt deftere devreder (sohbet şişince); sonraki işler alt defterde."""
    async with oturum() as page:
        bilgi = await _ajan_ac(page, defter)
        return await _devret(page, bilgi)


async def kaynak_ekle(defter: str, dosyalar: list[str] | None = None, urller: list[str] | None = None,
                      metin: str | None = None) -> dict:
    if not (dosyalar or urller or metin):
        raise NotebookHatasi("eklenecek kaynak verilmedi (dosyalar, urller ya da metin)")
    async with oturum() as page:
        bilgi = await _ajan_ac(page, defter)
        eklenen = await _kaynaklari_ekle(page, dosyalar, urller, metin)
        return dict(bilgi, eklenen=eklenen, kaynaklar=await _kaynak_adlari(page))


CEVAP_JS = """(() => {
    const hepsi = [...document.querySelectorAll('.message-text-content')];
    const son = hepsi[hepsi.length - 1];
    if (!son) return {n: 0, metin: '', bitti: false};
    const kopya = son.cloneNode(true);
    kopya.querySelectorAll('[class*=thought], [class*=thinking], mat-expansion-panel, mat-accordion').forEach(e => e.remove());
    kopya.querySelectorAll('button.citation-marker').forEach(e => { e.textContent = '[' + e.innerText.trim() + ']'; });
    const kart = son.closest('mat-card, .chat-message, chat-message') || son.parentElement;
    const bitti = !!(kart && kart.querySelector('button[aria-label*="kopyala" i], button[aria-label*="Notlara kaydet"]'));
    return {n: hepsi.length, metin: kopya.innerText.trim(), bitti};
})()"""


async def sor(defter: str, soru: str, sure: int = 300) -> dict:
    async with oturum() as page:
        bilgi = await _ajan_ac(page, defter)
        devir = None
        onceki = await _sohbet_boyu(page)   # geçmiş yerleşince sayılır
        if onceki >= DEVIR_ESIK:   # sohbet şişti: aynı kaynaklarla alt deftere geç
            devir = await _devret(page, bilgi)
            bilgi = await _ajan_ac(page, devir["kimlik"])
            onceki = await _sohbet_boyu(page)
        kutu = page.locator("textarea.query-box-input").first
        await kutu.click()
        await kutu.fill(soru)
        await page.wait_for_timeout(300)
        await kutu.press("Enter")
        son, ayni, t0 = None, 0, time.monotonic()
        while time.monotonic() - t0 < sure:
            await page.wait_for_timeout(1500)
            c = await page.evaluate(CEVAP_JS)
            if c["n"] <= onceki or not c["metin"]:
                continue
            ayni = ayni + 1 if c["metin"] == son else 0
            son = c["metin"]
            if c["bitti"] and ayni >= 2:
                break
        else:
            if not son:
                raise NotebookHatasi("cevap gelmedi (süre doldu)")
        metin = re.sub(r"^\s*Thoughts\s*\n?(expand_more|expand_less)?\s*", "", son or "").strip()
        return dict(bilgi, soru=soru, cevap=metin, **({"devredildi": devir} if devir else {}),
                    not_="cevaptaki sayılar kaynak atıflarıdır; sohbet ajan defterinin geçmişinde kalır")


async def _studyo_ogeleri(page) -> list[dict]:
    # sayfa açılınca Stüdyo listesi sorgu kutusundan sonra gelir: liste ya da "boş" yazısı görünene kadar bekle
    await _bekle(page, "document.querySelectorAll('artifact-library-item').length || "
                       "document.body.innerText.includes('Studio çıktısı buraya kaydedilir')", 20)
    return await page.evaluate("""[...document.querySelectorAll('artifact-library-item')].map(e => {
        const b = e.querySelector('[data-testid=artifact-item]');
        return {baslik: (e.querySelector('[data-testid=artifact-title]')?.innerText || '').trim(),
                uretiliyor: b ? b.getAttribute('data-generating') === 'true' || /oluşturuluyor/i.test(e.innerText) : false,
                tur: b ? b.getAttribute('data-artifact-type') : null,
                metin: e.innerText.replace(/\\s+/g, ' ').trim().slice(0, 200)};
    })""")


async def _indir(page, oge, klasor: Path, sn: int = 300) -> Path:
    klasor.mkdir(parents=True, exist_ok=True)
    cdp = await page.context.new_cdp_session(page)
    await cdp.send("Browser.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(klasor),
                                                   "eventsEnabled": True})
    await oge.hover()
    await oge.locator('button:has-text("more_vert")').first.click()
    await page.wait_for_timeout(800)
    async with page.expect_download(timeout=sn * 1000) as d:
        await page.locator('.cdk-overlay-pane button:has-text("İndir"), .cdk-overlay-pane [role=menuitem]:has-text("İndir")').first.click()
    ad = (await d.value).suggested_filename
    hedef = klasor / ad
    son = time.monotonic() + sn
    while time.monotonic() < son:   # Chrome doğrudan klasöre yazar; bitince .crdownload kalkar
        if hedef.exists() and not (klasor / (ad + ".crdownload")).exists() and hedef.stat().st_size > 0:
            return hedef
        await asyncio.sleep(0.5)
    raise NotebookHatasi(f"indirme bitmedi: {ad}")


def _uygulama_md(veri: dict, baslik: str = "") -> str:
    """Test ve bilgi kartı verisini (çerçevedeki data-app-data JSON'u) okunur Markdown'a çevirir."""
    md = [f"# {baslik}", ""] if baslik else []
    if "flashcards" in veri:
        def blok(x):
            return " ".join(b.get("content", "") for b in (x or {}).get("flashcardContentBlock", [])).strip()
        for n, k in enumerate(veri["flashcards"], 1):
            md += [f"**{n}. {blok(k.get('f'))}**", "", f"> {blok(k.get('b'))}", ""]
    if "quiz" in veri:
        harf, anahtar = "ABCDEFGH", []
        for n, q in enumerate(veri["quiz"], 1):
            md += [f"**{n}. {q.get('question', '')}**", ""]
            secenek = q.get("answerOptions", [])
            md += [f"- {h}) {o.get('text', '')}" for h, o in zip(harf, secenek)]
            if q.get("hint"):
                md += ["", f"*İpucu:* {q['hint']}"]
            md.append("")
            for h, o in zip(harf, secenek):
                if o.get("isCorrect"):
                    anahtar += [f"**{n}. Doğru cevap: {h}.** {o.get('rationale', '')}", ""]
        md += ["---", "", "## Cevap anahtarı", ""] + anahtar
    return "\n".join(md).strip()


async def _uygulama_verisi(page, sn: float = 30) -> dict | None:
    """Test ve bilgi kartları ayrı bir blob çerçevesinde açılır, ekranda tek soru görünür;
    bütün veri oradaki [data-app-data] özniteliğinde JSON olarak durur."""
    son = time.monotonic() + sn
    while time.monotonic() < son:
        for f in page.frames:
            if not f.url.startswith("blob:"):
                continue
            try:
                ham = await f.evaluate("(() => { const e = document.querySelector('[data-app-data]');"
                                       " return e ? e.getAttribute('data-app-data') : null })()")
            except Exception:  # noqa: BLE001
                ham = None
            if ham:
                try:
                    return json.loads(ham)
                except ValueError:
                    return None
        await page.wait_for_timeout(1000)
    return None


async def _metni_al(page, oge, baslik: str = "") -> str:
    """Metin çıktısını (rapor, test, bilgi kartı, zihin haritası) açıp okur, kapatır."""
    tur = (await oge.inner_text()).strip()[:20]
    await oge.locator('[data-testid=artifact-open-button]').first.click()
    await page.wait_for_timeout(3500)
    veri = None
    if tur.startswith(("quiz", "cards_stack")):   # test ve bilgi kartı: veri çerçevede
        veri = await _uygulama_verisi(page)
    metin = _uygulama_md(veri, baslik) if veri else await page.evaluate("""(() => {
        const aday = document.querySelector('artifact-viewer, report-viewer, [class*=artifact-viewer], [class*=artifact-content], studio-panel [class*=viewer]')
            || document.querySelector('.studio-panel, studio-panel');
        return aday ? aday.innerText.trim() : '';
    })()""")
    # baştaki düğme yazıları ("share", "copy", "İstemi ve kaynakları göster") atılır: metin başlıktan başlar
    if baslik and not veri:
        sade = re.sub(r"[*_]", "", baslik).strip()
        i = metin.find(sade)
        if i > 0:
            metin = metin[i:]
    for ad in ("Kapat", "Geri", "Stüdyo'ya dön"):
        dugme = page.locator(f'studio-panel button[aria-label="{ad}"], button[aria-label="{ad}"]')
        if await dugme.count():
            try:
                await dugme.first.click(timeout=2000)
                break
            except Exception:
                pass
    return metin


async def studyo(defter: str, tur: str = "sesli_ozet", bicim: str | None = None, talimat: str | None = None,
                 klasor: Path | None = None, bekle: bool = True, sure: int = 1500) -> dict:
    if tur not in STUDYO:
        raise NotebookHatasi(f"bilinmeyen tür '{tur}'; seçenekler: {', '.join(STUDYO)}")
    async with oturum() as page:
        bilgi = await _ajan_ac(page, defter)
        onceki = await _studyo_ogeleri(page)
        await page.locator(f'[data-testid=create-artifact-tile][aria-label="{STUDYO[tur]}"]').first.click()
        await page.wait_for_timeout(2000)
        if await page.evaluate("document.querySelectorAll('mat-dialog-container').length"):
            secilen = None
            for parca in [x.strip() for x in (bicim or "").split("/") if x.strip()]:
                aday = page.locator(f'mat-dialog-container label:has-text("{parca}"), '
                                    f'mat-dialog-container button[aria-label="{parca}"]')
                if not await aday.count():
                    secenekler = await page.evaluate(
                        "[...document.querySelectorAll('mat-dialog-container label, mat-dialog-container "
                        "button.primary-action-button')].map(l => (l.getAttribute('aria-label') || "
                        "l.innerText.split('\\n')[0]).trim()).filter(Boolean)")
                    raise NotebookHatasi(f"'{parca}' seçeneği yok; pencerede: {secenekler}")
                await aday.first.click()
                await page.wait_for_timeout(1200)
                secilen = parca
            if talimat:
                kutu = page.locator("mat-dialog-container textarea")
                if not await kutu.count() and secilen:
                    # raporda serbest kutu şablonun kalem düğmesinin arkasında
                    kalem = page.locator(f'mat-dialog-container .option-card:has(button[aria-label="{secilen}"]) '
                                         'button[aria-label="Raporu özelleştir"]')
                    if await kalem.count():
                        await kalem.first.click()
                        await page.wait_for_timeout(1200)
                if await kutu.count():
                    await kutu.first.fill(talimat)
                else:
                    raise NotebookHatasi("bu pencerede talimat kutusu yok; talimatsız dene")
            if await page.locator('mat-dialog-container button:has-text("Hemen oluştur")[disabled]').count():
                raise NotebookHatasi("Hemen oluştur pasif: bir seçenek daha gerekiyor (raporda 'Belge/Çalışma Kılavuzu' gibi)")
            olustur_ = page.locator('mat-dialog-container button:has-text("Hemen oluştur"), '
                                    'mat-dialog-container button:has-text("Oluştur")')
            await olustur_.first.click(timeout=10000)
        # yeni öğe listenin başına gelir
        yeni = await _bekle(page, f"document.querySelectorAll('artifact-library-item').length > {len(onceki)}", 60)
        if not yeni:
            raise NotebookHatasi("Stüdyo üretimi başlamadı (kota dolmuş ya da kaynak yok olabilir)")
        sonuc = dict(bilgi, tur=tur)
        if not bekle:
            return dict(sonuc, durum="üretiliyor", not_="Stüdyo listesinde hazırlanıyor; sonra notebooklm_studyo_indir")
        t0 = time.monotonic()
        while time.monotonic() - t0 < sure:
            ogeler = await _studyo_ogeleri(page)
            if ogeler and not ogeler[0]["uretiliyor"]:
                break
            await page.wait_for_timeout(5000)
        else:
            return dict(sonuc, durum="hâlâ üretiliyor", sure_sn=int(time.monotonic() - t0))
        ilk = (await _studyo_ogeleri(page))[0]
        sonuc.update(durum="hazır", baslik_cikti=ilk["baslik"], ozet=ilk["metin"], sure_sn=int(time.monotonic() - t0))
        oge = page.locator("artifact-library-item").first
        hedef = Path(klasor) if klasor else CIKTI
        if tur in INEN:
            try:
                sonuc["dosya"] = str(await _indir(page, oge, hedef))
            except Exception as e:  # noqa: BLE001
                sonuc["indirme_hatasi"] = f"{type(e).__name__}: {e}"[:300]
        else:
            metin = await _metni_al(page, oge, ilk["baslik"])
            if metin:
                hedef.mkdir(parents=True, exist_ok=True)
                ad = re.sub(r'[\\/:*?"<>|]+', "_", ilk["baslik"] or tur)[:80] or tur
                yol = hedef / f"{ad}-{time.strftime('%Y%m%d-%H%M%S')}.md"
                yol.write_text(metin, encoding="utf-8")
                sonuc.update(dosya=str(yol), metin=metin[:6000])
        return sonuc


async def studyo_indir(defter: str, sira: int = 0, klasor: Path | None = None) -> dict:
    """Stüdyo listesindeki bir çıktıyı (0 = en yeni) indirir ya da metnini alır."""
    async with oturum() as page:
        bilgi = await _ac(page, defter)
        ogeler = await _studyo_ogeleri(page)
        if not ogeler or sira >= len(ogeler):
            raise NotebookHatasi(f"Stüdyo'da {sira}. çıktı yok ({len(ogeler)} çıktı var)")
        if ogeler[sira]["uretiliyor"]:
            return dict(bilgi, durum="hâlâ üretiliyor", ozet=ogeler[sira]["metin"])
        oge = page.locator("artifact-library-item").nth(sira)
        hedef = Path(klasor) if klasor else CIKTI
        menude_indir = True
        try:
            yol = await _indir(page, oge, hedef, 120)
            return dict(bilgi, durum="hazır", baslik_cikti=ogeler[sira]["baslik"], dosya=str(yol))
        except Exception:
            menude_indir = False
            await page.keyboard.press("Escape")
        metin = await _metni_al(page, oge, ogeler[sira]["baslik"])
        hedef.mkdir(parents=True, exist_ok=True)
        ad = re.sub(r'[\\/:*?"<>|]+', "_", ogeler[sira]["baslik"] or "cikti")[:80]
        yol = hedef / f"{ad}-{time.strftime('%Y%m%d-%H%M%S')}.md"
        yol.write_text(metin, encoding="utf-8")
        return dict(bilgi, durum="hazır", baslik_cikti=ogeler[sira]["baslik"], dosya=str(yol), metin=metin[:6000],
                    indirilebilir=menude_indir)


async def studyo_listesi(defter: str) -> dict:
    async with oturum() as page:
        bilgi = await _ac(page, defter)
        return dict(bilgi, ciktilar=await _studyo_ogeleri(page))


async def sil(defter: str) -> dict:
    """Ajan defterini siler (geri alınamaz). Yalnız kimlikle ve yalnız ajan defteri: kullanıcının defteri silinmez."""
    kimlik = _kimlik_coz(defter)
    if not kimlik:
        raise NotebookHatasi("silmek için not defterinin kimliğini ver (başlıkla silinmez)")
    if kimlik not in _kayit()["defterler"]:
        raise NotebookHatasi("bu defter kullanıcının (ajan kaydında yok): ajan yalnız kendi açtığı defterleri siler")
    async with oturum() as page:
        satirlar = await _liste(page)
        hedef = next((d for d in satirlar if d["kimlik"] == kimlik), None)
        if hedef is None:
            raise NotebookHatasi(f"{kimlik} listede yok")
        if not hedef["baslik"].startswith(ONEK.strip()):
            raise NotebookHatasi(f"başlığı '{ONEK.strip()}' ile başlamıyor ({hedef['baslik']}); silinmedi")
        satir = page.locator(f'tr[data-testid=notebook-row]:has(a[href*="{kimlik}"])').first
        await satir.locator('button:has-text("more_vert"), button[aria-label*="İşlem"], button[aria-label*="Diğer"]').first.click()
        await page.wait_for_timeout(800)
        await page.locator('.cdk-overlay-pane button:has-text("Sil"), .cdk-overlay-pane [role=menuitem]:has-text("Sil")').first.click()
        await page.wait_for_timeout(800)
        await page.locator('mat-dialog-container button:has-text("Sil")').last.click()
        silindi = await _bekle(page, f"!document.querySelector('a[href*=\"{kimlik}\"]')", 20)
        if not silindi:
            raise NotebookHatasi("silme onaylanmadı")
        k = _kayit()
        k["defterler"].pop(kimlik, None)
        for d in k["defterler"].values():   # zincirdeki bağları temizle
            if d.get("devir") == kimlik:
                d.pop("devir")
        _kayit_yaz(k)
        return {"silindi": hedef}
