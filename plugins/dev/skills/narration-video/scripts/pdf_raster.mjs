// 덱 HTML → PDF. 장(section)마다 2배 래스터를 배경으로 깔고, 원래 글자는 투명 층으로 남긴다.
// 왜: Chrome page.pdf 의 벡터 box-shadow 는 macOS 미리보기(Quartz)에서 회색 상자로 그려진다.
//     poppler(pdftoppm) 로는 정상으로 보여 검수에서 놓친다. 래스터로 찍으면 화면 그대로 나오고,
//     투명 글자 층 덕에 선택·검색은 그대로 된다.
// 실행(작업 폴더의 video/ 에 복사해 그 안에서 — launch 는 video/lib.mjs):
//   NODE_PATH=~/.cache/litbig-video/node_modules node pdf_raster.mjs <deck.pdf.html> <out.pdf> [W] [H]
//   W,H 기본 1920 1080.
import { launch } from './lib.mjs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [inHtml, outPdf, W = '1920', H = '1080'] = process.argv.slice(2);
if (!inHtml || !outPdf) { console.error('사용법: node pdf_raster.mjs <in.html> <out.pdf> [W] [H]'); process.exit(2); }
const w = +W, h = +H;
const b = await launch();
const p = await b.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 2 });
await p.goto(pathToFileURL(path.resolve(inHtml)).href, { waitUntil: 'networkidle' });
await p.evaluate(() => document.fonts.ready);
await p.waitForTimeout(800);

// 1) 장마다 2배 래스터(그림자 포함 화면 그대로)
const secs = p.locator('section');
const n = await secs.count();
const shots = [];
for (let i = 0; i < n; i++) shots.push((await secs.nth(i).screenshot({ type: 'jpeg', quality: 92 })).toString('base64'));

// 2) 래스터를 배경으로, 원래 내용은 투명 글자 층으로
await p.evaluate(({ shots, w, h }) => {
  const st = document.createElement('style');
  st.textContent = `section *{color:transparent!important;background:transparent!important;box-shadow:none!important;border-color:transparent!important;outline-color:transparent!important;text-shadow:none!important;-webkit-text-stroke:0!important}
  section img,section svg,section video,section canvas{visibility:hidden!important}
  section{background-size:${w}px ${h}px!important;background-repeat:no-repeat!important;box-shadow:none!important}`;
  document.head.appendChild(st);
  document.querySelectorAll('section').forEach((s, i) => { s.style.background = `url(data:image/jpeg;base64,${shots[i]})`; });
}, { shots, w, h });
await p.waitForTimeout(500);
await p.pdf({ path: outPdf, width: w + 'px', height: h + 'px', printBackground: true, preferCSSPageSize: true });
await b.close();
console.log(`[pdf] ${n}쪽 → ${outPdf}`);
