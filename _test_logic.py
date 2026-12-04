#!/usr/bin/env python3
"""index.html 의 앱 스크립트를 QuickJS로 실제 실행해 로직을 검증한다.

DOM은 최소 스텁으로 대신하고, 렌더 결과 HTML을 세어 확인한다.
(브라우저 렌더는 배포 후 라이브 페이지에서 따로 확인)

2026-12-02 개편: 같은 날 올라온 기록(사진첩 제외)을 하루 한 장의 카드로 묶고,
그 안 썸네일을 가로로 슬라이드하며 누르면 상세 모달(사진 + 기록 정보)이 열린다.
"""
import html
import json
import pathlib
import re
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
DATA = json.loads((ROOT / "archive.json").read_text(encoding="utf-8"))
ALL_ENTRIES = DATA["entries"]
# 구매품(goods)은 타임라인·갤러리·캘린더에 나오지 않는 전용 구역이다 —
# 화면 계산의 기준이 되는 목록에서는 빼고, 아래 [2b]에서 따로 검사한다.
HIDDEN_PLATFORMS = {"goods"}
ENTRIES = [e for e in ALL_ENTRIES if e.get("platform") not in HIDDEN_PLATFORMS]
GOODS_ENTRIES = [e for e in ALL_ENTRIES if e.get("platform") in HIDDEN_PLATFORMS]
MEDIA = [e for e in ENTRIES if e.get("media")]

m = re.search(r"<script>\s*(\(function\(\)\{.*?\}\)\(\);)\s*</script>", HTML, re.S)
if not m:
    sys.exit("앱 스크립트를 찾지 못했습니다")
APP = m.group(1)
if "</script" in APP.lower():
    sys.exit("스크립트에 </script 문자열이 있습니다")

fallback = json.dumps(DATA, ensure_ascii=True, separators=(",", ":"))


def tl(e):
    t = list(e.get("thumbs") or [])
    if not t and e.get("thumb"):
        t = [e["thumb"]]
    return t


def by_day(rows):
    out = {}
    for e in rows:
        out.setdefault(e["date"], []).append(e)
    return out


def sorted_rows(rows):
    """앱의 filtered() 정렬과 같은 순서(날짜+시각 내림차순, 같은 값은 원래 순서)"""
    return sorted(rows, key=lambda e: str(e["date"]) + " " + str(e.get("time") or "00:00"), reverse=True)


def bundle_days(rows):
    """사진첩(fan)을 뺀 기록이 하루에 2건 이상이면 그 날은 통합 카드 1장"""
    out = {}
    for e in sorted_rows(rows):
        if e["platform"] == "fan":
            continue
        out.setdefault(e["date"], []).append(e)
    return {d: v for d, v in out.items() if len(v) > 1}


def single_entries(rows):
    """타임라인에서 단독 카드로 그려지는 기록(통합 카드에 들어간 기록은 제외)"""
    bundles = bundle_days(rows)
    out = []
    for d, items in by_day(rows).items():
        if d in bundles:
            out += [e for e in items if e["platform"] == "fan"]
        else:
            out += items
    return out


def units_of(rows):
    by = by_day(rows)
    bundles = bundle_days(rows)
    n = 0
    for d, items in by.items():
        if d in bundles:
            n += len(items) - len(bundles[d]) + 1
        else:
            n += len(items)
    return n, len(bundles)


# ---------------------------------------------------------------- 같은 키워드 모아보기
# index.html keywordOf()/kwMatch()/kwMergedOf() 와 같은 규칙 (플랫폼·매체 이름은 키워드가 아니다)
KEY_STOP = set("""
피드 릴스 영상 사진 쇼츠 소장 드라이브 저장분 스토리 게시물 캡처 사진첩 공지 기사 보도 뉴스
유튜브 웨이보 인스타 인스타그램 샤오홍슈 rednote 레드노트 도우인 트위터 x 더쿠 웨이디안 카톡방
2인 촬영
""".split()) | {"윤식아 놀자", "안고독한 김윤식", "인스타 라이브", "도우인 라이브", "프롬 라이브"}


def kw_clean(s):
    s = re.sub(r"^[\s\[\]【】〈〉]+", "", str(s))
    return re.sub(r"[\s\[\]】〉]+$", "", s).strip()


def kw_norm(s):
    return re.sub(r"[\s\[\]【】〈〉《》「」\"'’“”·,.\-_:;#|]", "", str(s).lower())


def keyword_of(e):
    for t in (e.get("tags") or []):
        t = kw_clean(t)
        if not t or t.lower() in KEY_STOP:
            continue
        if len(t) < 2 and not re.search(r"[0-9A-Za-z]", t):
            continue
        return t
    return ""


def kw_match(a, b):
    x, y = kw_norm(a), kw_norm(b)
    if not x or not y:
        return False
    if x == y:
        return True
    return len(x) >= 2 and len(y) >= 2 and (x in y or y in x)


def kw_merged(own, rows):
    key = keyword_of(own[0]) if own else ""
    seen = {e["id"] for e in own}
    extra = []
    if key:
        for e in rows:
            if e["id"] in seen:
                continue
            if any(kw_match(key, t) for t in (e.get("tags") or [])):
                extra.append(e)
    out = list(own) + extra
    out.sort(key=lambda e: str(e["date"]) + " " + str(e.get("time") or "00:00"), reverse=True)
    return {"key": key, "list": out, "own": list(own),
            "days": len({e["date"] for e in out})}


def detail_list(own, rows):
    """상세 페이지가 기본으로 보여 주는 목록 (같은 키워드 다른 날이 없으면 그 카드만)"""
    mg = kw_merged(own, rows)
    use = len(mg["list"]) > len(own) and mg["days"] > 1
    return (mg["list"] if use else list(own)), mg, use


def _mmdd(iso):
    s = str(iso)
    return s[5:7] + "." + s[8:10]


def no_merge_spec(rows):
    """같은 키워드 다른 날 기록이 없어 모아보기 배지가 뜨지 않아야 하는 단독 카드"""
    by = by_day(rows)
    bundles = bundle_days(rows)
    singles = []
    for day, items in by.items():
        if day in bundles:
            singles += [e for e in items if e["platform"] == "fan"]
        else:
            singles += items
    for e in sorted(singles, key=lambda x: x["date"], reverse=True):
        if not keyword_of(e):
            continue
        if kw_merged([e], rows)["days"] == 1:
            return e["id"]
    return ""



def expected_shape(rows):
    """카드·스트립·배지·아이콘·제목 개수를 데이터에서 계산"""
    by = by_day(rows)
    bundles = bundle_days(rows)
    exp = {"units": 0, "bundles": len(bundles), "strips": 0, "badges": 0,
           "picos": 0, "h3": 0, "images": sum(len(tl(e)) for e in rows)}
    for d, items in by.items():
        if d in bundles:
            exp["units"] += 1
            exp["h3"] += 1
            exp["picos"] += sum(max(1, len(tl(e))) for e in bundles[d])
            exp["strips"] += 1
            fans = [e for e in items if e["platform"] == "fan"]
        else:
            fans = items
        for e in fans:
            exp["units"] += 1
            exp["h3"] += 1
            if tl(e):
                exp["strips"] += 1
            if len(tl(e)) > 1:
                exp["badges"] += 1
    return exp


_prev_newest_bundle = max(bundle_days(ENTRIES), default="")

