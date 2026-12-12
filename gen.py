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


def load():
    rows = json.load(open(os.path.join(BASE, "data/sheet.json"), encoding="utf-8"))
    head, body = rows[0], rows[1:]
    ix = {h: i for i, h in enumerate(head)}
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
            "h": g("계정").lstrip("@"), "b": g("브랜드"), "e": g("상품"), "c": c,
            "open": g("오픈일"), "end": end or g("오픈일"), "ne": 0 if end else 1,
            "p": num(g("공구가")), "o": num(g("정가")), "post": g("게시물 URL"),
            "img": g("이미지 URL"), "pf": "가격: 판매페이지" in g("메모"),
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


def page(path, title, desc, body, crumbs, ld=None):
    url = HOST + path
    bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": HOST + p} for i, (n, p) in enumerate(crumbs)]}
    lds = [bc] + ([ld] if ld else [])
    cr = " › ".join(f'<a href="{p}">{e(n)}</a>' for n, p in crumbs[:-1]) + (" › " if len(crumbs) > 1 else "") + e(crumbs[-1][0])
    doc = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{e(url)}"><meta name="naver-site-verification" content="6295fa1f87964d18022aef5005835b35c98c1c8e">
<meta property="og:type" content="website"><meta property="og:site_name" content="홈플레이스 공구 정보"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{e(url)}">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">
<style>{CSS}</style>
{''.join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False).replace('</', '<\\/') + '</script>' for x in lds)}
</head><body><header><div class="w"><a class="logo" href="/">홈플레이스 공구 정보</a><nav><a href="{MAIN}/calendar">공구 캘린더</a><a href="{MAIN}/hotdeal">핫딜</a><a class="x" href="{MAIN}/">홈플레이스</a></nav></div></header>
<main class="w"><div class="crumb">{cr}</div>{body}
<div class="cta"><p>날짜별로 오늘 열리고 닫히는 공구는 공구 캘린더에서 한눈에 볼 수 있습니다.</p><a href="{MAIN}/calendar">공구 캘린더</a></div></main>
<footer><div class="w">홈플레이스는 판매하지 않고, 셀러 게시물에서 확인한 공구 일정과 가격을 모아 보여 줍니다. 가격·기간은 셀러 게시물이 기준이며 바뀔 수 있습니다. 쿠팡 파트너스, 토스쇼핑 쉐어링크 등 제휴 링크로 일정액의 수수료를 받을 수 있습니다.<br>운영 주식회사 비레이블 · 마지막 갱신 {e(TODAY)} · <a href="{MAIN}/about">운영 안내</a></div></footer></body></html>"""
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
    return f'<li>{img}<div class="t"><b>{e(name)}</b><small>{per} · {seller}</small></div>' + (f'<span class="pr">{pr}</span>' if pr else "") + f'<span class="tag {cls}">{lab}</span></li>'


def main():
    items = load()
    deals = {}
    dp = os.path.join(BASE, "data/deals.json")
    if not os.path.exists(dp):
        dp = os.path.join(BASE, "deals.json")
    if os.path.exists(dp):
        for x in json.load(open(dp, encoding="utf-8")):
            deals.setdefault(x["b"], []).append(x)
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    urls = []
    by_b = defaultdict(list)
    for x in items:
        if x["b"]:
            by_b[x["b"]].append(x)
    brands = {b: sorted(a, key=lambda x: (x["open"], x["h"])) for b, a in by_b.items() if len(a) >= MIN_BRAND}
    bcat = {b: Counter(x["c"] for x in a).most_common(1)[0][0] for b, a in brands.items()}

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
        others = sorted((ob for ob in brands if ob != b and bcat[ob] == cat), key=lambda ob: -len(brands[ob]))[:6]
        if others:
            body += f'<h2>같은 {e(cat)} 카테고리 브랜드</h2><div class="grid">' + "".join(f'<a href="/brand/{slug(ob)}/"><b>{e(ob)}</b><small>공구 {len(brands[ob])}건</small></a>' for ob in others) + '</div>'
        body += '<p class="note">가격과 기간은 셀러 게시물 기준이며, 셀러 사정에 따라 바뀔 수 있습니다. 최종 조건은 셀러 게시물에서 확인해 주세요.</p>'
        desc = f'{b} 인스타 공동구매 일정과 공구가 정리. 진행 중·예정 공구 {len(up)}건, 참여 셀러 {sellers}명.' + (f' 공구가 {won(min(priced))}부터.' if priced else "")
        urls.append(page(f"/brand/{slug(b)}/", f"{b} 공구 일정 · 공구가 정리 | 홈플레이스", desc, body,
                         [("공구 정보", "/"), (cat, f"/category/{slug(cat)}/"), (b, f"/brand/{slug(b)}/")]))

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

    # 허브
    up_all = [x for x in items if active(x)]
    body = f'<h1>인스타 공구 브랜드별 정보</h1><p class="lead">홈플레이스가 셀러 게시물에서 확인한 인스타그램 공동구매를 브랜드별로 정리했습니다. 지금 진행 중·예정 공구 {len(up_all)}건, 브랜드 {len(brands)}곳입니다.</p>'
    body += '<h2>카테고리</h2><div class="grid">' + "".join(f'<a href="/category/{slug(c)}/"><b>{e(c)}</b><small>브랜드 {sum(1 for b in brands if bcat[b]==c)}곳</small></a>' for c in CATS if any(bcat[b] == c for b in brands)) + '</div>'
    top = sorted(brands, key=lambda b: (-sum(1 for x in brands[b] if active(x)), -len(brands[b])))[:30]
    body += '<h2>공구가 많은 브랜드</h2><div class="grid">' + "".join(f'<a href="/brand/{slug(b)}/"><b>{e(b)}</b><small>{e(bcat[b])} · 진행·예정 {sum(1 for x in brands[b] if active(x))}건</small></a>' for b in top) + '</div>'
    urls.insert(0, page("/", "인스타 공구 브랜드별 정보 · 공구 일정과 공구가 | 홈플레이스", f"인스타 공동구매를 브랜드별로 정리. 진행 중·예정 공구 {len(up_all)}건, 브랜드 {len(brands)}곳의 공구 일정과 공구가.", body, [("공구 정보", "/")]))

    sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{HOST}{u}</loc><lastmod>{TODAY}</lastmod></url>\n" for u in urls) + "</urlset>\n"
    open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8").write(sm)
    open(os.path.join(OUT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\n\nSitemap: {HOST}/sitemap.xml\n")
    open(os.path.join(OUT, "CNAME"), "w").write("info.homeplace.kr\n")
    open(os.path.join(OUT, ".nojekyll"), "w").write("")
    open(os.path.join(OUT, "404.html"), "w", encoding="utf-8").write(f'<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=/"><a href="/">홈플레이스 공구 정보</a>')
    print(json.dumps({"items": len(items), "active": len(up_all), "brands": len(brands), "pages": len(urls)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
