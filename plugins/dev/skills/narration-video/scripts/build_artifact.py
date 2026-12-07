#!/usr/bin/env python3
"""아티팩트 슬라이드 덱(src/project) + 나레이션 사양(narration*.json) → ../deck.video.html · script.json  — narration-video 틀

  python3 build_artifact.py [--check]

프로젝트마다 이 파일이 video/ 에 복사된다. 「덱별 표」 절만 채운다. 함수는 고치지 않는 것이 원칙이다.
폴더: <작업>/src/project(deck.json·deck.css·slides/*.html) · <작업>/src/blob(이미지·글꼴) · <작업>/video(이 파일)

영상용 덱
- 장마다 <section class="slide 원래클래스" id="sNN">. 하단 「대사」 칸(.cap)·노트(<aside>)·쪽 번호(.pg)는 지운다(자막이 대신한다).
- 요소에 고정 id: sNN-shot-k(이미지) sNN-step-k sNN-card-k sNN-row-k(표 줄) sNN-chip-k sNN-li-k
  sNN-d-k(그 밖의 div) sNN-p-k(그 밖의 p) sNN-c-k(연결선) sNN-icon-k
- 구성도 장(SYSTEM_SLIDE)의 노드: sNN-n-<키>(NODE_KEYS), 연결선 sNN-c1…
- 섹션 구분 장(HUB_SECTIONS)은 「구성도 허브」로 바꾼다: 구성도 전체 + 그 섹션 부분만 밝힘(나머지 .off 흐리게)
- 내용 장 오른쪽 위 작은 구성도(sNN-map, MAP_LIT): 지금 다루는 부분만 주황
- <x-connector> → 인라인 SVG(.ln 선·.ah 화살촉·.fl 흐르는 점, reveal draw 대상), <x-icon> → 인라인 SVG
- 화면 캡처 위 버튼 영역(ZONES): sNN-z-<이름> 투명 상자(이미지 실제 그림 영역 기준 비율)

나레이션 사양 narration*.json: {"sNN": {"opt": {...장 옵션}, "lines": [{"text", "reveal", "focus", "cam", ...}]}}
  사양이 없는 장은 <aside> 노트를 문장으로 쪼개 줄로 쓴다.
  큐 단어는 text 안의 말(읽기 변환 전). 대상은 "#id". reveal 항목 = [단어, "#id[, #id…]", 모드]
  모드: up fade faint(흐림→밝음) pop wipe wipedown draw(선 그리기)
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJ = HERE.parent
SRC = PROJ / "src" / "project"
BLOB = PROJ / "src" / "blob"

# 고정 음성: VoxCPM2 + t005 참조 음성(setup.py 가 voice/ 에 복사하고 -10dB 사본을 만든다 — 원본 그대로면 출력이 포화된다). 바꾸지 않는다 — SKILL.md 「고정 음성」
LOCAL_TTS = {"engine": "vox-clone", "model": "mlx-community/VoxCPM2-bf16", "ref": "voice/ref-vox-t005-m10.wav",
             "ref_text_file": "voice/ref-vox-t005.txt", "inference_timesteps": 20, "cfg_value": 2.0, "seed": 0,
             "post_af": "deesser=i=0.5:m=0.5:f=0.5:s=o,highpass=f=100:poles=2,highpass=f=100:poles=2"}

# ───────── 덱별 표 (프로젝트마다 채운다) ─────────
# 자막 표기 → 읽기. 긴 것부터(순서 중요). 영문·숫자가 하나라도 남으면 tts_of 가 멈춘다.
READ = [
    # 덱 고유 이름은 맨 앞에: ("ABC1000X", "에이비씨 천 엑스"),
    ("Q&A", "큐앤에이"), ("Demo", "데모"),
    ("Wi-Fi", "와이파이"), ("QR", "큐알"), ("LAN", "랜"), ("USB", "유에스비"), ("PC", "피씨"),
    ("2×2", "이 바이 이"), ("4×2", "사 바이 이"),
    ("0.2배", "영쩜이 배"),   # 「영점이」는 부자연스럽다
]
SPELL = [("섬네일", "썸네일")]   # 자막 표기 고정

# 구성도(전체 그림) — 없으면 SYSTEM_SLIDE = None 으로 두고 허브·미니맵을 쓰지 않는다
SYSTEM_SLIDE = None   # 구성도 원본 슬라이드 id (예: "system")
NODE_KEYS = []        # [(키, 노드 안 글자 needle)] — needle 이 든 가장 가까운 <div class=…> 가 노드. 예: [("board", "메인 보드"), ("cloud", "클라우드")]
MAP_DASHED = set()    # 미니맵에서 점선 테두리로만 그릴 노드 키(묶음 상자 등)
MAP_CORE = None       # 미니맵에서 꺼져 있어도 진하게 둘 중심 노드 키
# 섹션 구분 장 → 허브: 원본 슬라이드 id → (번호, 라벨, 밝힐 노드 키 목록, 밝힐 연결선 번호 목록 1…)
HUB_SECTIONS = {}     # 예: {"d-live": ("02", "라이브 보기", ["phone", "board"], [1])}
# 내용 장 미니맵: 원본 슬라이드 id → (밝힐 노드 키 목록, 밝힐 연결선 번호 목록)
MAP_LIT = {}
# 연결선 번호 → 그 선에 딸린 라벨 요소의 여는 태그 앞부분(허브에서 선이 꺼지면 라벨도 흐리게). 예: {1: ['<p style="position:absolute']}
CONN_LABELS = {}
# 화면 캡처 버튼 영역: blob id → {이름: [x0,y0,x1,y1]} (이미지 실제 그림 영역 대비 0~1 비율)
ZONES = {}

ICONS = {
    "Warning": '<path d="M12 3 2 21h20L12 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'
               '<path d="M12 10v5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="18" r="1.2" fill="currentColor"/>',
    "Trust": '<path d="M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5l-8-3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'
             '<path d="m8.5 12 2.5 2.5 4.5-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
}

SCENE_OPT = {"lead": 0.6, "tail": 1.0, "xf": "smoothup", "drift": 0}   # drift 0 고정: 미세 확대는 글자가 매 프레임 재샘플돼 떨려 보인다
HUB_OPT = {"lead": 0.5, "tail": 0.9, "xf": "fade", "drift": 0}

VIDEO_CSS = """
section.slide{position:relative;width:1920px;height:1080px;overflow:hidden;margin:0}
section.slide h1,section.slide h2,section.slide h3,section.slide p,section.slide ul,section.slide ol{margin:0}
section.slide table{border-collapse:collapse}
section.slide th,section.slide td{padding:10px 16px;text-align:left;vertical-align:top}
section.slide th{font-family:'Pretendard Bold','Pretendard',sans-serif;font-weight:400;color:#1F3864;border-bottom:2px solid #1F3864}
section.slide td{border-bottom:1px solid #D9DEE7}
section.slide img{display:block}
.cover .bar{height:1080px}
svg.xc{position:absolute;overflow:visible;pointer-events:none}
svg.xc .fl{stroke-dasharray:2 16;stroke-linecap:round;animation:xc-flow 1.1s linear infinite;opacity:.95}
@keyframes xc-flow{to{stroke-dashoffset:-18}}
.vz{position:absolute;pointer-events:none}
.hub .off{opacity:.22}
.hub .dnum2{font-size:30px;color:#F36B21;font-family:'Pretendard Bold','Pretendard',sans-serif}
svg.minimap{position:absolute;right:96px;top:40px;width:346px;height:130px;overflow:visible}
svg.minimap rect{rx:10px}
"""

ZONE_JS = """<script>
(function(){
  function off(el, sec){let x=0,y=0;for(let e=el;e&&e!==sec;e=e.offsetParent){x+=e.offsetLeft;y+=e.offsetTop;}return [x,y];}
  function place(){
    document.querySelectorAll('.vz').forEach(z=>{
      const img=document.getElementById(z.dataset.img), sec=z.closest('section');
      if(!img||!img.naturalWidth) return;
      const [ix,iy]=off(img,sec), w=img.clientWidth, h=img.clientHeight;
      const k=Math.min(w/img.naturalWidth,h/img.naturalHeight), pw=img.naturalWidth*k, ph=img.naturalHeight*k;
      const bl=img.clientLeft, bt=img.clientTop, ox=ix+bl+(w-pw)/2, oy=iy+bt+(h-ph)/2;
      const [x0,y0,x1,y1]=z.dataset.box.split(',').map(Number);
      Object.assign(z.style,{left:(ox+x0*pw)+'px',top:(oy+y0*ph)+'px',width:((x1-x0)*pw)+'px',height:((y1-y0)*ph)+'px'});
    });
  }
  if(document.readyState==='complete') place(); else window.addEventListener('load',place);
})();
</script>"""


def tts_of(s):
    for a, b in READ:
        s = s.replace(a, b)
    left = re.findall(r"[A-Za-z0-9×]+", s)
    if left:
        raise SystemExit(f"읽기 사전에 없는 영문·숫자: {left} ← {s}")
    return s


def spell(s):
    for a, b in SPELL:
        s = s.replace(a, b)
    return s


# ───────── 연결선·아이콘 ─────────
def connector_svg(attrs, cid):
    a = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
    x1, y1, x2, y2 = (float(a[k]) for k in ("x1", "y1", "x2", "y2"))
    st = a.get("style", "")
    color = (re.search(r"color:\s*(#[0-9A-Fa-f]+)", st) or [None, "#1F3864"])[1]
    sw = float((re.search(r"border-width:\s*([\d.]+)px", st) or [None, "2"])[1])
    dashed = "dashed" in st
    route, head = a.get("route", "straight"), a.get("head", "end")
    if route == "elbow":       # 가로 → 세로 → 가로 (기둥 사이 틈에 세로 다리)
        mx = (x1 + x2) / 2
        pts = [(x1, y1), (mx, y1), (mx, y2), (x2, y2)]
    elif route == "hv":
        pts = [(x1, y1), (x2, y1), (x2, y2)]
    elif route == "vh":
        pts = [(x1, y1), (x1, y2), (x2, y2)]
    else:
        pts = [(x1, y1), (x2, y2)]
    hl = 4 * sw

    def arrow(tip, frm):
        (tx, ty), (fx, fy) = tip, frm
        dx, dy = tx - fx, ty - fy
        n = (dx * dx + dy * dy) ** .5 or 1
        ux, uy = dx / n, dy / n
        bx, by = tx - ux * hl, ty - uy * hl
        px, py = -uy * hl * .55, ux * hl * .55
        return f'<polygon class="ah" points="{tx:.1f},{ty:.1f} {bx + px:.1f},{by + py:.1f} {bx - px:.1f},{by - py:.1f}" fill="{color}"/>'

    # 선 끝을 화살촉 밑변까지만 그린다
    def shorten(p, q):
        (px_, py_), (qx, qy) = p, q
        dx, dy = px_ - qx, py_ - qy
        n = (dx * dx + dy * dy) ** .5 or 1
        return (px_ - dx / n * hl * .8, py_ - dy / n * hl * .8)

    line = list(pts)
    heads = []
    if head in ("end", "both"):
        heads.append(arrow(pts[-1], pts[-2]))
        line[-1] = shorten(pts[-1], pts[-2])
    if head == "both":
        heads.append(arrow(pts[0], pts[1]))
        line[0] = shorten(pts[0], pts[1])
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pad = hl + 4
    L, T, R, B = min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in line)
    dash = f' stroke-dasharray="{sw * 3:.0f} {sw * 2.5:.0f}"' if dashed else ""
    flow = "" if dashed else f'<path class="fl" d="{d}" fill="none" stroke="#FFFFFF" stroke-width="{max(2, sw - 1):.0f}"/>'
    idattr = f' id="{cid}"' if cid else ''
    return (f'<svg class="xc"{idattr} viewBox="{L:.1f} {T:.1f} {R - L:.1f} {B - T:.1f}" '
            f'style="left:{L:.1f}px;top:{T:.1f}px;width:{R - L:.1f}px;height:{B - T:.1f}px">'
            f'<path class="ln" d="{d}" fill="none" stroke="{color}" stroke-width="{sw:g}" stroke-linecap="round" stroke-linejoin="round"{dash}/>'
            f'{flow}{"".join(heads)}</svg>')


def icon_svg(m):
    name = re.search(r'name="(\w+)"', m.group(1)).group(1)
    st = re.search(r'style="([^"]*)"', m.group(1)).group(1)
    return f'<svg class="xi" viewBox="0 0 24 24" style="{st};flex:none">{ICONS[name]}</svg>'


# ───────── id 붙이기 ─────────
TAG_RE = re.compile(r"<(img|div|p|tr|table|h1|h2|svg)\b([^>]*)>")


def assign_ids(h, name):
    cnt = {}

    def nid(kind):
        cnt[kind] = cnt.get(kind, 0) + 1
        return f"{name}-{kind}-{cnt[kind]}"

    def rep(m):
        tag, attrs = m.group(1), m.group(2)
        if re.search(r'\bid="', attrs):
            return m.group(0)
        cls = (re.search(r'class="([^"]*)"', attrs) or [None, ""])[1].split()
        if tag == "svg":
            if "xi" in cls:
                kind = "icon"
            elif "xc" in cls:
                kind = "c"
            else:
                return m.group(0)
        elif tag == "img":
            kind = "shot"
        elif tag == "tr":
            kind = "row"
        elif tag == "table":
            kind = "tbl"
        elif tag in ("h1", "h2"):
            kind = "head"
        elif tag == "div":
            kind = "step" if "step" in cls else "card" if "card" in cls else None
            if kind is None and ("n" in cls or "st" in cls):
                return m.group(0)
            kind = kind or "d"
        else:  # p
            if {"nn", "sd", "lab", "txt"} & set(cls):
                return m.group(0)
            kind = ("chip" if "chip" in cls else "li" if "dli" in cls else "seg" if "dseg" in cls
                    else "sh" if "sh" in cls else "p")
        return f'<{tag} id="{nid(kind)}"{attrs}>'

    return TAG_RE.sub(rep, h)


def name_system_nodes(body, name):
    """구성도 .body 안 노드 9개·연결선 8개에 의미 있는 id 를 준다."""
    for key, needle in NODE_KEYS:
        i = body.index(needle)
        j = body.rfind('<div class="', 0, i)
        body = body[:j] + f'<div id="{name}-n-{key}" ' + body[j + 5:]
    k = 0

    def rep(m):
        nonlocal k
        k += 1
        return connector_svg(m.group(1), f"{name}-c{k}")
    return re.sub(r"<x-connector([^>]*)></x-connector>", rep, body)


def system_body(sys_html, name):
    body = re.search(r'(<div class="body".*?)(?:<div class="cap">|</section>)', sys_html, re.S).group(1)
    return name_system_nodes(body, name)


def minimap(name, lit_nodes, lit_conns, nodes_box, conns):
    out = [f'<svg class="minimap" id="{name}-map" viewBox="-10 -10 1748 670" aria-hidden="true">']
    for k, d in conns.items():
        on = k in lit_conns
        out.append(f'<path d="{d}" fill="none" stroke="{"#F36B21" if on else "#C3CBD8"}" '
                   f'stroke-width="{14 if on else 8}" stroke-linecap="round" stroke-linejoin="round"/>')
    for key, (x, y, w, h) in nodes_box.items():
        on = key in lit_nodes
        if key in MAP_DASHED:
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="none" stroke="#C3CBD8" stroke-width="6" stroke-dasharray="18 12"/>')
            continue
        fill = "#F36B21" if on else ("#9FB0CC" if key == MAP_CORE else "#D9DEE7")
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="{fill}"/>')
    out.append("</svg>")
    return "".join(out)


def img_size(path):
    """PNG·JPEG 원본 화소 크기(PIL 없이)."""
    b = Path(path).read_bytes()
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    i = 2
    while i < len(b):
        if b[i] != 0xFF: i += 1; continue
        m = b[i + 1]; ln = int.from_bytes(b[i + 2:i + 4], "big")
        if m in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big")
        i += 2 + ln
    raise ValueError(path)


def cap_zoom(h, lines, scale=2, limit=1.2):
    """캡처를 원본보다 크게 늘이면 4K 에서 화소가 뭉개져 보인다: 확대 뒤 원본 대비 배율이 limit(1080p 기준) 를 넘지 않게 cam_max 를 줄인다."""
    fit = {}
    for im in re.finditer(r'<img id="([^"]+)"[^>]*src="src/blob/([^"]+)"[^>]*?style="[^"]*?width:(\d+)px; height:(\d+)px', h):
        W, H = img_size(BLOB / im.group(2))
        fit[im.group(1)] = min(int(im.group(3)) / W, int(im.group(4)) / H)
    for z in re.finditer(r'<div class="vz" id="([^"]+)"[^>]*data-img="([^"]+)"', h):
        if z.group(2) in fit:
            fit[z.group(1)] = fit[z.group(2)]
    for L in lines:
        if not L.get("cam"):
            continue
        ids = [x.strip()[1:] for c in L["cam"] for x in c[1][4:].split(",")]
        f = max((fit[i] for i in ids if i in fit), default=None)
        if f is None:
            continue
        L["cam_max"] = round(max(1.0, min(L.get("cam_max", 1.35), limit / f)), 2)


# ───────── 메인 ─────────
def main(check_only=False):
    deck = json.loads((SRC / "deck.json").read_text(encoding="utf-8"))
    css = (SRC / "deck.css").read_text(encoding="utf-8")
    faces = "".join(
        f"@font-face{{font-family:'{f['family']}';src:url('src/blob/{f['src'].split('/')[-1]}.otf');font-display:block}}\n"
        for f in deck["faces"].values())
    blobs = {p.stem: p.name for p in BLOB.iterdir()}
    narr = {}
    for f in sorted(HERE.glob("narration*.json")):
        narr.update(json.loads(f.read_text(encoding="utf-8")))

    # 미니맵용 노드 상자·연결선 경로(구성도 좌표)
    sys_html, nodes_box, conns = None, {}, {}
    if SYSTEM_SLIDE:
        sys_html = (SRC / "slides" / f"{SYSTEM_SLIDE}.html").read_text(encoding="utf-8")
        for key, needle in NODE_KEYS:
            i = sys_html.index(needle)
            j = sys_html.rfind("<div class=", 0, i)
            m = re.search(r"left:(\d+)px; top:(\d+)px; width:(\d+)px; height:(\d+)px", sys_html[j:i])
            nodes_box[key] = tuple(int(v) for v in m.groups())
        for k, m in enumerate(re.finditer(r"<x-connector([^>]*)></x-connector>", sys_html), 1):
            svg = connector_svg(m.group(1), "tmp")
            conns[k] = re.search(r'class="ln" d="([^"]*)"', svg).group(1)

    secs, order, scenes, all_lines, errors = [], [], {}, [], []
    for n, sid in enumerate(deck["order"], 1):
        name = f"s{n:02d}"
        h = (SRC / "slides" / f"{sid}.html").read_text(encoding="utf-8")
        note = re.search(r"<aside>(.*?)</aside>", h, re.S).group(1)
        m0 = re.match(r'<section id="([^"]+)"( class="([^"]*)")?', h)
        orig_cls = m0.group(3) or ""
        hub = sid in HUB_SECTIONS and sys_html is not None
        if hub:
            num, label, lit_nodes, lit_conns = HUB_SECTIONS[sid]
            body = system_body(sys_html, name)
            for key, _ in NODE_KEYS:
                if key not in lit_nodes:
                    body = body.replace(f'<div id="{name}-n-{key}" class="', f'<div id="{name}-n-{key}" class="off ', 1)
            for k in conns:
                if k not in lit_conns:
                    body = body.replace(f'<svg class="xc" id="{name}-c{k}"', f'<svg class="xc off" id="{name}-c{k}"', 1)
                    for sub in CONN_LABELS.get(k, []):   # 그 연결선에 딸린 라벨도 함께 흐리게
                        body = body.replace(sub, sub.replace(" style=", ' class="off" style=', 1))
            h = (f'<section class="slide hub" id="{name}" data-src="{sid}" data-label="{num} {label}">\n'
                 f'<p class="eyebrow dnum2" id="{name}-num">{num} · 전체 구성에서 보기</p>\n'
                 f'<h2 class="title" id="{name}-head">{label}</h2>\n{body}\n</section>')
        else:
            h = re.sub(r"<aside>.*?</aside>\s*", "", h, flags=re.S)
            h, k = re.subn(r'<div class="cap">.*?</p></div>\s*', "", h, flags=re.S)
            assert k == 1, f"{sid}: 대사 칸 {k}개"
            h = re.sub(r'<p class="pg"[^>]*>.*?</p>\s*', "", h)
            if sid == SYSTEM_SLIDE:
                body = system_body(h, name)
                h = h.replace(re.search(r'(<div class="body".*?)</section>', h, re.S).group(1), body + "\n")
            h = re.sub(r"<x-connector([^>]*)></x-connector>", lambda mm: connector_svg(mm.group(1), ""), h)
            h = re.sub(r"<x-icon([^>]*)>.*?</x-icon>", icon_svg, h, flags=re.S)
            label = re.sub(r"<[^>]+>", "", (re.search(r'class="(?:title|dtitle|ctitle)"[^>]*>(.*?)</h', h) or [None, sid])[1])
            cls = ("slide " + orig_cls).strip()
            h = h.replace(m0.group(0), f'<section class="{cls}" id="{name}" data-src="{sid}" data-label="{label}"', 1)
            if sid in MAP_LIT and nodes_box:
                h = h.replace("</section>", minimap(name, *MAP_LIT[sid], nodes_box, conns) + "\n</section>")
        h = re.sub(r"/_blob/([0-9a-f]{32})", lambda mm: "src/blob/" + blobs[mm.group(1)], h)
        h = assign_ids(h, name)
        # 버튼 영역
        zones = []
        for im in re.finditer(r'<img id="([^"]+)"[^>]*src="src/blob/([0-9a-f]{32})\.\w+"', h):
            for zn, box in ZONES.get(im.group(2), {}).items():
                zones.append(f'<div class="vz" id="{name}-z-{zn}" data-img="{im.group(1)}" data-box="{",".join(map(str, box))}"></div>')
        if zones:
            h = h.replace("</section>", "\n".join(zones) + "\n</section>")
        secs.append(h.strip())
        order.append(name)

        # 줄
        spec = narr.get(name)
        ids = set(re.findall(r'id="([^"]+)"', h))
        if spec:
            src_lines = spec["lines"]
        else:
            src_lines = [{"text": s} for s in re.split(r"(?<=[.?!])\s+", note.strip()) if s.strip()]
        # 단계 제목(sNN-sh-k)을 짚으면 설명 줄까지 감싸도록 그 단계 상자(sNN-step-j)로 바꾼다
        sh_map = {}
        for st in re.finditer(r'<div id="(%s-step-\d+)"[^>]*class="step">(.*?)</div></div>' % name, h, re.S):
            for shid in re.findall(r'id="(%s-sh-\d+)"' % name, st.group(2)):
                sh_map[shid] = st.group(1)

        def sh2step(t):
            return ", ".join("#" + sh_map.get(x.strip()[1:], x.strip()[1:]) for x in t.split(","))
        lines = []
        for i, L in enumerate(src_lines):
            text = spell(L["text"]).strip()
            out = {"id": f"{name}_{chr(97 + i)}", "scene": name, "text": text, "tts": tts_of(text)}

            def conv(word, lid=out["id"]):
                w = tts_of(spell(word)) if word else ""
                if w and w not in out["tts"]:
                    errors.append(f"{lid}: 큐 단어 {word!r} 가 tts 에 없다")
                return w

            def tgt(t, lid=out["id"]):
                for one in [x.strip() for x in t.split(",")]:
                    if one == "full":
                        continue
                    if not one.startswith("#") or one[1:] not in ids:
                        errors.append(f"{lid}: 대상 {one!r} 없음")
                return t if t == "full" else "sel:" + t
            if L.get("reveal"):
                out["reveal"] = [[conv(r[0]), tgt(r[1]), r[2] if len(r) > 2 else "up"] for r in L["reveal"]]
            for key in ("focus", "cam"):
                if L.get(key):
                    out[key] = [[conv(r[0]), tgt(sh2step(r[1]))] for r in L[key]]
            for key in ("cam_max", "cam_keep", "cam_dur", "gap", "hold", "at"):
                if key in L:
                    out[key] = L[key]
            lines.append(out)
        # 같은 요소를 두 번 reveal 하면 뒤 것이 앞 것을 덮는다
        seen = {}
        for L in lines:
            for r in L.get("reveal", []):
                for one in r[1][4:].split(","):
                    one = one.strip()
                    if one in seen:
                        errors.append(f"{L['id']}: {one} 를 두 번 reveal ({seen[one]})")
                    seen[one] = L["id"]
        # 확대가 하나도 없는 장: 캡처·버튼 영역(허브는 구성도 노드)을 처음 짚는 줄에 확대를 하나 넣는다
        if spec and n > 1 and not any(L.get("cam") for L in lines):
            want = r"-(n-\w+|z-[\w-]+)" if hub else r"-(shot-\d+|z-[\w-]+)$"
            for L in lines:
                hit = next((f for f in L.get("focus", []) if all(re.search(want, x.strip()) for x in f[1][4:].split(","))), None)
                if hit:
                    L["cam"] = [hit]
                    L.setdefault("cam_max", 1.3 if hub else 1.35)
                    break
        if not hub:
            cap_zoom(h, lines)
        all_lines.extend(lines)
        opt = dict(HUB_OPT if hub else SCENE_OPT)
        if n == 1:
            opt = {"lead": 0.8, "tail": 1.0, "drift": 0}
        opt.update((spec or {}).get("opt", {}))
        scenes[name] = opt

    if errors:
        print("✗ 사양 오류 %d건" % len(errors))
        for e in errors:
            print("  " + e)
        sys.exit(1)
    if check_only:
        print("✓ 사양 검사 통과")
        return
    html = ("<!doctype html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<title>{deck['title']} (영상용)</title>\n<style>\n{faces}html,body{{margin:0;padding:0;background:#F4F6F9}}\n"
            f"{css}\n{VIDEO_CSS}</style>\n</head>\n<body>\n" + "\n".join(secs) + f"\n{ZONE_JS}\n</body>\n</html>\n")
    (PROJ / "deck.video.html").write_text(html, encoding="utf-8")
    script = {"local_tts": LOCAL_TTS, "tempo": 1.0, "cps": 8.2, "order": order, "scenes": scenes, "lines": all_lines}
    (HERE / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    nc = sum(len(L["tts"]) for L in all_lines)
    print(f"장 {len(order)} · 줄 {len(all_lines)} · tts {nc}자 · 추정 {nc / 8.2 / 60:.1f}분(쉼 제외)")


if __name__ == "__main__":
    main("--check" in sys.argv)
