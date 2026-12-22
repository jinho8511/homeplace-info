#!/usr/bin/env python3
"""홈플레이스 공구 정보 정적 사이트 생성기 (info.homeplace.kr).

입력: data/sheet.json ('공구 일정' 탭 A:Q, 1행 헤더), data/brands.json(선택),
      data/deals.json(선택: [{"b":브랜드,"src":"쿠팡|토스","n":상품명,"p":가격,"link":URL}])
출력: out/ 아래 정적 HTML, sitemap.xml, robots.txt, CNAME
사용: python3 -I gen.py [--today YYYY-MM-DD] [--out out]
"""
import json, os, re, sys, html, shutil, datetime
from urllib.parse import unquote
from collections import defaultdict, Counter
from urllib.parse import quote

HOST = "https://info.homeplace.kr"
MAIN = "https://homeplace.kr"
MIN_BRAND = 2          # 브랜드 페이지를 만드는 최소 공구 건수
MIN_SELLER = 2         # 셀러 페이지를 만드는 최소 공구 건수
CP_ASOF = "12/15"       # cp_brand.json 수집일
CATS = ["육아", "주방", "가전", "가구·인테리어", "생활", "식품", "건강"]
WD = "월화수목금토일"


def arg(name, default):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return default


TODAY = arg("--today", (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).strftime("%Y-%m-%d"))
OUT = arg("--out", "out")
BASE = os.path.dirname(os.path.abspath(__file__))


def e(s):
    return html.escape(str(s or ""), quote=True)


def num(s):
    s = re.sub(r"[^0-9]", "", str(s or ""))
    return int(s) if s else 0


def d(s):
    return datetime.date.fromisoformat(s)


def md(s):
    x = d(s)
    return f"{x.month}/{x.day}"


def mdw(s):
    x = d(s)
    return f"{x.month}월 {x.day}일({WD[x.weekday()]})"


def won(v):
    return f"{v:,}원"


def josa(w, a, b):
    c = ord(w[-1]) - 0xAC00
    return a if 0 <= c <= 11171 and c % 28 else b


def slug(s):
    return quote(re.sub(r"[\s/]+", "-", s.strip()), safe="")


def qty(s):
    s = str(s or "").strip().replace(",", "")
    return float(s) if re.match(r"^\d+(\.\d+)?$", s) and float(s) > 0 else 0


UNITS_100 = {"g": "100g", "ml": "100ml"}


def unit_price(x):
    """시트 '수량'·'단위' 칸이 채워진 공구만 단가를 계산한다 (상품명으로 추정하지 않음)."""
    if not x.get("p") or x.get("pf") or not x.get("q") or not x.get("un"):
        return ""
    u = x["un"].lower() if x["un"].lower() in ("g", "ml", "kg", "l") else x["un"]
    q = x["q"]
    if u == "kg":
        u, q = "g", q * 1000
    elif u == "l":
        u, q = "ml", q * 1000
    if u in UNITS_100:
        v = x["p"] / q * 100
        return f"{UNITS_100[u]}당 {round(v):,}원"
    v = x["p"] / q
    return f"1{u}당 {(round(v, 1) if v < 100 else round(v)):,}원"


def load():
    rows = json.load(open(os.path.join(BASE, "data/sheet.json"), encoding="utf-8"))
    head, body = rows[0], rows[1:]
    ix = {h: i for i, h in enumerate(head)}
    # R·S열(수량·단위) 헤더가 아직 sheet.json에 없을 때도 같은 위치로 읽는다
    if "수량" not in ix and len(head) == 17:
        head = head + ["수량", "단위"]
        ix["수량"], ix["단위"] = 17, 18
    need = ["계정", "브랜드", "상품", "카테고리", "오픈일", "마감일", "공구가", "정가", "게시물 URL", "노출", "메모", "이미지 URL"]
    for n in need:
        if n not in ix:
            sys.exit(f"헤더 없음: {n}")
    items = []
    for r in body:
        r = r + [""] * (len(head) - len(r))
        g = lambda k: str(r[ix[k]]).strip()
        if g("노출") != "Y" or not re.match(r"^\d{4}-\d\d-\d\d$", g("오픈일")):
            continue
        end = g("마감일") if re.match(r"^\d{4}-\d\d-\d\d$", g("마감일")) else ""
        c = g("카테고리")
        if c in ("가구", "인테리어"):
            c = "가구·인테리어"
        items.append({
            "id": g("일정 ID"), "h": g("계정").lstrip("@"), "b": g("브랜드"), "e": g("상품"), "c": c,
            "open": g("오픈일"), "end": end or g("오픈일"), "ne": 0 if end else 1,
            "p": num(g("공구가")), "o": num(g("정가")), "post": g("게시물 URL"),
            "img": g("이미지 URL"), "pf": "가격: 판매페이지" in g("메모"),
            "q": qty(r[ix["수량"]] if "수량" in ix else ""), "un": (str(r[ix["단위"]]).strip() if "단위" in ix else ""),
        })
    return items


def active(x):
    t3 = (d(TODAY) - datetime.timedelta(days=3)).isoformat()
    return x["open"] >= t3 if x["ne"] else x["end"] >= TODAY


def status(x):
    if x["open"] > TODAY:
        n = (d(x["open"]) - d(TODAY)).days
        return ("내일 오픈" if n == 1 else f"D-{n} 오픈"), "soon"
    if x["ne"]:
        return "진행 중", "on"
    n = (d(x["end"]) - d(TODAY)).days
    return ("오늘 마감" if n == 0 else f"D-{n} 마감"), ("last" if n <= 1 else "on")