harness = r"""
var __registry = {};
function El(id){
  this.id = id; this.innerHTML = ""; this.textContent = ""; this.value = "";
  this.hidden = false; this.attrs = {}; this._h = {}; this.style = {};
}
El.prototype.setAttribute = function(k, v){ this.attrs[k] = String(v); };
El.prototype.getAttribute = function(k){ return this.attrs[k]; };
El.prototype.removeAttribute = function(k){ delete this.attrs[k]; };
El.prototype.addEventListener = function(t, f){ this._h[t] = f; };
El.prototype.focus = function(){};
El.prototype.closest = function(){ return null; };
El.prototype.querySelectorAll = function(){ return []; };
El.prototype.appendChild = function(){};

var __tabs = [];
["timeline", "gallery", "profile"].forEach(function(v){
  var b = new El("tab-" + v);
  b.setAttribute("data-view", v);
  b.setAttribute("aria-selected", v === "timeline" ? "true" : "false");
  __tabs.push(b);
});

var document = {
  readyState: "complete",
  getElementById: function(id){
    if (!__registry[id]) __registry[id] = new El(id);
    return __registry[id];
  },
  querySelectorAll: function(sel){ return sel === ".tab" ? __tabs : []; },
  addEventListener: function(){}
};
var window = { scrollTo: function(){} };
var setTimeout = function(fn){ return fn(); };
var clearTimeout = function(){};
var fetch = function(){
  return { then: function(){ return this; }, catch: function(cb){ cb(); return this; } };
};

__registry["boot-fallback"] = new El("boot-fallback");
__registry["boot-fallback"].textContent = FALLBACK;

var __ls = {};
var localStorage = {
  getItem: function(k){ return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function(k, v){ __ls[k] = String(v); },
  removeItem: function(k){ delete __ls[k]; }
};

function countCards(html){
  return count(html, '<article class="card"') + count(html, 'class="card daybundle');
}
function count(html, needle){
  var n = 0, i = 0;
  while ((i = html.indexOf(needle, i)) !== -1) { n++; i += needle.length; }
  return n;
}
function tab(v){ for (var i=0;i<__tabs.length;i++) if (__tabs[i].attrs["data-view"]===v) return __tabs[i]; }

var out = {};
""".replace("FALLBACK", json.dumps(fallback)) + APP + r"""

var view = __registry["view"];

/* 1. 타임라인 */
out.cards = countCards(view.innerHTML);
out.days = count(view.innerHTML, '<section class="tlrow');
out.images = count(view.innerHTML, '<img src="assets/');
out.strips = count(view.innerHTML, '<div class="strip"') + count(view.innerHTML, 'class="strip dstrip"');
out.badges = count(view.innerHTML, '<span class="morebadge"');
out.picos = count(view.innerHTML, 'class="pico"');
out.phCells = count(view.innerHTML, 'class="simg ph first"');
out.calCells = count(__registry["cal"].innerHTML, 'class="calcell');
out.calTrip = count(__registry["cal"].innerHTML, 'calcell trip');
out.calLabels = count(__registry["cal"].innerHTML, 'class="ev');
out.calAll = __registry["cal"].innerHTML;
out.calNav = count(__registry["cal"].innerHTML, 'data-calnav');
out.tagAdds = count(view.innerHTML, 'data-tagadd=');
out.tagDels = count(view.innerHTML, 'data-tagdel=');
out.tagbarHidden = __registry["tagbar"].hidden;
out.linkbtns = count(view.innerHTML, 'class="linkbtn"');
out.h1 = count(view.innerHTML, "<h3>");
out.badHtml = view.innerHTML.indexOf("undefined") !== -1 || view.innerHTML.indexOf("NaN") !== -1;
out.countText = __registry["count"].innerHTML;
out.infoText = __registry["info"].innerHTML;
out.chips = count(__registry["chips"].innerHTML, 'data-platform=');
out.firstTitle = (view.innerHTML.match(/<h3>([^<]*)<\/h3>/) || ["",""])[1];
out.firstTitleRaw = String(view.innerHTML.match(/<h3>([^<]*)<\/h3>/) || ["",""])[1];
out.firstDate = (view.innerHTML.match(/<span class="d">([^<]*)</) || ["",""])[1].trim();
out.vchip = count(__registry["chips"].innerHTML, 'data-videos=');
out.vbadges = count(view.innerHTML, 'class="vbadge"');
out.playBtns = count(view.innerHTML, 'data-play=');
out.memobtns = count(view.innerHTML, 'class="memobtn');
out.bundleCards = count(view.innerHTML, 'class="card daybundle');
out.bundleToggles = count(view.innerHTML, 'data-bundle=');
out.shotAttrs = count(view.innerHTML, '<div class="simg');
out.pairBadges = count(view.innerHTML, '\u{1F465} \uCEE4\uD50C');
out.shotWithIdx = 0;
(function(){
  var re = /<div class="simg[^>]*>/g, mm;
  while ((mm = re.exec(view.innerHTML))) { if (mm[0].indexOf('data-shot="') !== -1) out.shotWithIdx++; }
})();

/* 카드 한 장의 HTML만 잘라 오기 */
function segOf(id){
  var tag = 'data-bundlecard="' + id + '"';
  var i = view.innerHTML.indexOf(tag);
  if (i === -1) return "";
  var start = view.innerHTML.lastIndexOf('<article', i);
  var next = view.innerHTML.indexOf('<article', i + tag.length);
  return view.innerHTML.slice(start, next === -1 ? view.innerHTML.length : next);
}
function secOf(ds){
  var tag = 'id="d-' + ds + '"';
  var i = view.innerHTML.indexOf(tag);
  if (i === -1) return "";
  var j = view.innerHTML.indexOf('<section class="tlrow', i + tag.length);
  return view.innerHTML.slice(i, j === -1 ? view.innerHTML.length : j);
}

/* 1a. 12.02 하루 통합 카드 */
var dec2 = segOf("2026-12-02");
out.dec2Len = dec2.length;
out.dec2Title = html_unescape((dec2.match(/<h3>([^<]*)<\/h3>/) || ["",""])[1]);
out.dec2Count = (dec2.match(/class="bcount">([^<]*)</) || ["",""])[1];
out.dec2Time = (dec2.match(/class="btime">([^<]*)</) || ["",""])[1];
out.dec2Chips = count(dec2, 'class="cat"');
out.dec2Pico = count(dec2, 'class="pico"');
out.dec2Cells = count(dec2, '<div class="simg');
out.dec2Ph = count(dec2, 'class="simg ph');
out.dec2Strip = count(dec2, 'class="strip dstrip"');
out.dec2Shots = (dec2.match(/data-shot="(\d+)"/g) || []).map(function(x){ return x.replace(/[^0-9]/g, ""); });
out.dec2PicoColors = (dec2.match(/class="pico" style="background:(#[0-9A-Fa-f]{6})/g) || []).map(function(x){
  return x.slice(x.lastIndexOf(":") + 1);
});
out.dec2HasXhs = dec2.indexOf("샤오홍슈") !== -1;
out.dec2HasIg = dec2.indexOf("인스타") !== -1;
out.dec2Section = secOf("2026-12-02");
out.dec2SectionBundles = count(out.dec2Section, 'class="card daybundle');
out.dec2SectionHasOwnVideos = out.dec2Section.indexOf('data-entry="2026-12-02-own-videos"') !== -1;
out.dec2SectionTitle = out.dec2Section.indexOf("소장 영상 18편") !== -1;

/* 1b. 단독 카드는 그대로 */
out.secSingle = SEC_SINGLE;
out.singleHasBundle = out.secSingle.indexOf('class="card daybundle') !== -1;
out.singleHasPlain = out.secSingle.indexOf('<article class="card"') !== -1;
out.singleHasSum = out.secSingle.indexOf('class="sum"') !== -1;

/* 2. 플랫폼 필터 */
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "instagram"; } }; } } });
out.igCards = countCards(view.innerHTML);
out.igBadges = count(view.innerHTML, '인스타');
out.igOnly = view.innerHTML.indexOf(">공식·X<") === -1 && view.innerHTML.indexOf(">기사·행사<") === -1;
out.igSecNov19 = "";
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "xiaohongshu"; } }; } } });
out.xhsFilterNov19 = secOf("2026-11-19");
out.xhsFilterNov19Bundle = count(out.xhsFilterNov19, 'class="card daybundle');
out.xhsFilterNov19Cards = countCards(out.xhsFilterNov19);
out.xhsFilterCards = countCards(view.innerHTML);
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "all"; } }; } } });
out.allCards = countCards(view.innerHTML);

/* 2b. 구매품 구역 — 기본 타임라인·갤러리에는 없고, 필터 줄 구석 버튼으로만 연다 */
out.tlHasGoods = view.innerHTML.indexOf(GOODS_ID) !== -1;
out.tlHasGoodsThumb = view.innerHTML.indexOf(GOODS_THUMB) !== -1;
out.chipGoodsHTML = String(__registry["chipgoods"].innerHTML || "");
out.chipGoodsPressed0 = String(__registry["chipgoods"].attrs["aria-pressed"] || "");
out.chipGoodsCount = (out.chipGoodsHTML.match(/class="n">(\d+)</) || ["", ""])[1];
__registry["chipgoods"]._h["click"]({});
out.chipGoodsPressed1 = String(__registry["chipgoods"].attrs["aria-pressed"] || "");
out.goodsHTML = view.innerHTML;
out.goodsCards = count(view.innerHTML, 'data-goods="');
out.goodsFigs = count(view.innerHTML, '<button type="button" class="gfig');
out.goodsShotAttrs = count(view.innerHTML, 'data-shot="');
out.goodsImages = count(view.innerHTML, '<img src="assets/');
out.goodsCalHidden = __registry["cal"].hidden === true;
out.goodsInfo = String(__registry["info"].innerHTML || "");
out.goodsBadHtml = view.innerHTML.indexOf("undefined") !== -1 || view.innerHTML.indexOf("NaN") !== -1;
out.goodsShot = -1; out.goodsLbOpen = null; out.goodsLbEntry = ""; out.goodsLbImg = "";
var __gg = /class="gfig[^"]*" data-shot="(\d+)"/.exec(view.innerHTML);
if (__gg) {
  out.goodsShot = Number(__gg[1]);
  __registry["view"]._h["click"]({ target: { closest: function(sel){
    return sel === "[data-shot]" ? { getAttribute: function(){ return String(out.goodsShot); } } : null; } } });
  out.goodsLbOpen = __registry["lb"].hidden === false;
  out.goodsLbEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
  out.goodsLbImg = String(__registry["lbimg"].src || "");
  __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
}
tab("gallery")._h["click"]();
out.galleryGoodsTiles = count(view.innerHTML, 'class="gtile');
out.galleryGoodsHasThumb = view.innerHTML.indexOf(GOODS_THUMB) !== -1;
tab("timeline")._h["click"]();
__registry["chipgoods"]._h["click"]({});
out.chipGoodsPressed2 = String(__registry["chipgoods"].attrs["aria-pressed"] || "");
out.goodsClosed = view.innerHTML.indexOf('class="goods view-enter"') === -1;
out.afterGoodsCards = countCards(view.innerHTML);
/* 닫은 뒤 갤러리(전체)에도 구매품이 없다 */
tab("gallery")._h["click"]();
out.galleryAllHasGoods = view.innerHTML.indexOf(GOODS_THUMB) !== -1;
tab("timeline")._h["click"]();

/* 3. 검색 */
__registry["q"].value = "마카오";
__registry["q"]._h["input"]();
out.searchCards = countCards(view.innerHTML);
out.searchInfo = __registry["info"].innerHTML;
__registry["q"].value = "없는키워드zzz";
__registry["q"]._h["input"]();
out.emptyShown = view.innerHTML.indexOf("조건에 맞는 기록이 없어요") !== -1;
out.emptyBtn = view.innerHTML.indexOf("filter 초기화") !== -1 || view.innerHTML.indexOf("reset-filters") !== -1;
__registry["reset-filters"]._h["click"]();
out.afterReset = countCards(view.innerHTML);

/* 3b. 캘린더 셀 클릭 → 타임라인 이동 */
__registry["cal"]._h["click"]({ target: { closest: function(sel){ return sel === "[data-caldate]" ? { getAttribute: function(){ return "2026-11-15"; } } : null; } } });
out.afterCalClickCards = countCards(view.innerHTML);
out.afterCalClickDate = (view.innerHTML.match(/<span class="d">([^<]*)</) || ["",""])[1].trim();
__registry["cal"]._h["click"]({ target: { closest: function(sel){ return sel === "[data-calnav]" ? { getAttribute: function(){ return "-1"; } } : null; } } });
out.calTrip = count(__registry["cal"].innerHTML, 'calcell trip');
out.calLabels = count(__registry["cal"].innerHTML, 'class="ev');

/* 3c. 캘린더 날짜 클릭 → 날짜 상세(일정·여행·기록) */
function calNav(n){
  __registry["cal"]._h["click"]({ target: { closest: function(sel){ return sel === "[data-calnav]" ? { getAttribute: function(){ return String(n); } } : null; } } });
}
function calCell(ds){
  __registry["cal"]._h["click"]({ target: { closest: function(sel){ return sel === "[data-caldate]" ? { getAttribute: function(){ return ds; } } : null; } } });
}
function calBtn(sel){
  __registry["cal"]._h["click"]({ target: { closest: function(s){ return s === sel ? { getAttribute: function(){ return "1"; } } : null; } } });
}
calNav(1);                       /* 12월로 복귀 */
calCell("2026-12-02");
out.detDec2 = __registry["cal"].innerHTML;
out.detSelPressed = count(__registry["cal"].innerHTML, 'aria-pressed="true"');
out.detViewCards = countCards(view.innerHTML);
calCell("2026-12-02");            /* 같은 날짜 다시 → 닫힘 */
out.detClosed = count(__registry["cal"].innerHTML, 'class="caldet"');
calCell("2026-12-18");            /* 미래 일정, 기록 없음 */
out.detDec18 = __registry["cal"].innerHTML;
calCell("2026-12-03");            /* 기간 일정 두 건 */
out.detDec3 = __registry["cal"].innerHTML;
calCell("2026-12-25");            /* 아무 일정도 없는 날 */
out.detEmptyDay = __registry["cal"].innerHTML;
calCell("2026-11-15");            /* 여행 구간 + 기록 있는 날 */
out.detNov15 = __registry["cal"].innerHTML;
out.detNov15Cards = countCards(view.innerHTML);
calCell("2026-12-04");            /* 구매품만 있는 날 — 기록 수에 안 잡혀야 한다 */
out.detDec4 = __registry["cal"].innerHTML;
out.detDec4Cards = countCards(view.innerHTML);
calNav(1);                        /* 1월(투어 일정)까지 이동 */
calCell("2027-01-10");
out.detJan10 = __registry["cal"].innerHTML;
calBtn("[data-calgoday]");        /* 타임라인으로 이동 */
out.detJumpDet = count(__registry["cal"].innerHTML, 'class="caldet"');
out.detJumpCards = countCards(view.innerHTML);
calBtn("[data-calclose]");        /* 닫기 버튼 */
out.detCloseBtn = count(__registry["cal"].innerHTML, 'class="caldet"');

/* 4. 정렬 */
__registry["sort-asc"]._h["click"]();
out.ascFirstTitle = String((view.innerHTML.match(/<h3>([^<]*)<\/h3>/) || ["",""])[1]);
out.ascFirstDate = (view.innerHTML.match(/<span class="d">([^<]*)</) || ["",""])[1].trim();
out.ascPressed = __registry["sort-asc"].attrs["aria-pressed"] + "/" + __registry["sort-desc"].attrs["aria-pressed"];
__registry["sort-desc"]._h["click"]();
out.descFirstDate = (view.innerHTML.match(/<span class="d">([^<]*)</) || ["",""])[1].trim();

/* 5. 갤러리 */
tab("gallery")._h["click"]();
out.gcards = count(view.innerHTML, 'class="gcard"');
out.gtiles = count(view.innerHTML, 'class="gtile');
out.gbadHref = view.innerHTML.indexOf('href="#"') !== -1;
out.gradients = count(view.innerHTML, "linear-gradient(140deg");
out.gimages = count(view.innerHTML, '<img src="assets/');
out.tabSel = __tabs.map(function(b){ return b.attrs["data-view"] + ":" + b.attrs["aria-selected"]; }).join(",");
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "xiaohongshu"; } }; } } });
out.xhsGtiles = count(view.innerHTML, 'class="gtile');
out.xhsBadge = count(view.innerHTML, '샤오홍슈');
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "youtube,press"; } }; } } });
out.ypCards = count(view.innerHTML, 'class="gtile');
out.ypMix = count(view.innerHTML, '>유튜브<') > 0 && count(view.innerHTML, '>기사·행사<') > 0;
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "all"; } }; } } });

/* 6. 프로필 */
tab("profile")._h["click"]();
out.olinks = count(view.innerHTML, 'class="olink"');
out.sitems = count(view.innerHTML, 'class="sitem"');
out.ddays = count(view.innerHTML, 'class="dday');
out.hasName = view.innerHTML.indexOf("박시우") !== -1;
out.hasUpcoming = view.innerHTML.indexOf("D-") !== -1 || view.innerHTML.indexOf("진행 중") !== -1;

/* 7. 타임라인 복귀 */
__registry["go-timeline"]._h["click"]();
out.backCards = countCards(view.innerHTML);
out.backTab = __tabs[0].attrs["aria-selected"];

/* 8. 상세 모달 — 통합 카드 썸네일 클릭 */
function clickShot(idx){
  __registry["view"]._h["click"]({ target: { closest: function(sel){
    return sel === "[data-shot]" ? { getAttribute: function(){ return String(idx); } } : null; } } });
}
function lbInfo(){
  return {
    hidden: __registry["lb"].hidden === true ? "closed" : "open",
    entry: String(__registry["lbdetail"].attrs["data-entry"] || ""),
    title: String(__registry["lbtitle"].textContent || ""),
    plat: String(__registry["lbplat"].innerHTML || ""),
    cap: String(__registry["lbcap"].textContent || ""),
    sum: String(__registry["lbsum"].textContent || ""),
    tags: String(__registry["lbtags"].innerHTML || ""),
    links: String(__registry["lblinks"].innerHTML || ""),
    img: String(__registry["lbimg"].src || ""),
    imgHidden: __registry["lbimg"].hidden === true,
    phHidden: __registry["lbph"].hidden === true,
    frameHidden: __registry["lbvid"].hidden === true
  };
}
var dec2shots = out.dec2Shots;
out.d0 = null;
if (dec2shots.length){
  clickShot(Number(dec2shots[0]));
  out.d0 = lbInfo();
  out.pos0 = String(__registry["lbpos"].textContent || "");
  __registry["lbnext"]._h["click"]({ stopPropagation: function(){} });
  out.d1 = lbInfo();
  out.pos1 = String(__registry["lbpos"].textContent || "");
  /* 카드의 마지막 사진에서 한 번 더 → 다음 카드의 사진/영상으로 이어진다 */
  clickShot(Number(dec2shots[dec2shots.length - 1]));
  out.cardLastPos = String(__registry["lbpos"].textContent || "");
  __registry["lbnext"]._h["click"]({ stopPropagation: function(){} });
  out.afterCard = lbInfo();
  out.afterCardPos = String(__registry["lbpos"].textContent || "");
  /* 첫 사진에서 뒤로 → 앞 카드(이전 기록)의 마지막 사진 */
  clickShot(Number(dec2shots[0]));
  __registry["lbprev"]._h["click"]({ stopPropagation: function(){} });
  out.beforeCard = lbInfo();
  out.beforeCardPos = String(__registry["lbpos"].textContent || "");
  /* 스트림 처음·끝에서는 더 넘어가지 않는다 */
  clickShot(0);
  for (var q2 = 0; q2 < 5; q2++) __registry["lbprev"]._h["click"]({ stopPropagation: function(){} });
  out.dFirst = lbInfo();
  out.firstPos = String(__registry["lbpos"].textContent || "");
  for (var q3 = 0; q3 < 3000; q3++) __registry["lbnext"]._h["click"]({ stopPropagation: function(){} });
  out.dLast = lbInfo();
  out.lastPos = String(__registry["lbpos"].textContent || "");
  __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  out.dClosed = __registry["lb"].hidden === true;
}

/* 8c. 영상 재생 중 다음으로 · 플로팅 화살표 · 상세 서랍 */
if (VID_STEP_IDX >= 0){
  clickShot(VID_STEP_IDX);
  out.vStepFromSrc = String(__registry["lbvid"].attrs["src"] || "");
  __registry["lbnext"]._h["click"]({ stopPropagation: function(){} });
  out.vStepToSrc = String(__registry["lbvid"].attrs["src"] || "");
  out.vStepToImg = __registry["lbimg"].hidden === false;
  out.vStepPos = String(__registry["lbpos"].textContent || "");
  __registry["lbprev"]._h["click"]({ stopPropagation: function(){} });
  out.vBackSrc = String(__registry["lbvid"].attrs["src"] || "");
  out.vArrowPrev = String(__registry["lbprev"].innerHTML || "‹");
  out.vArrowNext = String(__registry["lbnext"].innerHTML || "›");
  __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
}

/* 8b. 썸네일이 없는 기록도 상세는 열린다 */
var noThumb = NO_THUMB_ID;
out.noThumbId = noThumb;
var noThumbShot = -1;
(function(){
  var re = /<div class="simg ph first" data-shot="(\d+)"/g, mm;
  while ((mm = re.exec(view.innerHTML))) {
    var i = Number(mm[1]);
    /* 그 샷이 어떤 기록인지 확인 */
    noThumbShot = i;
    break;
  }
})();
out.noThumbShot = noThumbShot;

/* 9. 영상 임베드 */
var _fb = JSON.parse(__registry["boot-fallback"].textContent);
var _drv = _fb.entries.filter(function(e){ return e.embed && /drive\.google\.com/.test(e.embed); })[0];
function __closestPlay(sel){
  if (sel === "[data-play]") return { getAttribute: function(){ return _drv.id; } };
  return null;
}
__registry["view"]._h["click"]({ target: { closest: __closestPlay } });
out.vidSrc = String(__registry["lbvid"].attrs["src"] || "");
out.vidFrameVisible = __registry["lbvid"].hidden === false;
out.vidImgHidden = __registry["lbimg"].hidden === true;
out.vidLbOpen = __registry["lb"].hidden === false;
out.vidTitle = String(__registry["lbcap"].textContent || "");
out.vidEntry = _drv.id;
out.vidDetail = String(__registry["lbdetail"].attrs["data-entry"] || "");
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
out.vidLbClosed = __registry["lb"].hidden === true;

/* 10. 수정 메모(사진·카드) + 모아 복사 */
function __shot0(sel){ return sel === "[data-shot]" ? { getAttribute: function(){ return "0"; } } : null; }
function __memoStore(){ return JSON.parse(__ls["siwoo:memos"] || "{}"); }
__registry["view"]._h["click"]({ target: { closest: __shot0 } });
out.memoPanelOpen = __registry["lbmemo"].hidden === false;
out.memoTarget0 = String(__registry["lbmtarget"].textContent || "");
out.memoInput0 = String(__registry["lbmtext"].value || "");
__registry["lbmtext"].value = "10/19 MLB로 이동";
__registry["lbmsave"]._h["click"]({ stopPropagation: function(){} });
out.memoBarShown = __registry["memobar"].hidden === false;
out.memoCount1 = String(__registry["memocount"].textContent || "");
out.memoPhotoBadges = count(view.innerHTML, 'class="pmemo"');
out.memoBtnsOn = count(view.innerHTML, 'class="memobtn on"');
out.memoStore1 = Object.keys(__memoStore()).length;
out.memoKey1 = Object.keys(__memoStore())[0] || "";
__registry["lbnext"]._h["click"]({ stopPropagation: function(){} });
out.memoTargetNext = String(__registry["lbmtarget"].textContent || "");
out.memoInputNext = String(__registry["lbmtext"].value || "");
__registry["lbmtext"].value = "삭제";
__registry["lbmsave"]._h["click"]({ stopPropagation: function(){} });
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
out.memoPanelClosed = __registry["lbmemo"].hidden === true;
out.memoStore2 = Object.keys(__memoStore()).length;

var firstId = (view.innerHTML.match(/data-entry="([^"]+)"/) || ["", ""])[1];
function __memoBtn(sel){ return sel === "[data-memo]" ? { getAttribute: function(){ return firstId; } } : null; }
__registry["view"]._h["click"]({ target: { closest: __memoBtn } });
out.memoModalOpen = __registry["memobox"].hidden === false;
out.memoModalTitle = String(__registry["memotitle"].textContent || "");
__registry["memotext"].value = "날짜 2026-09-24";
__registry["memosave"]._h["click"]({});
out.memoModalClosed = __registry["memobox"].hidden === true;
out.memoStore3 = Object.keys(__memoStore()).length;
out.memoFirstId = firstId;

__registry["memocopy"]._h["click"]({});
out.memoCopyShown = __registry["copybox"].hidden === false;
out.memoCopyText = String(__registry["copytext"].value || "");
out.memoCopyLines = out.memoCopyText.split("\n").filter(function(x){ return x.indexOf("- [") === 0; }).length;
__registry["copyclose"]._h["click"]({});
out.memoCopyClosed = __registry["copybox"].hidden === true;

/* 사진 메모 수정·삭제 */
__registry["view"]._h["click"]({ target: { closest: __shot0 } });
out.memoReopenInput = String(__registry["lbmtext"].value || "");
__registry["lbmtext"].value = "10/19 MLB로 이동 (확인)";
__registry["lbmsave"]._h["click"]({ stopPropagation: function(){} });
out.memoStoreEdit = Object.keys(__memoStore()).length;
out.memoEditedText = String(__memoStore()[out.memoKey1] && __memoStore()[out.memoKey1].text || "");
__registry["lbmdel"]._h["click"]({ stopPropagation: function(){} });
out.memoAfterDel = Object.keys(__memoStore()).length;
out.memoBadgeAfterDel = count(view.innerHTML, 'class="pmemo"');
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });

/* 전체 비우기(2단계) */
__registry["memoclear"]._h["click"]({});
out.memoClearArmed = String(__registry["memoclear"].textContent || "");
__registry["memoclear"]._h["click"]({});
out.memoCleared = Object.keys(__memoStore()).length;
out.memoBarHiddenAfterClear = __registry["memobar"].hidden === true;
__registry["memocopy"]._h["click"]({});
out.memoCopyAfterClear = __registry["copybox"].hidden === true;

/* 11. 통합 카드 제목 모음 */
out.bundleNames = (function(){
  var parts = view.innerHTML.split('data-bundlecard="');
  var map = {};
  for (var i = 1; i < parts.length; i++) {
    var part = parts[i];
    var key = part.slice(0, part.indexOf('"'));
    var h3 = part.match(/<h3>([^<]*)<\/h3>/);
    map[key] = h3 ? html_unescape(h3[1]) : "";
  }
  return map;
})();

/* 12. 모달에서 태그 수정 — 묶인 게시물도 고칠 수 있다 */
clickShot(Number(out.dec2Shots[0]));
out.tagModalOpen = __registry["lb"].hidden === false;
out.tagModalEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
out.tagModalAdd = count(__registry["lbtags"].innerHTML, "data-tagadd=");
out.tagModalDel = count(__registry["lbtags"].innerHTML, "data-tagdel=");
out.tagModalTags = String(__registry["lbtags"].innerHTML || "");
var __spec = out.tagModalEntry + "|" + TAG_FIRST;
__registry["lb"]._h["click"]({ target: { closest: function(sel){
  return sel === "[data-tagdel]" ? { getAttribute: function(){ return __spec; } } : null; } } });
out.tagStoreAfter = JSON.parse(__ls["siwoo:tagOverrides"] || "{}");
out.tagModalAfter = String(__registry["lbtags"].innerHTML || "");
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
out.tagModalClosed = __registry["lb"].hidden === true;

/* 13. 썸네일 클릭 — 영상 썸네일은 바로 재생, 사진 썸네일은 사진(회귀 방지) */
var __mVid = /<div class="simg vid" data-shot="(\d+)"/.exec(view.innerHTML);
var __mPh = /<div class="simg" data-shot="(\d+)"/.exec(view.innerHTML);
out.vthumbShot = __mVid ? Number(__mVid[1]) : -1;
out.pthumbShot = __mPh ? Number(__mPh[1]) : -1;
out.vthumbBadges = count(view.innerHTML, 'class="vplay"');
if (out.vthumbShot >= 0){
  clickShot(out.vthumbShot);
  out.vOpen = __registry["lb"].hidden === false;
  out.vFrameSrc = String(__registry["lbvid"].attrs["src"] || "");
  out.vFrameShown = __registry["lbvid"].hidden === false;
  out.vImgHidden = __registry["lbimg"].hidden === true;
  out.vEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
  out.vCap = String(__registry["lbcap"].textContent || "");
  __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  out.vClosed = __registry["lb"].hidden === true;
  out.vFrameCleared = !__registry["lbvid"].attrs["src"];
}
if (out.pthumbShot >= 0){
  clickShot(out.pthumbShot);
  out.pImg = String(__registry["lbimg"].src || "");
  out.pFrameShown = __registry["lbvid"].hidden === false;
  out.pImgShown = __registry["lbimg"].hidden === false;
  __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
}
/* 14. 카드 겉면 · 게시물 상세 페이지 */
out.cardSum = count(view.innerHTML, 'class="sum"');
out.cardKw = count(view.innerHTML, 'class="kw"');
out.cardSrc = count(view.innerHTML, 'class="src"');
out.cardDetail = count(view.innerHTML, 'data-detail=');
out.detailSpec = ((view.innerHTML.match(/data-detail="([^"]+)"/) || ["", ""])[1]);
out.dpageOpen = null;
if (out.detailSpec){
  __registry["view"]._h["click"]({ target: { closest: function(sel){
    return sel === "[data-detail]" ? { getAttribute: function(){ return out.detailSpec; } } : null; } } });
  out.dpageOpen = __registry["dpage"].hidden === false;
  out.dwrap = String(__registry["dwrap"].innerHTML || "");
  out.dbarMeta = String(__registry["dbarmeta"].textContent || "");
  out.dtitle = String((out.dwrap.match(/<h1 class="dtitle">([^<]*)<\/h1>/) || ["",""])[1]);
  out.dkw = count(out.dwrap, 'class="dkw"');
  out.dlinks = count(out.dwrap, 'class="linkbtn');
  out.detailMemo = count(out.dwrap, 'data-memo=');
  out.detailPlay = count(out.dwrap, 'data-play=');
  var __mm = /data-shot="(\d+)"/.exec(out.dwrap);
  out.detailShot = __mm ? Number(__mm[1]) : -1;
  out.detailLbOpen = null;
  if (out.detailShot >= 0){
    __registry["dpage"]._h["click"]({ target: { closest: function(sel){
      return sel === "[data-shot]" ? { getAttribute: function(){ return String(out.detailShot); } } : null; } } });
    out.detailLbOpen = __registry["lb"].hidden === false;
    out.detailLbEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
    out.detailLbPos = String(__registry["lbpos"].textContent || "");
    __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  }
  __registry["dpage"]._h["click"]({ target: { closest: function(sel){
    return sel === "[data-dclose]" ? { getAttribute: function(){ return "1"; } } : null; } } });
  out.dpageClosed = __registry["dpage"].hidden === true;
}

/* 15. 같은 키워드 모아보기 — 다른 날 자료 합치기 + 날짜 칩 */
function openSpec(spec){
  __registry["view"]._h["click"]({ target: { closest: function(sel){
    return sel === "[data-detail]" ? { getAttribute: function(){ return String(spec); } } : null; } } });
  return String(__registry["dwrap"].innerHTML || "");
}
function dfake(match){
  __registry["dpage"]._h["click"]({ target: { closest: function(sel){
    return match[sel] ? { getAttribute: function(k){ return match[sel][k]; } } : null; } } });
}
out.mgMerge = openSpec(out.detailSpec);
out.mgBadge = count(out.mgMerge, "이 키워드 모아보기");
out.mgBadgeText = String(html_unescape((out.mgMerge.match(/class="dmbadge">([\s\S]*?)<\/span>/) || ["",""])[1]).replace(/<[^>]*>/g, "")).replace(/\s+/g, " ").trim();
out.mgChips = count(out.mgMerge, 'data-dmode=');
out.mgMergePressed = out.mgMerge.indexOf('data-dmode="merge" aria-pressed="true"') !== -1;
out.mgOwnOff = out.mgMerge.indexOf('data-dmode="own" aria-pressed="false"') !== -1;
out.mgDdates = count(out.mgMerge, 'class="ddate"');
out.mgDvals = (out.mgMerge.match(/class="ddate">[^<]*</g) || []).map(function(x){ return x.slice(x.lastIndexOf(">") + 1, -1); });
out.mgDld = count(out.mgMerge, 'class="dld"');
out.mgDlisthead = count(out.mgMerge, 'class="dlisthead"');
out.mgEmDates = (out.mgMerge.match(/<em>[^<]*<\/em>/g) || []).map(function(x){ return x.slice(4, -5); });
out.mgBadHtml = out.mgMerge.indexOf("undefined") !== -1 || out.mgMerge.indexOf("NaN") !== -1;
var __mgShot = /data-shot="(\d+)"/.exec(out.mgMerge);
var __mgDshot = /data-dshot="(\d+)"/.exec(out.mgMerge);
out.mgLbOpen = null; out.mgLbEntry = ""; out.mgLbPos = "";
if (__mgShot || __mgDshot){
  dfake({ "[data-shot]": { "data-shot": __mgShot ? __mgShot[1] : "", "data-dshot": __mgDshot ? __mgDshot[1] : "" } });
  out.mgLbOpen = __registry["lb"].hidden === false;
  out.mgLbEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
  out.mgLbPos = String(__registry["lbpos"].textContent || "");
  __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
}
/* 이 날만 보기 ↔ 모아보기 */
dfake({ "[data-dmode]": { "data-dmode": "own" } });
out.mgOwn = String(__registry["dwrap"].innerHTML || "");
out.mgOwnDdates = count(out.mgOwn, 'class="ddate"');
out.mgOwnPressed = out.mgOwn.indexOf('data-dmode="own" aria-pressed="true"') !== -1;
out.mgOwnBadge = count(out.mgOwn, "같은 키워드 다른 날");
dfake({ "[data-dmode]": { "data-dmode": "merge" } });
out.mgBack = String(__registry["dwrap"].innerHTML || "");
out.mgBackPressed = out.mgBack.indexOf('data-dmode="merge" aria-pressed="true"') !== -1;
dfake({ "[data-dclose]": { "data-dclose": "1" } });
out.mgClosed = __registry["dpage"].hidden === true;
/* 같은 키워드 다른 날 기록이 없으면 배지 없이 그 카드만 */
out.nomgSpec = String(NOMG_SPEC || "");
out.nomgHtml = out.nomgSpec ? openSpec(out.nomgSpec) : "";
out.nomgBar = count(out.nomgHtml, 'class="dmerge"');
out.nomgDdates = count(out.nomgHtml, 'class="ddate"');
if (out.nomgSpec) dfake({ "[data-dclose]": { "data-dclose": "1" } });
/* 단독 카드(기록 1건인 날) 겉면 */
var __oneSpec = ((view.innerHTML.match(/<article class="card" data-entry="([^"]+)">/) || ["",""])[1]);
out.oneSpec = __oneSpec;
out.oneSum = 0;
out.oneH3 = "";
out.oneSrc = "";
if (__oneSpec){
  var i0 = view.innerHTML.indexOf('data-entry="' + __oneSpec + '"');
  var s0 = view.innerHTML.lastIndexOf("<article", i0);
  var s1 = view.innerHTML.indexOf("</article>", i0);
  var one = view.innerHTML.slice(s0, s1);
  out.oneSum = count(one, 'class="sum"');
  out.oneH3 = html_unescape((one.match(/<h3>([^<]*)<\/h3>/) || ["",""])[1]);
  out.oneSrc = html_unescape((one.match(/class="src">([^<]*)</) || ["",""])[1]);
}

function html_unescape(s){
  return String(s == null ? "" : s)
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'").replace(/&amp;/g, "&");
}

JSON.stringify(out);
""".replace("__NB__", json.dumps(_prev_newest_bundle))

