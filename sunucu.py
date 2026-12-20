"""NotebookLM MCP sunucusu (stdio): API anahtarı yok, site kullanıcının kendi Google hesabıyla kullanılır.

Kayıt (ayrıntı README'de):  claude mcp add notebooklm -s user -- <klasör>/.venv/Scripts/python.exe <klasör>/sunucu.py
Chrome bu araca ayrılmış profille açılır; işler sırayla çalışır.
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

KOK = Path(__file__).parent
sys.path.insert(0, str(KOK))

from mcp.server.fastmcp import FastMCP  # noqa: E402

import notebooklm as nb  # noqa: E402
import tarayici  # noqa: E402

mcp = FastMCP("notebooklm", instructions=(
    "NotebookLM'i (yeni adı Gemini Notebook) API anahtarı olmadan, kullanıcının Google hesabıyla sitenin kendisi "
    "üzerinden kullanır. Ücret yok; kota NotebookLM'in kendi kotası. Kullanıcının kendi defterleri yalnız okunur: "
    "listelemek, kaynak listesine ve Stüdyo çıktılarına bakmak serbest; soru, kaynak ekleme, Stüdyo ve silme "
    "YALNIZ ajan defterlerinde çalışır (başlık '[Ajan] ', yerel kayıt, sitede 'Ajan defterleri' koleksiyonu). "
    "Kullanıcının bir defteriyle çalışmak gerekirse önce notebooklm_klonla ile gizli kopyasını al ve işi kopyada "
    "yap. Ajan defterinin sohbeti şişince soru kendiliğinden aynı kaynaklı alt deftere (' · 2') geçer; "
    "notebooklm_devret ile elle de devredilir. Kişisel ya da gizli bir belgeyi kaynak olarak yüklemek dış servise "
    "göndermektir. Çıktılar varsayılan olarak Masaüstü\\NotebookLM klasörüne iner; klasor ile proje klasörü "
    "verilebilir. İşler sırayla çalışır. Sesli özet 2-5 dk, video daha uzun sürer."))

_kilit = asyncio.Lock()
_KILIT_DOSYA = tarayici.PROFIL.parent / ".calisiyor"   # aynı profili kullanan süreçler arasında dosya kilidi


async def _sirayla(coro):
    async with _kilit:
        for _ in range(1800):
            try:
                fd = os.open(_KILIT_DOSYA, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"notebooklm {os.getpid()}".encode())
                os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - _KILIT_DOSYA.stat().st_mtime > 3600:
                        _KILIT_DOSYA.unlink(missing_ok=True)
                except OSError:
                    pass
                await asyncio.sleep(1)
        try:
            return await coro
        except nb.NotebookHatasi as e:
            return {"hata": str(e)}
        finally:
            _KILIT_DOSYA.unlink(missing_ok=True)


def _k(klasor: str | None) -> Path | None:
    return Path(klasor) if klasor else None


@mcp.tool()
async def notebooklm_defterler() -> list[dict] | dict:
    """Not defterleri: başlık, kimlik, kaynak sayısı, oluşturulma tarihi; ajan=True ajanın kendi defteri,
    gerisi kullanıcının (yalnız okunur)."""
    return await _sirayla(nb.defterler())


@mcp.tool()
async def notebooklm_kaynaklar(defter: str) -> dict:
    """Bir not defterinin kaynak listesi. defter: kimlik, bağlantı ya da başlığın bir parçası."""
    return await _sirayla(nb.kaynaklar(defter))


@mcp.tool()
async def notebooklm_sor(defter: str, soru: str) -> dict:
    """AJAN defterine soru sorar; cevap yalnız o defterin kaynaklarına dayanır (cevaptaki sayılar kaynak atıfları).
    Kullanıcının defterine soru sorulmaz: önce notebooklm_klonla. defter: ajan defterinin kimliği ya da başlık parçası.
    Sohbet şiştiyse soru aynı kaynaklı alt deftere gider (cevapta 'devredildi')."""
    return await _sirayla(nb.sor(defter, soru))


@mcp.tool()
async def notebooklm_olustur(baslik: str | None = None, dosyalar: list[str] | None = None,
                             urller: list[str] | None = None, metin: str | None = None) -> dict:
    """Yeni AJAN defteri açar ve kaynakları ekler (başlığa '[Ajan] ' öneki, 'Ajan defterleri' koleksiyonu).
    dosyalar: PDF, ses, metin vb. tam yollar; urller: web sitesi ya da YouTube bağlantıları; metin: yapıştırılacak
    düz metin. baslik verilmezse site kaynaktan ad koyar, önek onun önüne gelir."""
    return await _sirayla(nb.olustur(baslik, dosyalar, urller, metin))


@mcp.tool()
async def notebooklm_kaynak_ekle(defter: str, dosyalar: list[str] | None = None, urller: list[str] | None = None,
                                 metin: str | None = None) -> dict:
    """AJAN defterine kaynak ekler (dosya yolları, web/YouTube bağlantıları ya da düz metin). Kullanıcının defterine
    eklenmez."""
    return await _sirayla(nb.kaynak_ekle(defter, dosyalar, urller, metin))


@mcp.tool()
async def notebooklm_studyo(defter: str, tur: str = "sesli_ozet", bicim: str | None = None,
                            talimat: str | None = None, klasor: str | None = None, bekle: bool = True) -> dict:
    """AJAN defterinde Stüdyo çıktısı üretir (kullanıcının defterinde üretilmez: önce notebooklm_klonla). tur: sesli_ozet, video, slayt, zihin_haritasi, rapor, bilgi_kartlari, test,
    infografik, cizgi_roman. bicim: penceredeki seçenek adı (sesli özette 'Ayrıntılı inceleme', 'Özet',
    'Etkileyici'; raporda 'Belge' ya da 'Etkileşimli'). talimat: neye odaklansın (penceredeki serbest kutu).
    Ses/video/slayt/infografik dosya olarak iner; rapor, test, bilgi kartı, zihin haritası metni .md olarak yazılır.
    bekle=False: yalnız başlatır (sonra notebooklm_studyo_indir)."""
    return await _sirayla(nb.studyo(defter, tur, bicim, talimat, _k(klasor), bekle))


@mcp.tool()
async def notebooklm_studyo_listesi(defter: str) -> dict:
    """Not defterinin Stüdyo çıktıları (en yeni önce): başlık, tür, hâlâ üretiliyor mu."""
    return await _sirayla(nb.studyo_listesi(defter))


@mcp.tool()
async def notebooklm_studyo_indir(defter: str, sira: int = 0, klasor: str | None = None) -> dict:
    """Stüdyo listesindeki çıktıyı indirir ya da metnini .md yazar (sira 0 = en yeni)."""
    return await _sirayla(nb.studyo_indir(defter, sira, _k(klasor)))


@mcp.tool()
async def notebooklm_sil(defter_kimligi: str) -> dict:
    """AJAN defterini KALICI siler (yalnız kimlikle). Kullanıcının defterleri hiçbir koşulda silinmez."""
    return await _sirayla(nb.sil(defter_kimligi))


@mcp.tool()
async def notebooklm_klonla(defter: str, baslik: str | None = None) -> dict:
    """Kullanıcının bir defterinin gizli kopyasını ajan defteri olarak açar (sitenin 'Not defterini kopyalayın'
    seçeneği: kaynaklar ve Stüdyo öğeleri gelir, sohbet geçmişi gelmez). Asıl deftere hiçbir şey yazılmaz.
    Sonra soru, kaynak ve Stüdyo işleri kopyada yapılır. baslik verilmezse asıl defterin adı ('[Ajan] ' önekli)."""
    return await _sirayla(nb.klonla(defter, baslik))


@mcp.tool()
async def notebooklm_devret(defter: str) -> dict:
    """Ajan defterini aynı kaynaklarla yeni alt deftere (' · 2', ' · 3') devreder; eski adla gelen sonraki işler
    alt defterde yapılır. Sohbet şişince notebooklm_sor bunu kendisi yapar."""
    return await _sirayla(nb.devret(defter))


@mcp.tool()
async def notebooklm_kapat() -> str:
    """Aracın açtığı Chrome'u düzgün kapatır."""
    await asyncio.to_thread(tarayici.kapat)   # kapat kendi olay döngüsünü açar: ayrı iş parçacığında
    return "kapandı"


if __name__ == "__main__":
    mcp.run()