CSS = """*{box-sizing:border-box}body{margin:0;font-family:Pretendard,-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;color:#1a1a1a;background:#fafaf8;line-height:1.6;word-break:keep-all}
a{color:inherit}.w{max-width:760px;margin:0 auto;padding:0 18px}
header{background:#fff;border-bottom:1px solid #ececea}header .w{display:flex;align-items:center;gap:14px;height:56px}
header .logo{font-weight:800;text-decoration:none;font-size:17px;letter-spacing:-.3px}header nav{margin-left:auto;display:flex;gap:14px;font-size:14px}header nav a{text-decoration:none;color:#555}
.crumb{font-size:12px;color:#888;margin:18px 0 6px}.crumb a{text-decoration:none}
h1{font-size:26px;line-height:1.35;margin:4px 0 10px;letter-spacing:-.5px}h2{font-size:19px;margin:34px 0 10px;letter-spacing:-.3px}
.lead{color:#444;font-size:15px}.note{font-size:12.5px;color:#888}
.stats{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}.stats span{background:#fff;border:1px solid #ececea;border-radius:999px;padding:4px 12px;font-size:13px}
.list{list-style:none;padding:0;margin:0;display:grid;gap:8px}.list li{background:#fff;border:1px solid #ececea;border-radius:12px;padding:12px 14px;display:flex;gap:12px;align-items:center}
.list img{width:56px;height:56px;object-fit:cover;border-radius:8px;background:#f2f2ef;flex:none}.list .ph{width:56px;height:56px;border-radius:8px;background:#f2f2ef;flex:none;display:flex;align-items:center;justify-content:center;font-size:11px;color:#999;text-align:center;padding:4px}
.list .t{flex:1;min-width:0}.list b{display:block;font-size:15px}.list small{color:#777;font-size:13px}.list .pr{font-weight:700;font-size:15px;white-space:nowrap}
.tag{font-size:12px;font-weight:700;border-radius:6px;padding:2px 7px;white-space:nowrap}.tag.soon{background:#e8f4ec;color:#1d7a3e}.tag.on{background:#eef1f8;color:#33509a}.tag.last{background:#fdecec;color:#c23030}.tag.end{background:#f0f0ee;color:#888}
.grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}.grid a{background:#fff;border:1px solid #ececea;border-radius:12px;padding:12px 14px;text-decoration:none}.grid b{display:block}.grid small{color:#777}
.cta{margin:36px 0;background:#1a1a1a;color:#fff;border-radius:14px;padding:18px;display:flex;align-items:center;gap:12px}.cta p{margin:0;flex:1;font-size:14px}.cta a{background:#fff;color:#1a1a1a;border-radius:8px;padding:8px 14px;text-decoration:none;font-weight:700;font-size:14px;white-space:nowrap}
footer{border-top:1px solid #ececea;margin-top:40px;padding:22px 0 40px;font-size:12px;color:#888}
@media(max-width:560px){h1{font-size:22px}.grid{grid-template-columns:1fr}header nav a.x{display:none}}"""


ICON = "https://cdn.imweb.me/upload/S20261209f5d44fe667b9b/5cd3174ecdde0.png"
OGIMG = "https://cdn.imweb.me/upload/S20261209f5d44fe667b9b/9c00098ec9906.png"


def deal_path(x):
    return f"/deal/{x['id']}/" if re.match(r"^G\d+$", x.get("id") or "") else ""


def page(path, title, desc, body, crumbs, ld=None, ogimg=""):
    url = HOST + path
    bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": HOST + p} for i, (n, p) in enumerate(crumbs)]}
    lds = [bc] + (ld if isinstance(ld, list) else ([ld] if ld else []))
    cr = " › ".join(f'<a href="{p}">{e(n)}</a>' for n, p in crumbs[:-1]) + (" › " if len(crumbs) > 1 else "") + e(crumbs[-1][0])
    doc = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="icon" href="{ICON}"><link rel="apple-touch-icon" href="{ICON}"><meta property="og:image" content="{e(ogimg or OGIMG)}"><link rel="canonical" href="{e(url)}"><meta name="naver-site-verification" content="6295fa1f87964d18022aef5005835b35c98c1c8e">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-RFCYQ0Z6VT"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','G-RFCYQ0Z6VT',{{content_group:'info'}});</script>