# 단독 카드 검사용: 기록이 1건뿐인 가장 최근 날짜
_by = by_day(ENTRIES)
_single_dates = sorted([d for d, it in _by.items() if len(it) == 1])
_single_date = _single_dates[-1]
harness = harness.replace("SEC_SINGLE", '__UNSET__')
_NOMG = json.dumps(no_merge_spec(ENTRIES))
if "NOMG_SPEC" in harness:
    harness = harness.replace("NOMG_SPEC", _NOMG)
else:
    HARNESS = HARNESS.replace("NOMG_SPEC", _NOMG)
harness = harness.replace(
    'out.secSingle = __UNSET__;',
    'out.secSingle = secOf("%s");' % _single_date)
# 썸네일 없는 기록(12-02 통합 카드 안)
_no_thumb = [e for e in ENTRIES
             if not tl(e) and e["date"] in bundle_days(ENTRIES)][0]["id"]
harness = harness.replace("NO_THUMB_ID", json.dumps(_no_thumb))
_dec2_first = sorted(bundle_days(ENTRIES)["2026-12-02"], key=lambda e: e.get("time") or "", reverse=True)[0]
harness = harness.replace("TAG_FIRST", json.dumps((_dec2_first.get("tags") or [""])[0]))
_goods = GOODS_ENTRIES[0] if GOODS_ENTRIES else None
_goods_thumbs = tl(_goods) if _goods else []
harness = harness.replace("GOODS_ID", json.dumps(_goods["id"] if _goods else ""))
harness = harness.replace("GOODS_THUMB", json.dumps(_goods_thumbs[0] if _goods_thumbs else ""))


