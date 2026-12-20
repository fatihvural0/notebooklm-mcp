"""Tek sekmeli ortak oturum: ekran dışındaki Chrome'a bağlanır, hep aynı sekmeyi kullanır."""
from contextlib import asynccontextmanager

from playwright.async_api import async_playwright

import tarayici


@asynccontextmanager
async def oturum(gorunur: bool = False):
    tarayici.ac(gorunur=gorunur)
    async with async_playwright() as pw:
        br = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{tarayici.PORT}")
        ctx = br.contexts[0]
        sayfalar = [p for p in ctx.pages if not p.url.startswith("devtools")]
        page = sayfalar[0] if sayfalar else await ctx.new_page()
        for fazla in sayfalar[1:]:
            await fazla.close()
        await page.set_viewport_size({"width": 1600, "height": 1000})
        try:
            yield page
        finally:
            await br.close()  # yalnız bağlantıyı kapatır, Chrome açık kalır