<meta property="og:type" content="website"><meta property="og:site_name" content="홈플레이스 공구 정보"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{e(url)}">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>{CSS}</style>
{''.join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace('</', '<\\/') + '</script>' for x in lds)}
</head><body><header><div class="w"><a class="logo" href="/">홈플레이스 공구 정보</a><nav><a href="{MAIN}/calendar">공구 캘린더</a><a href="{MAIN}/hotdeal">핫딜</a><a class="x" href="{MAIN}/">홈플레이스</a></nav></div></header>
<main class="w"><div class="crumb">{cr}</div>{body}
<div class="cta"><p>날짜별로 오늘 열리고 닫히는 공구는 공구 캘린더에서 한눈에 볼 수 있습니다.</p><a href="{MAIN}/calendar">공구 캘린더</a></div></main>
<footer><div class="w">홈플레이스는 판매하지 않고, 셀러 게시물에서 확인한 공구 일정과 가격을 모아 보여 줍니다. 셀러의 사진·영상은 다시 올리지 않고 게시물 링크만 연결합니다. 정정·삭제 요청은 contact@b-label.kr로 보내 주세요. 가격·기간은 셀러 게시물이 기준이며 바뀔 수 있습니다. 쿠팡 파트너스, 토스쇼핑 쉐어링크 등 제휴 링크로 일정액의 수수료를 받을 수 있습니다.<br>운영 주식회사 비레이블 · 마지막 갱신 {e(TODAY)} · <a href="{MAIN}/about">운영 안내</a></div></footer></body></html>"""
    fp = os.path.join(OUT, unquote(path.strip("/")).replace("/", os.sep), "index.html") if path != "/" else os.path.join(OUT, "index.html")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, "w", encoding="utf-8").write(doc)
    return path


def li(x, brand=None, show_brand=True):
    lab, cls = status(x) if active(x) else ("지난 공구", "end")
    name = x["e"] if (brand and not show_brand) else (f'{x["b"]} {x["e"]}'.strip())
    per = md(x["open"]) + (" 오픈" if x["ne"] else "~" + md(x["end"]))
    seller = f'<a href="{e(x["post"])}" rel="nofollow noopener" target="_blank">@{e(x["h"])}</a>' if x["post"] else f'@{e(x["h"])}'
    img = f'<img src="{e(x["img"])}" alt="{e(name)}" loading="lazy">' if x["img"] else f'<span class="ph">{e(x["b"] or x["c"])}</span>'
    pr = (won(x["p"]) + ("부터" if x["pf"] else "")) if x["p"] else ""
    up = unit_price(x)
    dp = deal_path(x)
    nm = f'<a href="{dp}">{e(name)}</a>' if dp and DEAL_OK.get(x["id"]) else e(name)
    return f'<li>{img}<div class="t"><b>{nm}</b><small>{per} · {seller}' + (f' · {e(up)}' if up else '') + '</small></div>' + (f'<span class="pr">{pr}</span>' if pr else "") + f'<span class="tag {cls}">{lab}</span></li>'


DEAL_OK = {}


def deals_from_hotdeal(src):
    """홈플레이스 핫딜 페이지 HTML에서 브랜드가 붙은 쿠팡·토스 상품을 꺼낸다."""
    out, seen = [], set()
    asof = f"{int(TODAY[5:7])}/{int(TODAY[8:10])}"
    for m in re.finditer(r'\{[^{}]*"link":"[^"]+"[^{}]*\}', src):
        try:
            x = json.loads(m.group(0).replace("<\\/", "</"))
        except Exception:
            continue
        ch, link = str(x.get("ch", "")), x.get("link", "")
        if not x.get("b") or link in seen:
            continue
        if ch.startswith("cp") and link.startswith("https://link.coupang.com/"):
            src_name = "쿠팡"
        elif ch.startswith("ts") and link.startswith("https://toss.shopping/"):
            src_name = "토스쇼핑"
        else:
            continue
        seen.add(link)
        p = x.get("p") or 0
        out.append({"b": x["b"], "src": src_name, "n": x.get("n", ""), "p": int(p) if str(p).isdigit() else 0, "link": link, "asof": asof})
    out.sort(key=lambda r: r["src"] != "쿠팡")
    return out


def deal_ok(x):
    """상품명이 브랜드명으로 시작하는 가격 비교 항목만 쓴다 (다른 브랜드·호환품 제외)."""
    b, n, link = x.get("b") or "", x.get("n") or "", x.get("link") or ""
    if not b or not n or not link.startswith("https://"):
        return False
    if not (link.startswith("https://link.coupang.com/") or link.startswith("https://toss.shopping/")):
        return False
    n = re.sub(r"^\s*(\[[^\]]*\]\s*)+", "", n)
    if re.search(r"강아지|고양이|반려|펫|DOG|CAT|호환", n, re.I):
        return False
    if not n.startswith(b):
        return False
    nx = n[len(b):len(b) + 1]
    return nx == "" or nx in " ,([·"


def main():
    items = load()
    deals = {}
    dp = os.path.join(BASE, "data/deals.json")
    if not os.path.exists(dp):
        dp = os.path.join(BASE, "deals.json")
    rows = None
    hp = os.path.join(BASE, "data/hotdeal.html")
    if os.path.exists(hp):
        rows = deals_from_hotdeal(open(hp, encoding="utf-8").read())
        if len(rows) < 20:
            rows = None
    if rows is None and os.path.exists(dp):
        rows = json.load(open(dp, encoding="utf-8"))
    if rows:
        for x in rows:
            if deal_ok(x) and len(deals.get(x["b"], [])) < 3:
                deals.setdefault(x["b"], []).append(x)
    # 쿠팡 브랜드 채우기 결과(12/15 수집, cp_brand.json): 찾아보기 데이터 파일과 가격 비교 보충
    cpb = []
    cp_path = os.path.join(BASE, "cp_brand.json")
    if os.path.exists(cp_path):
        for g in json.load(open(cp_path, encoding="utf-8")):
            for z in g.get("items", []):
                x = {"b": g["b"], "c": g.get("c", ""), "src": "쿠팡", "n": z.get("n", ""), "p": z.get("p") or 0,
                     "link": z.get("link", ""), "img": z.get("img", ""), "r": z.get("r"), "asof": CP_ASOF}
                if not deal_ok(x):
                    continue
                cpb.append(x)
                have = deals.get(x["b"], [])
                if len(have) < 3 and all(y["link"] != x["link"] for y in have):
                    deals.setdefault(x["b"], []).append(x)
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    urls = []
    d120 = (d(TODAY) - datetime.timedelta(days=120)).isoformat()
    seen_id = Counter(x["id"] for x in items)
    for x in items:
        if deal_path(x) and seen_id[x["id"]] == 1 and x["open"] >= d120:
            DEAL_OK[x["id"]] = 1
    by_b = defaultdict(list)
    for x in items:
        if x["b"]:
            by_b[x["b"]].append(x)
    brands = {b: sorted(a, key=lambda x: (x["open"], x["h"])) for b, a in by_b.items() if len(a) >= MIN_BRAND}
    bcat = {b: Counter(x["c"] for x in a).most_common(1)[0][0] for b, a in brands.items()}
    hcnt = Counter(x["h"] for x in items)
    has_sp = lambda h: hcnt[h] >= MIN_SELLER and bool(re.match(r"^[A-Za-z0-9._]{2,30}$", h or ""))

    # 브랜드 페이지
    for b, a in brands.items():
        up = [x for x in a if active(x)]
        past = [x for x in a if not active(x)][::-1][:20]
        sellers = len({x["h"] for x in a})
        prods = list(dict.fromkeys(x["e"] for x in a if x["e"]))[:4]
        priced = [x["p"] for x in up if x["p"]]
        cat = bcat[b]
        body = f'<h1>{e(b)} 공구 일정 · 공구가</h1>'
        body += f'<p class="lead">{e(b)}{josa(b, "은", "는")} 인스타그램 공동구매가 자주 열리는 {e(cat)} 브랜드입니다. 셀러 게시물에서 확인한 {e(b)} 공구 {len(a)}건(셀러 {sellers}명)을 날짜순으로 정리했습니다.' + (f' 주요 공구 상품은 {e(", ".join(prods))}입니다.' if prods else "") + '</p>'
        body += f'<div class="stats"><span>진행·예정 {len(up)}건</span><span>참여 셀러 {sellers}명</span>' + (f'<span>공구가 {won(min(priced))}부터</span>' if priced else "") + '</div>'
        body += f'<h2>진행 중·예정 {e(b)} 공구</h2>' + (f'<ul class="list">{"".join(li(x, b, False) for x in up)}</ul>' if up else '<p class="note">지금 확인된 공구가 없습니다. 새 공구가 확인되면 이 페이지에 추가됩니다.</p>')
        if deals.get(b):
            body += f'<h2>{e(b)} 온라인 최저가 (공구가 비교용)</h2><ul class="list">' + "".join(
                f'<li><span class="ph">{e(z["src"])}</span><div class="t"><b>{e(z["n"])}</b><small>{e(z["src"])} · {e(z.get("asof", TODAY))} 기준</small></div>' + (f'<span class="pr">{won(z["p"])}</span>' if z.get("p") else "") + f'<a class="tag on" href="{e(z["link"])}" rel="sponsored nofollow noopener" target="_blank">보기</a></li>' for z in deals[b]) + '</ul><p class="note">같은 상품이 아닐 수 있으니 구성과 용량을 함께 비교해 주세요. 이 포스팅은 쿠팡 파트너스·토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</p>'
        if past:
            body += f'<h2>지난 {e(b)} 공구</h2><ul class="list">{"".join(li(x, b, False) for x in past)}</ul>'
        sc = [(h, n) for h, n in Counter(x["h"] for x in a if x["h"]).most_common() if has_sp(h)][:8]
        if sc:
            body += f'<h2>{e(b)} 공구를 진행한 셀러</h2><div class="grid">' + "".join(f'<a href="/seller/{h}/"><b>@{e(h)}</b><small>{e(b)} 공구 {n}건</small></a>' for h, n in sc) + '</div>'
        others = sorted((ob for ob in brands if ob != b and bcat[ob] == cat), key=lambda ob: -len(brands[ob]))[:6]
        if others:
            body += f'<h2>같은 {e(cat)} 카테고리 브랜드</h2><div class="grid">' + "".join(f'<a href="/brand/{slug(ob)}/"><b>{e(ob)}</b><small>공구 {len(brands[ob])}건</small></a>' for ob in others) + '</div>'
        # 데이터로 확인되는 사실만으로 요약·FAQ 작성 (추정 금지)
        allp = [x["p"] for x in a if x["p"]]
        disc = [round((x["o"] - x["p"]) * 100 / x["o"]) for x in a if x["p"] and x["o"] > x["p"]]
        days = sorted((d(x["end"]) - d(x["open"])).days + 1 for x in a if not x["ne"] and x["end"] >= x["open"])
        dmed = days[len(days) // 2] if days else 0
        nxt = [x for x in up if x["open"] > TODAY]
        now = [x for x in up if x["open"] <= TODAY]
        last = max(a, key=lambda x: x["open"])
        r30 = sum(1 for x in a if x["open"] >= (d(TODAY) - datetime.timedelta(days=30)).isoformat() and x["open"] <= TODAY)
        facts = [f'홈플레이스가 확인한 {e(b)} 공구는 {len(a)}건(오픈일 {md(a[0]["open"])}~{md(last["open"])})이고, 셀러 {sellers}명이 참여했습니다.']
        if r30:
            facts.append(f'최근 30일 동안 새로 열린 공구는 {r30}건입니다.')
        if allp:
            facts.append(f'공구가는 {won(min(allp))}' + (f'~{won(max(allp))}' if max(allp) != min(allp) else '') + ' 사이였습니다.')
        if len(disc) >= 2:
            facts.append(f'정가가 함께 표시된 공구 {len(disc)}건의 할인율은 {min(disc)}~{max(disc)}%였습니다.')
        if dmed:
            facts.append(f'마감일이 정해진 공구는 보통 {dmed}일 동안 진행됐습니다.')
        body += f'<h2>{e(b)} 공구 한눈에</h2><p>' + " ".join(facts) + '</p>'
        if nxt:
            qa1 = f'{md(nxt[0]["open"])}에 @{nxt[0]["h"]} 공구가 열릴 예정입니다. 예정된 공구는 모두 {len(nxt)}건입니다.'
        elif now:
            qa1 = f'지금 진행 중인 공구가 {len(now)}건 있습니다. 새로 예정된 공구는 아직 확인되지 않았습니다.'
        else:
            qa1 = f'지금 예정된 공구는 확인되지 않았습니다. 가장 최근 공구는 {md(last["open"])}에 열렸습니다.'
        faq = [(f'{b} 다음 공구는 언제 열리나요?', qa1)]
        if allp:
            faq.append((f'{b} 공구가는 얼마인가요?', f'지금까지 확인된 공구가는 {won(min(allp))}' + (f'~{won(max(allp))}' if max(allp) != min(allp) else '') + '입니다. 구성과 셀러에 따라 다르니 셀러 게시물에서 최종 가격을 확인해 주세요.'))
        if dmed:
            faq.append((f'{b} 공구는 보통 며칠 동안 하나요?', f'마감일이 정해진 {len(days)}건 기준으로 보통 {dmed}일 동안 진행됐습니다.'))
        faq.append((f'{b} 공구는 어디서 구매하나요?', '각 셀러의 인스타그램 게시물에 안내된 구매 링크에서 구매합니다. 홈플레이스는 판매하지 않고 공구 일정과 가격만 모아 보여 줍니다.'))
        body += f'<h2>{e(b)} 공구 자주 묻는 질문</h2>' + "".join(f'<h3 style="font-size:15px;margin:16px 0 4px">{e(q)}</h3><p style="margin:0">{e(ans)}</p>' for q, ans in faq)
        lds = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in faq]}]
        if up:
            lds.append({"@context": "https://schema.org", "@type": "ItemList", "name": f"{b} 진행 중·예정 공구", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": f'{x["b"]} {x["e"]} ({md(x["open"])}' + (" 오픈)" if x["ne"] else "~" + md(x["end"]) + ")") + f' @{x["h"]}', **({"url": x["post"]} if x["post"] else {})} for i, x in enumerate(up[:20])]})
        body += '<p class="note">가격과 기간은 셀러 게시물 기준이며, 셀러 사정에 따라 바뀔 수 있습니다. 최종 조건은 셀러 게시물에서 확인해 주세요.</p>'
        desc = f'{b} 인스타 공동구매 일정과 공구가 정리. 진행 중·예정 공구 {len(up)}건, 참여 셀러 {sellers}명.' + (f' 공구가 {won(min(priced))}부터.' if priced else "")
        urls.append(page(f"/brand/{slug(b)}/", f"{b} 공구 일정 · 공구가 정리 | 홈플레이스", desc, body,
                         [("공구 정보", "/"), (cat, f"/category/{slug(cat)}/"), (b, f"/brand/{slug(b)}/")], lds))

    # 카테고리 페이지
    for cat in CATS:
        bl = sorted((b for b in brands if bcat[b] == cat), key=lambda b: -len(brands[b]))
        up = sorted([x for x in items if x["c"] == cat and active(x)], key=lambda x: x["open"])
        if not bl and not up:
            continue
        body = f'<h1>{e(cat)} 공구 일정 · 브랜드 모음</h1><p class="lead">인스타그램 {e(cat)} 공동구매를 브랜드별·날짜별로 모았습니다. 진행 중·예정 공구 {len(up)}건, 공구가 자주 열리는 브랜드 {len(bl)}곳입니다.</p>'
        if bl:
            body += f'<h2>{e(cat)} 공구 브랜드</h2><div class="grid">' + "".join(f'<a href="/brand/{slug(b)}/"><b>{e(b)}</b><small>공구 {len(brands[b])}건 · 진행·예정 {sum(1 for x in brands[b] if active(x))}건</small></a>' for b in bl) + '</div>'
        if up:
            body += f'<h2>진행 중·예정 {e(cat)} 공구</h2><ul class="list">{"".join(li(x) for x in up[:80])}</ul>'
        urls.append(page(f"/category/{slug(cat)}/", f"{cat} 공구 일정 · 브랜드 모음 | 홈플레이스", f"인스타 {cat} 공동구매 일정과 공구가를 브랜드별로 정리. 진행 중·예정 {len(up)}건.", body,
                         [("공구 정보", "/"), (cat, f"/category/{slug(cat)}/")]))

    # 주간 공구 일정 페이지 (지난 4주 ~ 다음 주)
    ORD = ["첫째", "둘째", "셋째", "넷째", "다섯째"]
    def wk_label(mon):
        thu = mon + datetime.timedelta(days=3)
        return f"{thu.month}월 {ORD[(thu.day - 1) // 7]} 주"
    t = d(TODAY)
    this_mon = t - datetime.timedelta(days=t.weekday())
    weeks = []
    for k in range(-4, 2):
        mon = this_mon + datetime.timedelta(weeks=k)
        sun = mon + datetime.timedelta(days=6)
        ms, ss = mon.isoformat(), sun.isoformat()
        opens = sorted([x for x in items if ms <= x["open"] <= ss], key=lambda x: (x["open"], x["b"], x["h"]))
        closes = sorted([x for x in items if not x["ne"] and x["open"] < ms and ms <= x["end"] <= ss], key=lambda x: (x["end"], x["b"]))
        if not opens and not closes:
            continue
        if k < 0 and len(opens) < 10:
            continue
        weeks.append((k, mon, sun, opens, closes))
    for i, (k, mon, sun, opens, closes) in enumerate(weeks):
        lab = wk_label(mon)
        rng = f"{mon.month}/{mon.day}~{sun.month}/{sun.day}"
        when = "이번 주" if k == 0 else ("다음 주" if k == 1 else ("지난주" if k == -1 else ""))
        nb = len({x["b"] for x in opens if x["b"]})
        cats = Counter(x["c"] for x in opens if x["c"]).most_common(3)
        body = f'<h1>{lab} 인스타 공구 일정 ({rng})</h1>'
        body += f'<p class="lead">{rng}{(" " + when) if when else ""}에 열리는 인스타그램 공동구매 {len(opens)}건(브랜드 {nb}곳)을 날짜별로 정리했습니다.' + (f' {", ".join(c for c, _ in cats)} 공구가 많습니다.' if cats else "") + (f' 이 주에 마감하는 공구 {len(closes)}건도 함께 확인하세요.' if closes else "") + '</p>'
        body += f'<div class="stats"><span>오픈 {len(opens)}건</span><span>브랜드 {nb}곳</span>' + (f'<span>마감 {len(closes)}건</span>' if closes else "") + '</div>'
        for j in range(7):
            day = (mon + datetime.timedelta(days=j)).isoformat()
            a = [x for x in opens if x["open"] == day]
            if a:
                body += f'<h2>{mdw(day)} 오픈 공구 {len(a)}건</h2><ul class="list">{"".join(li(x) for x in a[:40])}</ul>' + (f'<p class="note">외 {len(a) - 40}건은 공구 캘린더에서 볼 수 있습니다.</p>' if len(a) > 40 else "")
        if closes:
            body += f'<h2>{lab} 마감 공구</h2><ul class="list">{"".join(li(x) for x in closes[:40])}</ul>'
        bl = [b for b, _ in Counter(x["b"] for x in opens if x["b"] in brands).most_common(8)]
        if bl:
            body += '<h2>이 주에 공구가 많은 브랜드</h2><div class="grid">' + "".join(f'<a href="/brand/{slug(b)}/"><b>{e(b)}</b><small>이 주 공구 {sum(1 for x in opens if x["b"] == b)}건</small></a>' for b in bl) + '</div>'
        nav = []
        if i > 0:
            pm = weeks[i - 1][1]
            nav.append(f'<a href="/week/{pm.isoformat()}/"><b>← {wk_label(pm)}</b><small>이전 주 공구 일정</small></a>')
        if i < len(weeks) - 1:
            nm = weeks[i + 1][1]
            nav.append(f'<a href="/week/{nm.isoformat()}/"><b>{wk_label(nm)} →</b><small>다음 주 공구 일정</small></a>')
        if nav:
            body += '<h2>다른 주 공구 일정</h2><div class="grid">' + "".join(nav) + '</div>'
        body += '<p class="note">가격과 기간은 셀러 게시물 기준이며 바뀔 수 있습니다. 마감일이 정해지지 않은 공구는 오픈일만 표시합니다.</p>'
        desc = f"{lab}({rng}) 인스타 공동구매 일정. 오픈 공구 {len(opens)}건, 브랜드 {nb}곳" + (f", 마감 {len(closes)}건" if closes else "") + "을 날짜별로 정리."
        urls.append(page(f"/week/{mon.isoformat()}/", f"{lab} 인스타 공구 일정 ({rng}) | 홈플레이스", desc, body,
                         [("공구 정보", "/"), ("주간 공구 일정", "/week/"), (lab, f"/week/{mon.isoformat()}/")]))
    if weeks:
        body = '<h1>주간 인스타 공구 일정</h1><p class="lead">한 주 동안 열리는 인스타그램 공동구매를 주 단위로 모았습니다. 매일 두 번 새 공구를 반영합니다.</p><div class="grid">'
        body += "".join(f'<a href="/week/{mon.isoformat()}/"><b>{wk_label(mon)}' + (" · 이번 주" if k == 0 else (" · 다음 주" if k == 1 else "")) + f'</b><small>{mon.month}/{mon.day}~{sun.month}/{sun.day} · 오픈 {len(o)}건</small></a>' for k, mon, sun, o, c in reversed(weeks)) + '</div>'
        urls.append(page("/week/", "주간 인스타 공구 일정 | 홈플레이스", "이번 주·다음 주 인스타 공동구매 일정을 주 단위로 정리. 주별 오픈·마감 공구와 브랜드.", body,
                         [("공구 정보", "/"), ("주간 공구 일정", "/week/")]))

    # 셀러 페이지 (공구 2건 이상 셀러, 인스타 계정명만 표시)
    by_h = defaultdict(list)
    for x in items:
        if re.match(r"^[A-Za-z0-9._]{2,30}$", x["h"]):
            by_h[x["h"]].append(x)
    sellers = {h: sorted(a, key=lambda x: (x["open"], x["b"])) for h, a in by_h.items() if len(a) >= MIN_SELLER}
    for h, a in sellers.items():
        up = [x for x in a if active(x)]
        past = [x for x in a if not active(x)][::-1][:20]
        bl = [b for b, _ in Counter(x["b"] for x in a if x["b"]).most_common()]
        cats = [c for c, _ in Counter(x["c"] for x in a if x["c"]).most_common(3)]
        nxt = [x for x in up if x["open"] > TODAY]
        now = [x for x in up if x["open"] <= TODAY]
        last = max(a, key=lambda x: x["open"])
        prof = f"https://www.instagram.com/{h}/"
        body = f'<h1>@{e(h)} 인스타 공구 일정</h1>'
        body += f'<p class="lead">인스타그램 셀러 @{e(h)}의 공동구매를 날짜순으로 정리했습니다. 홈플레이스가 셀러 게시물에서 확인한 공구는 {len(a)}건(오픈일 {md(a[0]["open"])}~{md(last["open"])})이고, 브랜드 {len(bl)}곳을 진행했습니다.' + (f' 주로 {e(", ".join(cats))} 공구를 엽니다.' if cats else "") + '</p>'
        body += f'<div class="stats"><span>진행·예정 {len(up)}건</span><span>전체 공구 {len(a)}건</span><span>브랜드 {len(bl)}곳</span><a class="tag on" href="{e(prof)}" rel="nofollow noopener" target="_blank" style="align-self:center">인스타 프로필</a></div>'
        body += f'<h2>@{e(h)} 진행 중·예정 공구</h2>' + (f'<ul class="list">{"".join(li(x) for x in up)}</ul>' if up else '<p class="note">지금 확인된 공구가 없습니다. 새 공구가 확인되면 이 페이지에 추가됩니다.</p>')
        if bl:
            body += f'<h2>@{e(h)} 공구 브랜드</h2><div class="grid">' + "".join(
                (f'<a href="/brand/{slug(b)}/"><b>{e(b)}</b><small>이 셀러 공구 {sum(1 for x in a if x["b"] == b)}건</small></a>' if b in brands
                 else f'<a><b>{e(b)}</b><small>이 셀러 공구 {sum(1 for x in a if x["b"] == b)}건</small></a>') for b in bl[:12]) + '</div>'
        if past:
            body += f'<h2>@{e(h)} 지난 공구</h2><ul class="list">{"".join(li(x) for x in past)}</ul>'
        if nxt:
            qa1 = f'{md(nxt[0]["open"])}에 ' + (f'{nxt[0]["b"]} ' if nxt[0]["b"] else "") + f'공구가 열릴 예정입니다. 예정된 공구는 모두 {len(nxt)}건입니다.'
        elif now:
            qa1 = f'지금 진행 중인 공구가 {len(now)}건 있습니다. 새로 예정된 공구는 아직 확인되지 않았습니다.'
        else:
            qa1 = f'지금 예정된 공구는 확인되지 않았습니다. 가장 최근 공구는 {md(last["open"])}에 열렸습니다.'
        faq = [(f'@{h} 다음 공구는 언제인가요?', qa1)]
        if bl:
            faq.append((f'@{h} 셀러는 어떤 브랜드 공구를 하나요?', f'지금까지 {", ".join(bl[:5])}' + (f' 등 브랜드 {len(bl)}곳' if len(bl) > 5 else "") + ' 공구를 진행했습니다.'))
        faq.append((f'@{h} 공구는 어디서 구매하나요?', f'@{h}의 인스타그램 공구 게시물에 안내된 구매 링크에서 구매합니다. 홈플레이스는 판매하지 않고 공구 일정만 모아 보여 줍니다.'))
        body += f'<h2>@{e(h)} 공구 자주 묻는 질문</h2>' + "".join(f'<h3 style="font-size:15px;margin:16px 0 4px">{e(q)}</h3><p style="margin:0">{e(ans)}</p>' for q, ans in faq)
        body += '<p class="note">셀러 게시물의 공개 정보만 정리합니다. 셀러 본인이 이 페이지 삭제를 원하면 contact@b-label.kr로 알려 주세요. 확인 후 바로 내립니다.</p>'
        lds = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in faq]}]
        if up:
            lds.append({"@context": "https://schema.org", "@type": "ItemList", "name": f"@{h} 진행 중·예정 공구", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": f'{x["b"]} {x["e"]}'.strip() + f' ({md(x["open"])}' + (" 오픈)" if x["ne"] else "~" + md(x["end"]) + ")"), **({"url": x["post"]} if x["post"] else {})} for i, x in enumerate(up[:20])]})
        desc = f'인스타 셀러 @{h}의 공동구매 일정. 진행 중·예정 {len(up)}건, 전체 {len(a)}건, 브랜드 {len(bl)}곳' + (f'({", ".join(bl[:3])} 등)' if bl else "") + '.'
        urls.append(page(f"/seller/{h}/", f"@{h} 공구 일정 · 인스타 공동구매 모음 | 홈플레이스", desc, body,
                         [("공구 정보", "/"), ("셀러별 공구", "/seller/"), (f"@{h}", f"/seller/{h}/")], lds))
    if sellers:
        order = sorted(sellers, key=lambda h: (-sum(1 for x in sellers[h] if active(x)), -len(sellers[h]), h))
        body = f'<h1>셀러별 인스타 공구 일정</h1><p class="lead">공구를 2건 이상 연 인스타그램 셀러 {len(sellers)}명의 공동구매를 셀러별로 모았습니다. 진행 중·예정 공구가 많은 순입니다.</p><div class="grid">'
        body += "".join(f'<a href="/seller/{h}/"><b>@{e(h)}</b><small>진행·예정 {sum(1 for x in sellers[h] if active(x))}건 · 전체 {len(sellers[h])}건</small></a>' for h in order) + '</div>'
        urls.append(page("/seller/", "셀러별 인스타 공구 일정 | 홈플레이스", f"인스타 공구 셀러 {len(sellers)}명의 공동구매 일정을 셀러별로 정리.", body,
                         [("공구 정보", "/"), ("셀러별 공구", "/seller/")]))

    # 공구별 페이지 (/deal/G0001/) — 검색 결과에 공구가·마감일이 보이도록 Product·Offer 구조화 데이터 포함
    hcnt2 = Counter(x["h"] for x in items)
    for x in items:
        if not DEAL_OK.get(x["id"]):
            continue
        b, h = x["b"], x["h"]
        nm = (f'{b} {x["e"]}'.strip()) or x["c"]
        tag = f'[{b}X{h}]' if b else f'[@{h}]'
        is_act = active(x)
        lab, cls = status(x) if is_act else ("종료된 공구", "end")
        endtxt = (f'{d(x["end"]).month}월 {d(x["end"]).day}일까지' if not x["ne"] else f'{d(x["open"]).month}월 {d(x["open"]).day}일 오픈')
        pr = ""
        if x["p"]:
            pr = f'공구가 {x["p"]:,}원' + ("부터" if x["pf"] else "")
            if x["o"] > x["p"]:
                pr += f'(정가 {x["o"]:,}원, {round((x["o"] - x["p"]) * 100 / x["o"])}% 할인)'
        up = unit_price(x)
        desc = f'{nm} 인스타 공동구매' + (f' - {pr}' if pr else '') + f', {endtxt}. 셀러 @{h} 진행.' + (f' {up}.' if up else '') + (' 종료된 공구입니다.' if not is_act else '')
        title = f'{tag} {x["e"] or nm} 공동구매' + (f' {x["p"]:,}원' if x["p"] and not x["pf"] else '') + ' | 홈플레이스'
        body = f'<h1>{e(tag)} {e(x["e"] or nm)} 공동구매</h1>'
        body += f'<div class="stats"><span class="tag {cls}">{lab}</span><span>{e(md(x["open"]))}' + (" 오픈" if x["ne"] else f'~{e(md(x["end"]))}') + '</span>' + (f'<span>{e(pr)}</span>' if pr else '<span>공구가 셀러 게시물 확인</span>') + (f'<span>{e(up)}</span>' if up else '') + '</div>'
        if x["img"]:
            body += f'<p><img src="{e(x["img"])}" alt="{e(nm)}" style="width:100%;max-width:360px;border-radius:12px;background:#f2f2ef"></p>'
        facts = [f'인스타그램 셀러 @{e(h)}가 진행하는 {e(nm)} 공동구매입니다.']
        facts.append(f'오픈일은 {mdw(x["open"])}' + (f', 마감일은 {mdw(x["end"])}입니다.' if not x["ne"] else '이고 마감일은 공지되지 않았습니다.'))
        if pr:
            facts.append(e(pr) + '입니다.' + (' 옵션에 따라 가격이 다르며 가장 낮은 가격 기준입니다.' if x["pf"] else ''))
        else:
            facts.append('공구가는 셀러 게시물에서 확인해 주세요.')
        body += '<p class="lead">' + " ".join(facts) + '</p>'
        if x["post"]:
            body += f'<div class="cta" style="margin:18px 0"><p>구매는 셀러 게시물에 안내된 링크에서 합니다. 홈플레이스는 판매하지 않습니다.</p><a href="{e(x["post"])}" rel="nofollow noopener" target="_blank">공구 게시물 보기</a></div>'
        if deals.get(b):
            body += f'<h2>{e(b)} 온라인 최저가 (공구가 비교용)</h2><ul class="list">' + "".join(
                f'<li><span class="ph">{e(z["src"])}</span><div class="t"><b>{e(z["n"])}</b><small>{e(z["src"])} · {e(z.get("asof", TODAY))} 기준</small></div>' + (f'<span class="pr">{won(z["p"])}</span>' if z.get("p") else "") + f'<a class="tag on" href="{e(z["link"])}" rel="sponsored nofollow noopener" target="_blank">보기</a></li>' for z in deals[b]) + '</ul><p class="note">같은 상품이 아닐 수 있으니 구성과 용량을 함께 비교해 주세요. 이 포스팅은 쿠팡 파트너스·토스쇼핑 쉐어링크 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</p>'
        sib = [y for y in brands.get(b, []) if y is not x and active(y)][:6] if b else []
        if sib:
            body += f'<h2>다른 {e(b)} 공구</h2><ul class="list">{"".join(li(y) for y in sib)}</ul>'
        links = []
        if b in brands:
            links.append(f'<a href="/brand/{slug(b)}/"><b>{e(b)} 공구 일정 전체</b><small>공구 {len(brands[b])}건</small></a>')
        if hcnt2[h] >= MIN_SELLER and re.match(r"^[A-Za-z0-9._]{2,30}$", h):
            links.append(f'<a href="/seller/{h}/"><b>@{e(h)} 공구 일정</b><small>공구 {hcnt2[h]}건</small></a>')
        if x["c"] in CATS:
            links.append(f'<a href="/category/{slug(x["c"])}/"><b>{e(x["c"])} 공구 모음</b><small>카테고리</small></a>')
        if links:
            body += '<h2>더 보기</h2><div class="grid">' + "".join(links) + '</div>'
        body += '<p class="note">가격·구성·기간은 셀러 게시물과 판매처가 최종 기준이며 바뀔 수 있습니다. 정정·삭제 요청은 contact@b-label.kr로 보내 주세요.</p>'
        lds = []
        prod = {"@context": "https://schema.org", "@type": "Product", "name": f'{nm} 공동구매', "description": desc}
        if b:
            prod["brand"] = {"@type": "Brand", "name": b}
        if x["img"]:
            prod["image"] = [x["img"]]
        if x["p"] and not x["pf"]:
            off = {"@type": "Offer", "price": x["p"], "priceCurrency": "KRW",
                   "availability": "https://schema.org/InStock" if is_act and x["open"] <= TODAY else ("https://schema.org/PreOrder" if is_act else "https://schema.org/Discontinued"),
                   "seller": {"@type": "Person", "name": f"@{h}", "url": f"https://www.instagram.com/{h}/"}}
            if not x["ne"]:
                off["priceValidUntil"] = x["end"]
            if x["post"]:
                off["url"] = x["post"]
            prod["offers"] = off
            lds.append(prod)
        crumbs = [("공구 정보", "/")] + ([(x["c"], f"/category/{slug(x['c'])}/")] if x["c"] in CATS else []) + ([(b, f"/brand/{slug(b)}/")] if b in brands else []) + [(f'{x["e"] or nm}', deal_path(x))]
        urls.append(page(deal_path(x), title, desc, body, crumbs, lds, x["img"]))

    # 허브
    up_all = [x for x in items if active(x)]
    body = f'<h1>인스타 공구 브랜드별 정보</h1><p class="lead">홈플레이스가 셀러 게시물에서 확인한 인스타그램 공동구매를 브랜드별로 정리했습니다. 지금 진행 중·예정 공구 {len(up_all)}건, 브랜드 {len(brands)}곳입니다.</p>'
    if weeks:
        cur = [w for w in weeks if w[0] == 0] or weeks[-1:]
        k0, m0, s0, o0, c0 = cur[0]
        body += f'<h2>주간 공구 일정</h2><div class="grid"><a href="/week/{m0.isoformat()}/"><b>{wk_label(m0)} 공구 일정</b><small>{m0.month}/{m0.day}~{s0.month}/{s0.day} · 오픈 {len(o0)}건</small></a><a href="/week/"><b>전체 주간 일정</b><small>지난주·다음 주 공구</small></a></div>'
    body += '<h2>카테고리</h2><div class="grid">' + "".join(f'<a href="/category/{slug(c)}/"><b>{e(c)}</b><small>브랜드 {sum(1 for b in brands if bcat[b]==c)}곳</small></a>' for c in CATS if any(bcat[b] == c for b in brands)) + '</div>'
    top = sorted(brands, key=lambda b: (-sum(1 for x in brands[b] if active(x)), -len(brands[b])))[:30]
    if sellers:
        body += '<h2>공구가 많은 셀러</h2><div class="grid">' + "".join(f'<a href="/seller/{h}/"><b>@{e(h)}</b><small>진행·예정 {sum(1 for x in sellers[h] if active(x))}건</small></a>' for h in order[:12]) + '<a href="/seller/"><b>전체 셀러 보기 →</b><small>셀러 ' + str(len(sellers)) + '명</small></a></div>'
    body += '<h2>공구가 많은 브랜드</h2><div class="grid">' + "".join(f'<a href="/brand/{slug(b)}/"><b>{e(b)}</b><small>{e(bcat[b])} · 진행·예정 {sum(1 for x in brands[b] if active(x))}건</small></a>' for b in top) + '</div>'
    site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": "홈플레이스", "alternateName": ["홈플레이스 공구 정보", "홈플레이스 공구 캘린더"], "url": HOST + "/"}
    urls.insert(0, page("/", "인스타 공구 브랜드별 정보 · 공구 일정과 공구가 | 홈플레이스", f"인스타 공동구매를 브랜드별로 정리. 진행 중·예정 공구 {len(up_all)}건, 브랜드 {len(brands)}곳의 공구 일정과 공구가.", body, [("공구 정보", "/")], site_ld))

    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{HOST}{u}</loc><lastmod>{TODAY}</lastmod></url>\n" for u in urls) + "</urlset>\n"
    open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8").write(sm)
    open(os.path.join(OUT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\n\nSitemap: {HOST}/sitemap.xml\n")
    open(os.path.join(OUT, "CNAME"), "w").write("info.homeplace.kr\n")
    top_l = sorted(brands, key=lambda b: (-sum(1 for x in brands[b] if active(x)), -len(brands[b])))[:40]
    llms = [f"# 홈플레이스 공구 정보 (info.homeplace.kr)", "",
            f"> 인스타그램 공동구매(공구)를 브랜드별·카테고리별·주별로 정리한 정보 사이트. 셀러 게시물에서 확인한 공구 일정과 공구가를 모은다. 판매는 하지 않는다. 매일 갱신(마지막 갱신 {TODAY}). 운영: 주식회사 비레이블, 문의 contact@b-label.kr", "",
            f"- 지금 진행 중·예정 공구 {len(up_all)}건, 브랜드 페이지 {len(brands)}곳",
            "- 가격과 기간은 셀러 게시물 기준이며 바뀔 수 있다. 쿠팡·토스쇼핑 가격은 표시된 기준일의 가격이다.", "",
            "## 주요 페이지", "", f"- [공구 정보 허브]({HOST}/): 카테고리·주간 일정·브랜드 목록",
            f"- [주간 공구 일정]({HOST}/week/): 주 단위 오픈·마감 공구",
            f"- [셀러별 공구 일정]({HOST}/seller/): 인스타 셀러별 진행 중·지난 공구",
            f"- [공구 캘린더]({MAIN}/calendar): 날짜별 공구 (홈플레이스 본 사이트)",
            f"- [핫딜]({MAIN}/hotdeal): 공구 브랜드의 쿠팡·토스쇼핑 가격 비교",
            f"- [운영 안내]({MAIN}/about)", "", "## 카테고리", ""]
    llms += [f"- [{c} 공구]({HOST}/category/{slug(c)}/)" for c in CATS if any(bcat[b] == c for b in brands)]
    llms += ["", "## 공구가 많은 브랜드", ""] + [f"- [{b} 공구 일정]({HOST}/brand/{slug(b)}/): {bcat[b]}, 공구 {len(brands[b])}건" for b in top_l]
    llms += ["", f"전체 페이지 목록: {HOST}/sitemap.xml", ""]
    open(os.path.join(OUT, "llms.txt"), "w", encoding="utf-8").write("\n".join(llms))
    open(os.path.join(OUT, ".nojekyll"), "w").write("")
    # 찾아보기(homeplace.kr/browse)가 불러 쓰는 데이터 파일
    os.makedirs(os.path.join(OUT, "data"), exist_ok=True)
    # 찾아보기 공구 데이터(G): 브랜드별 공구 일정 작업의 HOME3와 같은 형식·조건(진행 중·예정)
    t3 = (d(TODAY) - datetime.timedelta(days=3)).isoformat()
    t1 = (d(TODAY) - datetime.timedelta(days=1)).isoformat()
    gl = []
    for x in items:
        if not (x["open"] >= t3 if x["ne"] else x["end"] >= t1):
            continue
        o = {"c": x["c"], "n": (x["b"] + " " + x["e"]).strip(), "b": x["b"], "handle": x["h"], "open": x["open"],
             "end": x["end"], "ne": x["ne"], "p": x["p"] or 0, "o": x["o"] or 0, "u": "", "post": x["post"],
             "profile": f"https://www.instagram.com/{x['h']}/"}
        if x["img"]:
            o["img"] = x["img"]
        gl.append(o)
    bdata = {
        "updated": TODAY,
        "g": gl,
        "brands": {b: f"{HOST}/brand/{slug(b)}/" for b in brands},
        "cp": [{"t": "deal", "c": x["c"], "n": x["n"], "b": x["b"], "s": "", "p": x["p"], "o": 0,
                "u": "쿠팡 · 로켓배송" if x.get("r") else "쿠팡", "link": x["link"], "img": x["img"], "m": 1} for x in cpb],
    }
    open(os.path.join(OUT, "data", "browse.json"), "w", encoding="utf-8").write(
        json.dumps(bdata, ensure_ascii=False, separators=(",", ":")))
    open(os.path.join(OUT, "404.html"), "w", encoding="utf-8").write(f'<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=/"><a href="/">홈플레이스 공구 정보</a>')
    print(json.dumps({"items": len(items), "active": len(up_all), "brands": len(brands), "pages": len(urls)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