# 화면(필터·정렬) 순서 그대로의 미디어 스트림 — index.html tlShotsOf() 와 같은 규칙
# (썸네일이 없는 기록도 사진 없는 자리 한 칸을 차지한다)
def stream_shots(rows):
    out = []
    for e in sorted_rows(rows):
        t = tl(e)
        if not t:
            out.append((e, 0))
            continue
        for i in range(len(t)):
            out.append((e, i))
    return out


def thumb_video(e, i):
    th = tl(e)
    if i is None or i < 0 or i >= len(th):
        return None
    src = th[i]
    for v in (e.get("videos") or []):
        if v and (v.get("thumb") == src or v.get("poster") == src):
            return v
    if e.get("videos"):
        return None
    m = re.search(r"/youtube/([\w-]{6,})\.(?:jpe?g|png|webp)$", src, re.I)
    if m:
        return {"name": m.group(1), "embed": "https://www.youtube.com/embed/" + m.group(1)}
    return None


def inline_embed(e, i):
    v = thumb_video(e, i)
    if not v:
        return False
    u = v.get("embed") or v.get("videoUrl") or ""
    return bool(u) and not re.search(
        r"instagram\.com|xiaohongshu|rednote|x\.com/|twitter\.com", u, re.I)


STREAM = stream_shots(ENTRIES)
_idx_of = {(e["id"], i): n for n, (e, i) in enumerate(STREAM)}
VID_STEP = -1
for _n in range(len(STREAM) - 1):
    if inline_embed(*STREAM[_n]) and not inline_embed(*STREAM[_n + 1]):
        VID_STEP = _n
        break
