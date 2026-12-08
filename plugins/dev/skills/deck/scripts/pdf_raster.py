#!/usr/bin/env python3
"""deck.html → 그림자가 깨지지 않는 PDF. 원본 build_pdf.py 대신 쓴다.

왜: Chrome page.pdf 의 벡터 box-shadow 는 macOS 미리보기(Quartz)에서 회색 상자로 그려진다.
    poppler·PyMuPDF 로는 정상으로 보여 검수에서 놓친다. 장마다 2배 래스터를 배경으로 깔고
    원래 글자는 투명 층으로 남겨, 화면 그대로 보이면서 선택·검색도 된다.

실행: "<V>" pdf_raster.py "<W>/deck.html" --cover navy --out "<W>/<deck-name>-navy.pdf"
브라우저 실행 순서·L3 모션 가드는 원본 build_pdf.py 와 같다.
"""
import argparse
import base64
import pathlib

from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("deck")
ap.add_argument("--cover", choices=("white", "navy"), default="navy")
ap.add_argument("--out", required=True)
a = ap.parse_args()
W, H = 1920, 1080


def launch(p):
    for ch in ("chrome", "msedge"):
        try:
            return p.chromium.launch(channel=ch, headless=True)
        except Exception:
            pass
    return p.chromium.launch(headless=True)


with sync_playwright() as p:
    b = launch(p)
    pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
    pg.goto(pathlib.Path(a.deck).resolve().as_uri(), wait_until="networkidle")
    pg.evaluate("v => document.documentElement.setAttribute('data-cover', v)", a.cover)
    pg.evaluate("async () => { await document.fonts.ready; }")
    pg.wait_for_timeout(1500)
    # L3 모션 가드 (원본 build_pdf.py 와 같음 — 지우지 마라)
    pg.evaluate("""() => {
      document.documentElement.removeAttribute('data-present');
      document.querySelectorAll('section.slide').forEach(s => { s.classList.remove('cur'); s.classList.remove('in'); });
    }""")
    secs = pg.locator("section.slide")
    shots = [base64.b64encode(secs.nth(i).screenshot(type="jpeg", quality=92)).decode()
             for i in range(secs.count())]
    pg.evaluate("""({shots, w, h}) => {
      const st = document.createElement('style');
      st.textContent = `section.slide *{color:transparent!important;background:transparent!important;box-shadow:none!important;border-color:transparent!important;outline-color:transparent!important;text-shadow:none!important;-webkit-text-stroke:0!important}
      section.slide img,section.slide svg,section.slide video,section.slide canvas{visibility:hidden!important}
      section.slide{background-size:${w}px ${h}px!important;background-repeat:no-repeat!important;box-shadow:none!important}`;
      document.head.appendChild(st);
      document.querySelectorAll('section.slide').forEach((s, i) => { s.style.background = `url(data:image/jpeg;base64,${shots[i]})`; });
    }""", {"shots": shots, "w": W, "h": H})
    pg.wait_for_timeout(500)
    pg.pdf(path=a.out, width=f"{W}px", height=f"{H}px", print_background=True, prefer_css_page_size=True)
    b.close()
print(f"[pdf] {len(shots)}쪽 저장({a.cover}): {a.out}", flush=True)