harness = harness.replace("VID_STEP_IDX", json.dumps(VID_STEP))

ctx = quickjs.Context()
result = json.loads(ctx.eval(harness))

fails = []


def video_of_thumb(e, i):
    """index.html 의 videoOfThumb 과 같은 규칙 — 썸네일 경로로 그 썸네일의 영상을 찾는다"""
    th = tl(e)
    if i is None or i < 0 or i >= len(th):
        return None
    src = th[i]
    vs = e.get("videos") or []
    for v in vs:
        if v and (v.get("thumb") == src or v.get("poster") == src):
            return v
    if vs:
        return None
    m = re.search(r"/youtube/([\w-]{6,})\.(?:jpe?g|png|webp)$", src, re.I)
    if m:
        return {"name": m.group(1), "embed": "https://www.youtube.com/embed/" + m.group(1)}
    return None


def embeds_inline(e, i):
    """그 썸네일을 누르면 페이지 안에서 바로 재생되는 영상인지"""
    v = video_of_thumb(e, i)
    if not v:
        return False
    u = v.get("embed") or v.get("videoUrl") or ""
    return bool(u) and not re.search(r"instagram\.com|xiaohongshu|rednote|x\.com/|twitter\.com", u, re.I)


def check(name, cond, extra=""):
    print(("  ✓ " if cond else "  ✗ ") + name + ((" — " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(name)




GENERIC_TAGS = {"피드", "릴스", "영상", "소장", "드라이브", "저장분", "스토리",
                "게시물", "사진", "쇼츠", "유튜브", "웨이보"}
_PLABEL = {p["id"]: p["label"] for p in DATA["platforms"]}


def entry_of(eid):
    for e in ENTRIES:
        if e["id"] == eid:
            return e
    return None


def source_of(eid):
    """카드 겉면의 브랜드/출처명 — 제목의 ' — ' 앞부분, 없으면 플랫폼 이름"""
    e = entry_of(eid) or {}
    t = e.get("title") or ""
    i = t.find(" — ")
    if i > 0:
        return t[:i].strip()
    return _PLABEL.get(e.get("platform"), "")


def short_title_of(eid):
    e = entry_of(eid) or {}
    t = e.get("title") or ""
    i = t.find(" — ")
    if i > 0 and i + 3 < len(t):
        return t[i + 3:].strip()
    return t


def main_tag_of(e):
    tags = e.get("tags") or []
    for t in tags:
        if t not in GENERIC_TAGS:
            return t
    return tags[0] if tags else ""


def video_form(e, v):
    d = v.get("dur")
    if isinstance(d, (int, float)) and d > 0:
        return "short" if d <= 60 else "long"
    hay = " ".join(str(v.get(k) or "") for k in ("sourceUrl", "videoUrl", "embed", "name")) \
        + " " + str(e.get("sourceUrl") or "")
    if re.search(r"/shorts?/|/reels?/|shorts?[-_]", hay, re.I):
        return "short"
    vid = str(v.get("name") or "")
    if vid:
        for l in (e.get("links") or []):
            if "/shorts/" + vid in str(l.get("url") or ""):
                return "short"
    return "long"


def media_groups(rows):
    g = {"쇼츠": 0, "롱폼": 0, "사진": 0}
    for e in rows:
        for i in range(len(tl(e))):
            v = thumb_video(e, i)
            if not v:
                g["사진"] += 1
            else:
                g["쇼츠" if video_form(e, v) == "short" else "롱폼"] += 1
    return {k: n for k, n in g.items() if n}


def dgroups(html_text):
    """상세 페이지의 섹션별 개수 — <b>쇼츠</b><i>3</i>"""
    out = {}
    for m in re.finditer(r'<b>([^<]+)</b><i>(\d+)</i>', html_text or ""):
        out[m.group(1)] = int(m.group(2))
    return out


exp_shape = expected_shape(ENTRIES)
exp_units = exp_shape["units"]
exp_bundles = exp_shape["bundles"]
exp_newest = max(e["date"] for e in ENTRIES)
exp_oldest = min(e["date"] for e in ENTRIES)
by_newest = by_day(ENTRIES)[exp_newest]
bundles = bundle_days(ENTRIES)
q_hits = [e for e in ENTRIES if "마카오" in json.dumps(e, ensure_ascii=False)]
xhs_media = [e for e in MEDIA if e["platform"] == "xiaohongshu"]


def d(iso):
    return iso[5:7] + "." + iso[8:10]


def first_unit_title(day_items):
    """앱 dayUnits() 와 같은 순서 — 사진첩(fan)은 제자리에 단독 카드,
    사진첩이 아닌 기록들은 첫 번째 위치에 통합 카드 한 장으로 모인다.
    (2026-12-03 웨이보 영상 14:04 처럼 사진첩 기록이 그날 가장 늦은 시각이면
     맨 위 카드는 통합 카드가 아니라 그 단독 카드다.)"""
    items = sorted_rows(day_items)
    many = [e for e in items if e["platform"] != "fan"]
    if not many:
        return items[0]["title"]
    if items[0]["platform"] == "fan":
        return items[0]["title"]
    if len(many) > 1:
        for it in many:
            if it.get("bundleTitle"):
                return it["bundleTitle"]
    return many[0]["title"]


def name_of_bundle(many):
    for it in many:
        if it.get("bundleTitle"):
            return it["bundleTitle"]
    return many[0]["title"]


print("[1] 타임라인 렌더")
check("카드 수 == 기록 수(하루 통합 카드)", result["cards"] == exp_units, "%s vs %s" % (result["cards"], exp_units))
check("하루 통합 카드 수", result["bundleCards"] == exp_bundles, "%s vs %s" % (result["bundleCards"], exp_bundles))
check("제목(h3) 수 = 단독 카드 + 통합 카드", result["h1"] == exp_shape["h3"], "%s vs %s" % (result["h1"], exp_shape["h3"]))
check("타임라인 실제 사진 수(중복 없음)", result["images"] == exp_shape["images"], "%s vs %s" % (result["images"], exp_shape["images"]))
check("가로 슬라이드 스트립", result["strips"] == exp_shape["strips"], "%s vs %s" % (result["strips"], exp_shape["strips"]))
check("+N 배지(사진 여러 장인 단독 카드)", result["badges"] == exp_shape["badges"], "%s vs %s" % (result["badges"], exp_shape["badges"]))
check("썸네일 플랫폼 아이콘 배지", result["picos"] == exp_shape["picos"], "%s vs %s" % (result["picos"], exp_shape["picos"]))
check("모든 썸네일에 data-shot", result["shotWithIdx"] == result["shotAttrs"], "%s / %s" % (result["shotWithIdx"], result["shotAttrs"]))
check("undefined/NaN 없음", not result["badHtml"])
check("헤더 총 건수", str(len(ENTRIES)) in result["countText"], result["countText"])
exp_links = sum(len(e.get("links") or []) for e in ENTRIES)
check("정보줄 총 건수·링크 수", ("링크 <b>%d</b>개" % exp_links) in result["infoText"], result["infoText"])
check("플랫폼 탭 6개", result["chips"] == 6, result["chips"])
check("첫 카드 = 최신 날 첫 카드", result["firstTitle"] == html.unescape(first_unit_title(by_newest)),
      "%r vs %r" % (result["firstTitle"], first_unit_title(by_newest)))
check("첫 날짜 = 최신일", result["firstDate"].startswith(d(exp_newest)), result["firstDate"])

print()
print("[1a] 12.02 하루 통합 카드")
# 통합 카드 검사는 기록이 가장 많은 날(2026-12-02)을 고정해서 본다. 최신 날짜가 바뀌어도 같은 카드를 검사한다.
_BUNDLE_DATE = max(bundle_days(ENTRIES), key=lambda d: len(bundle_days(ENTRIES)[d]))
dec2_items = bundle_days(ENTRIES)[_BUNDLE_DATE]
check("12.02 통합 카드 렌더", result["dec2Len"] > 0, result["dec2Len"])
check("카드 제목 = '두두두 서울 · 〈RE:BIRTH THE ATTITUDE〉'",
      result["dec2Title"] == "두두두 서울 · 〈RE:BIRTH THE ATTITUDE〉", result["dec2Title"])
_dec2_times = sorted(e["time"] for e in dec2_items if e.get("time"))
_exp_dec2_time = (_dec2_times[0] + "~" + _dec2_times[-1]) if len(_dec2_times) > 1 else _dec2_times[0]
_dec2_miss = len([e for e in dec2_items if not e.get("time")])
if _dec2_miss and _dec2_times:
    _exp_dec2_time += " · 시각 미상 %d" % _dec2_miss
_exp_dec2_chips = len({e["platform"] for e in dec2_items})
_pcolor = {p["id"]: p["c"] for p in DATA["platforms"]}
_dec2_rows = sorted(dec2_items, key=lambda e: (str(e["date"]) + " " + str(e.get("time") or "00:00")), reverse=True)
_exp_dec2_colors = [_pcolor[e["platform"]] for e in _dec2_rows for _ in tl(e)]
_exp_dec2_cells = sum(len(tl(e)) for e in dec2_items)
check("건수 표기 '%d건'" % len(dec2_items), result["dec2Count"] == "%d건" % len(dec2_items), result["dec2Count"])
check("시간대 요약 %s" % _exp_dec2_time, result["dec2Time"] == _exp_dec2_time, result["dec2Time"])
check("플랫폼 칩 %d개" % _exp_dec2_chips, result["dec2Chips"] == _exp_dec2_chips, result["dec2Chips"])
_chip_ok = True
if any(e["platform"] == "xiaohongshu" for e in dec2_items):
    _chip_ok = _chip_ok and result["dec2HasXhs"]
if any(e["platform"] == "instagram" for e in dec2_items):
    _chip_ok = _chip_ok and result["dec2HasIg"]
check("칩에 모든 플랫폼 표기", _chip_ok, "%s / %s" % (result["dec2HasXhs"], result["dec2HasIg"]))
check("가로 슬라이드 스트립", result["dec2Strip"] == 1, result["dec2Strip"])
check("썸네일 %d장 모두 스트립에" % _exp_dec2_cells, result["dec2Cells"] == _exp_dec2_cells, result["dec2Cells"])
check("썸네일마다 플랫폼 아이콘", result["dec2Pico"] == _exp_dec2_cells, result["dec2Pico"])
check("썸네일 순서대로(최신 시각 → 과거)",
      result["dec2PicoColors"] == _exp_dec2_colors,
      result["dec2PicoColors"])
check("썸네일마다 상세 열기 인덱스", len(result["dec2Shots"]) == _exp_dec2_cells, result["dec2Shots"])
check("12.02는 통합 카드 1장 + 사진첩 카드", result["dec2SectionBundles"] == 1, result["dec2SectionBundles"])
check("11.21 카드에 👥 커플 배지", result["pairBadges"] >= 21, result["pairBadges"])
check("'소장 영상 18편' 카드 그대로 유지", result["dec2SectionHasOwnVideos"] and result["dec2SectionTitle"])

print()
print("[1b] 단독 카드 유지 (기록 1건인 날 = %s)" % _single_date)
check("통합 카드 아님", result["singleHasBundle"] is False)
check("기존 단일 카드 렌더", result["singleHasPlain"] is True)
check("겉면에 요약(sum) 없음 — 설명은 상세 페이지로", result["singleHasSum"] is False and result["oneSum"] == 0,
      "%s / %s" % (result["singleHasSum"], result["oneSum"]))
check("겉면 제목 = 짧은 제목", result["oneH3"] != "" and result["oneH3"] == short_title_of(result["oneSpec"]),
      "%r" % (result["oneH3"],))
check("겉면 출처명 표시", result["oneSrc"] == source_of(result["oneSpec"]), result["oneSrc"])

print("[1c] 미니 캘린더")
check("캘린더 칸 렌더", result["calCells"] >= 28, result["calCells"])
check("출국~입국 음영", result["calTrip"] >= 10, result["calTrip"])
check("칸 안 일정 글자", result["calLabels"] >= 3, result["calLabels"])
check("월 이동 버튼", result["calNav"] == 2, result["calNav"])


def cal_cell_label(ds):
    m = re.search(r'data-caldate="%s"[^>]*>(.*?)</button>' % ds, result["calAll"], re.S)
    if not m:
        return None
    lab = re.search(r'<span class="ev[^"]*">([^<]*)</span>', m.group(1))
    return html.unescape(lab.group(1)) if lab else ""


for _ds, _want in (("2026-12-01", "쇼룸"), ("2026-12-08", "홍콩팬미예매"),
                   ("2026-12-09", "포토액자발표"), ("2026-12-15", "투표마감"),
                   ("2026-12-18", "훠궈식사"), ("2026-12-26", "홍콩팬미")):
    check("12월 %s일 칸 라벨 = %s" % (_ds[-2:].lstrip("0"), _want),
          cal_cell_label(_ds) == _want, cal_cell_label(_ds))
check("12/1에 '팬미' 표시 없음", "팬미" not in (cal_cell_label("2026-12-01") or ""), cal_cell_label("2026-12-01"))
check("일정마다 달력 라벨(calLabel)", all(s.get("calLabel") for s in DATA["schedule"]),
      [s["date"] for s in DATA["schedule"] if not s.get("calLabel")])
check("달력 라벨은 6자 이내", all(len(s.get("calLabel") or "") <= 6 for s in DATA["schedule"]),
      [s["calLabel"] for s in DATA["schedule"] if len(s.get("calLabel") or "") > 6])
check("캘린더 클릭 후 이동", result["afterCalClickCards"] == exp_units and result["afterCalClickDate"].startswith(d(exp_newest)),
      "%s / %s" % (result["afterCalClickCards"], result["afterCalClickDate"]))

print("[1d] 캘린더 날짜 상세")
check("12/2 클릭 → 일정 상세(제목·시간)",
      'class="caldet"' in result["detDec2"] and "두두두 서울 미디어 데이" in result["detDec2"] and "16:00" in result["detDec2"],
      result["detDec2"].split('class="caldet"')[0][-80:])
check("선택한 날짜 칸만 강조", result["detSelPressed"] == 1, result["detSelPressed"])
check("상세를 열어도 타임라인 목록 유지", result["detViewCards"] == exp_units, result["detViewCards"])
check("같은 날짜 다시 클릭 → 상세 닫힘", result["detClosed"] == 0, result["detClosed"])
check("미래 일정 12/18 → 일정 표시",
      "훠궈 식사 이벤트" in result["detDec18"] and "17:00" in result["detDec18"] and "타임라인 기록이 아직 없어요" in result["detDec18"])
check("기간 일정 12/3 → 사진전·쇼룸 두 건 + 기간 표기",
      "사진전" in result["detDec3"] and "쇼룸" in result["detDec3"] and "12.03~12.06" in result["detDec3"])
_dec4_recs = len([e for e in ENTRIES if e["date"] == "2026-12-04"])
check("12/4 일정 상세 — 기록 수에 구매품 제외",
      ("기록 %d건" % _dec4_recs) in result["detDec4"],
      "%d건 기대 / %s" % (_dec4_recs, result["detDec4"][-160:]))
check("12/4 상세를 열어도 타임라인 그대로", result["detDec4Cards"] == exp_units, result["detDec4Cards"])
check("일정 없는 날 → 안내 문구", "등록된 일정이 없어요" in result["detEmptyDay"])
check("여행 11/15 → 구간·기록 표시",
      "양저우DPDP" in result["detNov15"] and "출국" in result["detNov15"] and "기록 " in result["detNov15"] and 'data-calgoday="2026-11-15"' in result["detNov15"])
check("상세 열기만으로 타임라인은 그대로", result["detNov15Cards"] == exp_units, result["detNov15Cards"])
check("2027-01 일정 달로 이동해 클릭", "마카오" in result["detJan10"] and "팬미팅" in result["detJan10"])
check("타임라인에서 보기 → 목록 유지·상세 유지", result["detJumpCards"] == exp_units and result["detJumpDet"] == 1,
      "%s / %s" % (result["detJumpCards"], result["detJumpDet"]))
check("닫기 버튼으로 상세 닫힘", result["detCloseBtn"] == 0, result["detCloseBtn"])
check("상세에 undefined/NaN 없음",
      not any("undefined" in result[k] or "NaN" in result[k] for k in ("detDec2", "detDec18", "detDec3", "detNov15", "detJan10")))

print("[1e] 카드 겉면 — 플랫폼·출처·제목·키워드·썸네일만")
check("카드에 설명(sum) 0줄", result["cardSum"] == 0, result["cardSum"])
check("단독 카드마다 출처명", result["cardSrc"] == exp_units - exp_bundles,
      "%s vs %s" % (result["cardSrc"], exp_units - exp_bundles))
check("카드마다 메인 키워드 1개", result["cardKw"] == exp_units, "%s vs %s" % (result["cardKw"], exp_units))
check("카드 제목/헤더 클릭 영역", result["cardDetail"] == exp_units, "%s vs %s" % (result["cardDetail"], exp_units))
check("겉면에 태그 편집 버튼 없음(상세·라이트박스로 이동)", result["tagAdds"] == 0 and result["tagDels"] == 0,
      "%s / %s" % (result["tagAdds"], result["tagDels"]))
check("겉면에 카드 메모 버튼 없음", result["memobtns"] == 0, result["memobtns"])
check("겉면에 '▶ 영상' 배지 없음", result["vbadges"] == 0, result["vbadges"])
check("겉면에 영상 보기 버튼 없음", result["playBtns"] == 0, result["playBtns"])
check("태그바 기본 숨김", result["tagbarHidden"] is True, result["tagbarHidden"])
check("영상 필터 칩", result["vchip"] == 1, result["vchip"])

print()
print("[1f] 제목/헤더 클릭 → 게시물 상세 페이지")
check("상세 페이지 열림", result["dpageOpen"] is True)
check("← 목록으로 뒤로가기", "← 목록으로" in HTML)
check("상단 날짜·출처 바", result["dbarMeta"] != "" and "." in result["dbarMeta"], result["dbarMeta"])
check("제목·메인 키워드·메모·출처", result["dtitle"] != "" and result["dkw"] == 1
      and result["detailMemo"] == 1 and result["dlinks"] >= 2,
      "title=%r kw=%s memo=%s links=%s" % (result["dtitle"], result["dkw"], result["detailMemo"], result["dlinks"]))
_dspec = [e for e in ENTRIES if e["id"] in set((result["detailSpec"] or "").split(","))]
_exp_list, _exp_mg, _exp_merged = detail_list(_dspec, ENTRIES)
_exp_g = media_groups(_exp_list)
check("상세 페이지 섹션 = 쇼츠/롱폼/사진(있는 것만)", dgroups(result["dwrap"]) == _exp_g,
      "%r vs %r" % (dgroups(result["dwrap"]), _exp_g))
check("썸네일 클릭 → 전체화면 연속 스와이프", result["detailLbOpen"] is True and result["detailLbPos"] != "",
      "open=%s pos=%s" % (result["detailLbOpen"], result["detailLbPos"]))
check("상세에서 연 썸네일이 그 기록", result["detailLbEntry"] in [e["id"] for e in _exp_list], result["detailLbEntry"])
check("목록으로 돌아가기", result["dpageClosed"] is True)

print()
print("[1g] 같은 키워드 모아보기 — 다른 날 자료 합치기 + 날짜 칩")
_mg_list, _mg, _mg_used = detail_list(_dspec, ENTRIES)
check("모아보기 배지 = N일 · M건", _mg_used and result["mgBadge"] == 1
      and ("%d일 · %d건" % (_mg["days"], len(_mg_list))) in result["mgBadgeText"],
      "used=%s badge=%s text=%r" % (_mg_used, result["mgBadge"], result["mgBadgeText"]))
check("모아보기 / 이 날만 보기 전환 칩 2개",
      result["mgChips"] == 2 and result["mgMergePressed"] and result["mgOwnOff"],
      "%s pressed=%s/%s" % (result["mgChips"], result["mgMergePressed"], result["mgOwnOff"]))
check("합친 자료 섹션 = 쇼츠/롱폼/사진", dgroups(result["mgMerge"]) == media_groups(_mg_list),
      "%r vs %r" % (dgroups(result["mgMerge"]), media_groups(_mg_list)))
check("썸네일마다 MM.DD 날짜 칩", result["mgDdates"] == sum(media_groups(_mg_list).values()),
      "%s vs %s" % (result["mgDdates"], sum(media_groups(_mg_list).values())))
check("날짜 칩 값이 실제 기록 날짜", bool(result["mgDvals"])
      and all(v in {_mmdd(e["date"]) for e in _mg_list} for v in result["mgDvals"]),
      sorted(set(result["mgDvals"]))[:6])
check("다른 날 기록이 실제로 섞임", len({e["date"] for e in _mg_list}) >= 2
      and len({v for v in result["mgDvals"]}) >= 2, sorted(set(result["mgDvals"]))[:6])
check("출처 링크 앞 날짜", result["mgDld"] >= 2, result["mgDld"])
check("기록 목록에 날짜", bool(result["mgEmDates"])
      and all(v in {_mmdd(e["date"]) for e in _mg_list} for v in result["mgEmDates"]),
      sorted(set(result["mgEmDates"]))[:5])
check("모아보기에 undefined/NaN 없음", not result["mgBadHtml"])
check("모아보기 썸네일 → 전체화면 연속 스와이프", result["mgLbOpen"] is True and result["mgLbPos"] != ""
      and result["mgLbEntry"] in [e["id"] for e in _mg_list],
      "open=%s pos=%s entry=%s" % (result["mgLbOpen"], result["mgLbPos"], result["mgLbEntry"]))
check("이 날만 보기 = 처음 카드만", dgroups(result["mgOwn"]) == media_groups(_dspec)
      and result["mgOwnDdates"] == 0 and result["mgOwnPressed"] and result["mgOwnBadge"] == 1,
      "%r ddate=%s pressed=%s" % (dgroups(result["mgOwn"]), result["mgOwnDdates"], result["mgOwnPressed"]))
check("모아보기로 다시", result["mgBackPressed"] and dgroups(result["mgBack"]) == media_groups(_mg_list),
      dgroups(result["mgBack"]))
check("모아보기 닫기", result["mgClosed"] is True)
check("같은 키워드 다른 날 없으면 배지 없이 그 카드만", result["nomgSpec"] != ""
      and result["nomgBar"] == 0 and result["nomgDdates"] == 0,
      "spec=%r bar=%s" % (result["nomgSpec"], result["nomgBar"]))

print("[2] 플랫폼 필터")
ig = [e for e in ENTRIES if e["platform"] == "instagram"]
ig_units, _ = units_of(ig)
check("인스타 카드 수", result["igCards"] == ig_units, "%s vs %s" % (result["igCards"], ig_units))
check("다른 플랫폼 안 섞임", result["igOnly"])
check("필터로 1건만 남는 날은 단독 카드(11/19 샤오홍슈)",
      result["xhsFilterNov19Bundle"] == 0 and result["xhsFilterNov19Cards"] == 1,
      "%s / %s" % (result["xhsFilterNov19Bundle"], result["xhsFilterNov19Cards"]))
check("전체 복귀", result["allCards"] == exp_units, result["allCards"])

print("[2b] 구매품 구역 — 타임라인에 안 섬이고 필터 구석 버튼으로만")
_goods_thumbs = tl(GOODS_ENTRIES[0]) if GOODS_ENTRIES else []
_exp_figs = sum(len(tl(e)) for e in GOODS_ENTRIES)
check("구매품 플랫폼·기록 있음", bool(GOODS_ENTRIES) and any(p["id"] == "goods" for p in DATA["platforms"]),
      [p["id"] for p in DATA["platforms"]])
check("기본 타임라인(전체)에 구매품 없음",
      result["tlHasGoods"] is False and result["tlHasGoodsThumb"] is False,
      "%s / %s" % (result["tlHasGoods"], result["tlHasGoodsThumb"]))
check("필터 구석 구매품 버튼(처음엔 꺼짐)",
      result["chipGoodsPressed0"] == "false" and "구매품" in result["chipGoodsHTML"],
      "%s / %r" % (result["chipGoodsPressed0"], result["chipGoodsHTML"][:60]))
check("구매품 버튼 건수", result["chipGoodsCount"] == str(len(GOODS_ENTRIES)), result["chipGoodsCount"])
check("구매품 누르면 전용 구역 열림", result["chipGoodsPressed1"] == "true", result["chipGoodsPressed1"])
check("구매품 카드 수", result["goodsCards"] == len(GOODS_ENTRIES), result["goodsCards"])
check("구매품 사진 모두 카드에",
      result["goodsFigs"] == _exp_figs == result["goodsImages"],
      "%s / %s / %s" % (result["goodsFigs"], result["goodsImages"], _exp_figs))
check("구매품 사진마다 전체화면 인덱스", result["goodsShotAttrs"] == _exp_figs, result["goodsShotAttrs"])
check("구매품 구역에선 미니 캘린더 숨김", result["goodsCalHidden"] is True, result["goodsCalHidden"])
check("구매품 정보줄", "구매품" in result["goodsInfo"], result["goodsInfo"])
check("구매품 사진 클릭 → 전체화면 뷰어",
      result["goodsLbOpen"] is True and result["goodsLbImg"] in _goods_thumbs,
      "open=%s img=%r" % (result["goodsLbOpen"], result["goodsLbImg"]))
check("뷰어가 그 구매품 기록",
      result["goodsLbEntry"] == (GOODS_ENTRIES[0]["id"] if GOODS_ENTRIES else ""),
      result["goodsLbEntry"])
check("갤러리(전체)에 구매품 없음",
      result["galleryAllHasGoods"] is False and result["galleryGoodsHasThumb"] is True,
      "all=%s / goods=%s" % (result["galleryAllHasGoods"], result["galleryGoodsHasThumb"]))
check("구매품 선택 + 갤러리 = 그 사진만", result["galleryGoodsTiles"] == _exp_figs, result["galleryGoodsTiles"])
check("구매품 버튼 다시 누르면 닫힘",
      result["chipGoodsPressed2"] == "false" and result["goodsClosed"] is True,
      "%s / %s" % (result["chipGoodsPressed2"], result["goodsClosed"]))
check("닫으면 타임라인 복귀", result["afterGoodsCards"] == exp_units, result["afterGoodsCards"])
check("구매품 구역에 undefined/NaN 없음", not result["goodsBadHtml"])
check("구매품 사진 파일 존재",
      all((ROOT / t).exists() for e in GOODS_ENTRIES for t in tl(e)),
      [t for e in GOODS_ENTRIES for t in tl(e) if not (ROOT / t).exists()])

print("[3] 검색")
q_units, _ = units_of(q_hits)
check("'마카오' 결과 수", result["searchCards"] == q_units, "%s vs %s" % (result["searchCards"], q_units))
check("검색 정보줄", "찾음" in result["searchInfo"], result["searchInfo"])
check("빈 결과 안내", result["emptyShown"])
check("초기화 버튼", result["emptyBtn"])
check("초기화 후 전체 복귀", result["afterReset"] == exp_units, result["afterReset"])

print("[4] 정렬")
oldest_items = by_day(ENTRIES)[exp_oldest]
check("과거순 첫 카드", result["ascFirstTitle"] == html.unescape(first_unit_title(oldest_items)),
      "%r vs %r" % (result["ascFirstTitle"], first_unit_title(oldest_items)))
check("과거순 첫 날짜", result["ascFirstDate"].startswith(d(exp_oldest)), result["ascFirstDate"])
check("정렬 토글 상태", result["ascPressed"] == "true/false", result["ascPressed"])
check("최신순 복귀", result["descFirstDate"].startswith(d(exp_newest)), result["descFirstDate"])

print("[5] 갤러리")
no_thumb = [e for e in MEDIA if not tl(e)]
exp_tiles = sum(len(tl(e)) for e in MEDIA) + len(no_thumb)
exp_gimg = sum(len(tl(e)) for e in MEDIA)
check("갤러리 타일 수 = 모든 사진 + 사진 없는 기록", result["gtiles"] == exp_tiles, "%s vs %s" % (result["gtiles"], exp_tiles))
check("깨진 링크(#) 없음", not result["gbadHref"], "href=\"#\" 존재")
check("사진 없는 타일만 그라데이션", result["gradients"] == len(no_thumb), "%s vs %s" % (result["gradients"], len(no_thumb)))
check("갤러리 실제 사진 수 = 전체 썸네일 수", result["gimages"] == exp_gimg, "%s vs %s" % (result["gimages"], exp_gimg))
check("탭 선택 상태", result["tabSel"] == "timeline:false,gallery:true,profile:false", result["tabSel"])
exp_xhs = sum(len(tl(e)) for e in xhs_media) + len([e for e in xhs_media if not tl(e)])
check("갤러리+샤오홍슈 필터", result["xhsGtiles"] == exp_xhs, "%s vs %s" % (result["xhsGtiles"], exp_xhs))

print("[5b] 유튜브·기사 묶음 탭")
yp = [e for e in MEDIA if e["platform"] in ("youtube", "press")]
exp_yp = sum(len(tl(e)) for e in yp) + len([e for e in yp if not tl(e)])
check("유튜브+기사 타일 수", result["ypCards"] == exp_yp, "%s vs %s" % (result["ypCards"], exp_yp))
check("두 플랫폼이 한 탭에", result["ypMix"])

print("[6] 프로필·일정")
check("공식 링크 수", result["olinks"] == len(DATA["official"]), result["olinks"])
check("일정 수", result["sitems"] == len(DATA["schedule"]), result["sitems"])
check("D-day 칩", result["ddays"] == len(DATA["schedule"]), result["ddays"])
check("프로필 이름", result["hasName"])
check("다가오는 일정 표기", result["hasUpcoming"])

print("[7] 타임라인 복귀")
check("복귀 카드 수", result["backCards"] == exp_units, result["backCards"])
check("복귀 탭 상태", result["backTab"] == "true", result["backTab"])

print("[8] 썸네일 클릭 → 상세 모달")
d0 = result["d0"] or {}
d1 = result["d1"] or {}
dlast = result["dLast"] or {}
dfirst = result["dFirst"] or {}
dec2_sorted = sorted(dec2_items, key=lambda e: (e.get("time") or ""), reverse=True)
check("모달 열림", d0.get("hidden") == "open", d0.get("hidden"))
check("상세 = 그날 첫 게시물(%s %s)" % (dec2_sorted[0].get("time"), dec2_sorted[0]["platform"]),
      d0.get("entry") == dec2_sorted[0]["id"], d0.get("entry"))
check("상세 제목", d0.get("title") == dec2_sorted[0]["title"], d0.get("title"))
_d0_plat_label = {p["id"]: p["label"] for p in DATA["platforms"]}[dec2_sorted[0]["platform"]]
check("상세 플랫폼 배지", _d0_plat_label in (d0.get("plat") or "") and "svg" in (d0.get("plat") or ""), d0.get("plat"))
check("상세 날짜·시각(+사진 번호)", ("2026.12.02 " + str(dec2_sorted[0].get("time"))) in (d0.get("cap") or ""), d0.get("cap"))
check("상세 요약 본문", (d0.get("sum") or "").startswith(dec2_sorted[0]["summary"][:24]), d0.get("sum"))
check("상세 태그", "#" in (d0.get("tags") or "") and dec2_sorted[0]["tags"][0] in (d0.get("tags") or ""), d0.get("tags"))
check("상세 '영상 보기' 버튼", 'data-play="%s"' % dec2_sorted[0]["id"] in (d0.get("links") or ""), d0.get("links"))
_d0_link_label = dec2_sorted[0]["links"][0]["label"]
check("상세 '원문' 링크", _d0_link_label in (d0.get("links") or ""), d0.get("links"))
check("상세 메모 버튼", 'data-memo="%s"' % dec2_sorted[0]["id"] in (d0.get("links") or ""), d0.get("links"))
if embeds_inline(dec2_sorted[0], 0):
    # 12-02 첫 게시물이 영상 릴스 — 썸네일을 누르면 정지 이미지 대신 바로 재생
    check("영상 썸네일 → 큰 사진 자리에 영상 iframe",
          d0.get("imgHidden") is True and d0.get("phHidden") is True and d0.get("frameHidden") is False,
          "imgHidden=%s frameHidden=%s" % (d0.get("imgHidden"), d0.get("frameHidden")))
else:
    check("큰 사진 표시", "assets/" in (d0.get("img") or "") and d0.get("imgHidden") is False and d0.get("phHidden") is True, d0.get("img"))
    check("영상 iframe 숨김", d0.get("frameHidden") is True, d0.get("frameHidden"))
check("다음 → 같은 날 다음 게시물로", d1.get("entry") == dec2_sorted[1]["id"], d1.get("entry"))
check("다음 게시물 상세정보도 바뀜",
      d1.get("title") == dec2_sorted[1]["title"] and d1.get("title") != d0.get("title"), d1.get("title"))
check("모달 닫기", result["dClosed"] is True)

print("[8b] 썸네일 없는 기록 (통합 카드 안)")
check("빈 사진 자리 타일 렌더", result["phCells"] >= 1, result["phCells"])

print("[8c] 썸네일 클릭 — 영상은 바로 재생, 사진은 사진")
check("카드에 영상 썸네일 ▶ 배지", result["vthumbBadges"] > 0, result["vthumbBadges"])
if result["vthumbShot"] >= 0:
    check("영상 썸네일 클릭 → 상세 열림", result["vOpen"] is True)
    check("정지 이미지 대신 영상 프레임",
          result["vFrameShown"] is True and result["vImgHidden"] is True,
          "frame=%s imgHidden=%s" % (result["vFrameShown"], result["vImgHidden"]))
    check("프레임 주소 = 재생 임베드",
          result["vFrameSrc"].startswith("https://") and
          ("/preview" in result["vFrameSrc"] or "/embed/" in result["vFrameSrc"]),
          result["vFrameSrc"])
    check("그 영상의 기록·캡션", result["vEntry"] != "" and "영상" in result["vCap"], result["vCap"])
    check("닫으면 영상 프레임 정리", result["vClosed"] is True and result["vFrameCleared"] is True)
else:
    check("영상 썸네일 찾음", False, "no video thumb")
if result["pthumbShot"] >= 0:
    check("사진 썸네일은 그대로 큰 사진",
          result["pImg"].startswith("assets/") and result["pImgShown"] is True and result["pFrameShown"] is False,
          "%s / frame=%s" % (result["pImg"], result["pFrameShown"]))
else:
    check("사진 썸네일 찾음", False, "no photo thumb")

print()
print("[8d] 전체화면 연속 스와이프 — 카드 경계를 넘는다")
_k0 = _idx_of.get((dec2_sorted[0]["id"], 0), -1)
_k1 = _idx_of.get((dec2_sorted[1]["id"], 0), -1)
_last_e = dec2_sorted[-1]
_klast = _idx_of.get((_last_e["id"], len(tl(_last_e)) - 1), -1)
_total = len(STREAM)
_pos = lambda n: "%d / %s" % (n + 1, format(_total, ","))
check("스트림 길이 = 전체 썸네일 칸 수", _total == sum(max(1, len(tl(e))) for e in ENTRIES), _total)
check("전체 순번 표기 '%s'" % _pos(_k0), result["pos0"] == _pos(_k0), result["pos0"])
check("옆으로 넘기면 순번 +1", result["pos1"] == _pos(_k0 + 1), result["pos1"])
check("다음 = 스트림 다음 칸", d1.get("entry") == STREAM[_k0 + 1][0]["id"], d1.get("entry"))
check("카드 마지막 사진에서 한 번 더 → 다음 카드로",
      _klast + 1 < _total and result["afterCard"].get("entry") == STREAM[_klast + 1][0]["id"]
      and result["afterCard"].get("entry") != _last_e["id"],
      "%s (기대 %s)" % (result["afterCard"].get("entry"), STREAM[_klast + 1][0]["id"] if _klast + 1 < _total else "-"))
check("카드 첫 사진에서 뒤로 → 앞 카드의 마지막 사진",
      _k0 > 0 and result["beforeCard"].get("entry") == STREAM[_k0 - 1][0]["id"]
      and result["beforeCard"].get("entry") != dec2_sorted[0]["id"],
      "%s (기대 %s)" % (result["beforeCard"].get("entry"), STREAM[_k0 - 1][0]["id"] if _k0 > 0 else "-"))
check("건너뛴 뒤에도 순번은 한 칸씩",
      result["afterCardPos"] == _pos(_klast + 1) and result["beforeCardPos"] == _pos(_k0 - 1),
      "%s / %s" % (result["afterCardPos"], result["beforeCardPos"]))
check("스트림 첫 칸에서 이전으로 안 넘어감",
      result["dFirst"].get("entry") == STREAM[0][0]["id"] and result["firstPos"] == _pos(0),
      "%s %s" % (result["dFirst"].get("entry"), result["firstPos"]))
check("스트림 끝에서 더 넘기지 않음",
      result["dLast"].get("entry") == STREAM[-1][0]["id"] and result["lastPos"] == _pos(_total - 1),
      "%s %s" % (result["dLast"].get("entry"), result["lastPos"]))

print()
print("[8e] 영상 재생 중에도 넘긴다 — iframe 정리·플로팅 화살표")
check("영상→사진 경계를 찾음", VID_STEP >= 0, VID_STEP)
if VID_STEP >= 0:
    check("영상 칸에서 iframe 재생", result["vStepFromSrc"].startswith("https://"), result["vStepFromSrc"])
    check("다음 칸으로 넘기면 iframe.src 즉시 비움",
          result["vStepToSrc"] == "" and result["vStepToImg"] is True,
          "src=%r imgHidden=%s" % (result["vStepToSrc"], result["vStepToImg"]))
    check("넘긴 뒤 순번도 갱신", result["vStepPos"] == _pos(VID_STEP + 1), result["vStepPos"])
    check("뒤로 돌아오면 그 영상이 다시 재생", result["vBackSrc"].startswith("https://"), result["vBackSrc"])
check("좌우 화살표 버튼(‹ ›)", result["vArrowPrev"] == "‹" and result["vArrowNext"] == "›",
      "%r / %r" % (result["vArrowPrev"], result["vArrowNext"]))

print("[9] 영상 임베드")
check("드라이브 영상 → preview iframe", result["vidSrc"].startswith("https://drive.google.com/file/d/") and result["vidSrc"].endswith("/preview"), result["vidSrc"])
check("영상 라이트박스 열림", result["vidLbOpen"] is True)
check("영상 라이트박스에 사진 숨김", result["vidImgHidden"] is True)
check("iframe 표시", result["vidFrameVisible"] is True)
check("영상 캡션에 '영상' 표기", "영상" in result["vidTitle"], result["vidTitle"])
check("영상 모달 상세도 같은 기록", result["vidDetail"] == result["vidEntry"], "%s / %s" % (result["vidDetail"], result["vidEntry"]))
check("영상 닫기", result["vidLbClosed"] is True)

print("[10] 수정 메모(사진·카드) + 모아 복사")
check("라이트박스에 사진 메모 입력란", result["memoPanelOpen"] is True)
_memo_target_id = result["memoTarget0"].split(" · ")[0]
check("메모 대상 = 기록ID·날짜·파일명",
      bool(_memo_target_id) and "2026." in result["memoTarget0"] and ".jpg" in result["memoTarget0"], result["memoTarget0"])
check("새 사진엔 메모 없음", result["memoInput0"] == "", result["memoInput0"])
check("사진 메모 저장 → 플로팅 바", result["memoBarShown"] is True and "1건" in result["memoCount1"], result["memoCount1"])
check("저장 키 = 사진(기록ID:번호)", result["memoKey1"].startswith("p:" + _memo_target_id + ":"), result["memoKey1"])
check("사진 썬네일 💬 배지", result["memoPhotoBadges"] >= 1, result["memoPhotoBadges"])
check("카드 💬 메모 활성", result["memoBtnsOn"] >= 0, result["memoBtnsOn"])
check("localStorage 저장", result["memoStore1"] == 1, result["memoStore1"])
check("다음 사진은 다른 대상·번 메모",
      result["memoTargetNext"] != result["memoTarget0"] and result["memoInputNext"] == "", result["memoTargetNext"])
check("두 번째 사진 메모 저장", result["memoStore2"] == 2, result["memoStore2"])
check("라이트박스 닫으면 메모 패널도 닫힘", result["memoPanelClosed"] is True)
check("카드 💬 메모 모달 열림", result["memoModalOpen"] is True and "2026" in result["memoModalTitle"], result["memoModalTitle"])
check("카드 메모 저장·모달 닫힘",
      result["memoModalClosed"] is True and result["memoStore3"] == 3,
      "%s / %s" % (result["memoModalClosed"], result["memoStore3"]))
check("복사 버튼 → 텍스트 박스 3줄",
      result["memoCopyShown"] is True and result["memoCopyLines"] == 3,
      "%s / %s" % (result["memoCopyShown"], result["memoCopyLines"]))
_memo_lines = result["memoCopyText"].split("\n")
check("복사 포맷 [기록ID | 날짜 | 파일명(있으면)]",
      all(re.match(r"^- \[[^\]|]+ \| \d{4}-\d{2}-\d{2}( \| [^\]]+)?\] .+", l) for l in _memo_lines),
      _memo_lines[:1])
check("카드 메모 줄엔 파일명 없음",
      any(re.match(r"^- \[" + re.escape(result["memoFirstId"]) + r" \| \d{4}-\d{2}-\d{2}\] 날짜 2026-09-24$", l) for l in _memo_lines),
      _memo_lines)
check("사진 메모 줄엔 파일명 있음", any(".jpg] 10/19 MLB로 이동" in l for l in _memo_lines), _memo_lines)
check("복사 박스 닫기", result["memoCopyClosed"] is True)
check("메모 다시 열면 기존 내용 유지", result["memoReopenInput"] == "10/19 MLB로 이동", result["memoReopenInput"])
check("수정 저장(건수 유지)",
      result["memoStoreEdit"] == 3 and result["memoEditedText"] == "10/19 MLB로 이동 (확인)",
      "%s / %s" % (result["memoStoreEdit"], result["memoEditedText"]))
check("사진 메모 삭제",
      result["memoAfterDel"] == 2 and result["memoBadgeAfterDel"] == 1,
      "%s / %s" % (result["memoAfterDel"], result["memoBadgeAfterDel"]))
check("비우기 1차 → 확인 문구", "정말 비울까요" in result["memoClearArmed"], result["memoClearArmed"])
check("비우기 2차 → 전체 삭제·바 숨김",
      result["memoCleared"] == 0 and result["memoBarHiddenAfterClear"] is True,
      "%s / %s" % (result["memoCleared"], result["memoBarHiddenAfterClear"]))
check("비운 뒤 복사 버튼은 동작 안 함", result["memoCopyAfterClear"] is True)

print("[11] 통합 카드 제목")
exp_names = {k: html.unescape(name_of_bundle(v)) for k, v in bundles.items()}
got_names = {k: v for k, v in result["bundleNames"].items()}
check("통합 카드 제목 = bundleTitle 우선 / 없으면 첫 기록 제목", got_names == exp_names,
      {k: (got_names.get(k), exp_names.get(k)) for k in exp_names if got_names.get(k) != exp_names.get(k)})
check("12.02 카드 제목 '두두두 서울 …'",
      got_names.get("2026-12-02", "").startswith("두두두 서울"), got_names.get("2026-12-02"))

print("[12] 모달에서 태그 수정(묶인 게시물)")
check("모달 열림", result["tagModalOpen"] is True)
check("'태그 추가' 버튼", result["tagModalAdd"] == 1, result["tagModalAdd"])
check("태그마다 삭제 버튼", result["tagModalDel"] == min(len(_dec2_first.get("tags") or []), 6), result["tagModalDel"])
check("모달 태그 표시", _dec2_first["tags"][0] in result["tagModalTags"], result["tagModalTags"])
_store = result["tagStoreAfter"] or {}
check("태그 삭제 → 이 브라우저에 저장", _dec2_first["tags"][0] not in (_store.get(_dec2_first["id"]) or [""]),
      _store.get(_dec2_first["id"]))
check("모달 태그 목록도 바로 갱신", ("#" + _dec2_first["tags"][0]) not in result["tagModalAfter"], result["tagModalAfter"])
check("모달 닫기", result["tagModalClosed"] is True)

print()
if fails:
    print("실패 %d건: %s" % (len(fails), fails))
    sys.exit(1)
print("QuickJS 로직 검증 전부 통과 — 기록 %d건 · 링크 %d개" %
      (len(ENTRIES), sum(len(e["links"]) for e in ENTRIES)))
