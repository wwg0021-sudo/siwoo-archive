#!/usr/bin/env python3
"""index.html 의 앱 스크립트를 QuickJS로 실제 실행해 로직을 검증한다.

2026-12-08 개편 기준
  · 전체보기(인스타 피드 3열 격자)가 메인, 아래 탭은 사진 전체 · 타임라인 · 프로필
  · 타임라인(구 노선도) — 정거장을 번호 없이 보라 노선·원으로 잇고, 왼쪽 대표 사진(thumb 이 있는 정거장만 채움)
    + 이름·날짜 / 품목 한 줄 요약 / 기록 건수('N ›')만 보여 준다. 유형 다색 배지는 쓰지 않는다
  · 전체보기에서는 기사(press)·팬캠(fan)·feed:false를 빼고, 사진·영상이 있는 게시물만
  · 대분류 13가지: 전체보기 / 인스타 / OFFICE CRUSH / 샤오홍슈 / 웨이보 / inuffcompany / 홍보 / 라이브 / 유튜브 / 잡지 / 팬미팅 / 팬캠 / 기사 (+ 달력·구매품·전신샷)
  · 인스타·샤오홍슈·웨이보는 시우 본인 계정 게시물만, inuffcompany는 소속사·인턴,
    홍보는 매거진·브랜드·행사 계정이 올린 것 (author 필드로 저자를 적는다)
  · 잡지(magazine)·팬미팅(fanmeeting)은 계정이 아니라 성격으로 묶는 탭 — 홍보·기사·팬캠에서
    매거진 화보·커버·인터뷰, 팬미팅·팬사인회 기록을 덜어 냈고, 시우 본인 계정·유튜브·inuff 탭은 그대로 둔다
  · 웨이보 탭 아이콘은 작은 웨이보 눈 로고(인라인 SVG) — 이모지 💬 아님
  · 라이브는 시우가 생방송으로 한 기록 (인스타그램 라이브·웨이디안 라이브방송)
  · 게시물을 누르면 인스타 게시물 스타일 상세(프로필·날짜·좌우 캐러셀·점 인디케이터·캡션·원문 링크)
  · 기사는 기사 목록 카드
  · 정거장을 열면 기록을 올린 매체(플랫폼 + 글쓴이)별로 세로 섹션이 나열되고, 섹션 안 사진·영상 카드는
    손가락으로 옆으로 밀어 넘기는 가로 줄에 놓인다 — 매체 헤더에 플랫폼 배지·매체명·장수, 카드를 누르면
    그 정거장 전체를 이어서 넘기는 크게 보기가 열린다 (2026-12-09)

DOM은 최소 스텁으로 대신하고, 렌더 결과 HTML을 세어 확인한다.
"""
import datetime
import html
import json
import pathlib
import re
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
DATA = json.loads((ROOT / "archive.json").read_text(encoding="utf-8"))
ALL = DATA["entries"]
HIDDEN = {"goods"}
POSTS = [e for e in ALL if e["platform"] not in HIDDEN]
GOODS = [e for e in ALL if e["platform"] in HIDDEN]
LOOKS = DATA.get("looks") or []
ROUTE = DATA.get("route") or {}
# 로컬 체크아웃은 assets 를 sparse 로 빼 두기도 한다 — 썸네일이 저장소에 들어 있는지도 함께 본다
def _tracked_assets():
    try:
        import subprocess
        out = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "-r", "--name-only", "HEAD", "assets"],
                             capture_output=True, text=True, timeout=90)
        if out.returncode == 0:
            return set(out.stdout.split())
    except Exception:
        pass
    return set()


TRACKED_ASSETS = _tracked_assets()


def asset_ok(path):
    return (ROOT / path).is_file() or (path in TRACKED_ASSETS)
RST = [st for p in ROUTE.get("periods") or [] for st in p.get("stations") or []]
PLABEL = {p["id"]: p["label"] for p in DATA["platforms"]}
CATS = ["all", "bolppalmuk", "instagram", "officecrush", "xiaohongshu", "weibo", "douyin", "inuff", "promo", "ambassador", "weidian", "live", "youtube",
        "magazine", "fanmeeting", "poca", "fan", "press"]
YT_ID = re.compile(r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/|live/|v/)|youtu\.be/)([\w-]{6,})", re.I)


def yt_ids(e):
    """그 기록의 링크에 달린 유튜브 영상 id 목록 (순서 유지)."""
    out = []
    for l in e.get("links") or []:
        m = YT_ID.search(str(l.get("url") or ""))
        if m:
            out.append(m.group(1))
    return out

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


def video_of_thumb(e, i):
    th = tl(e)
    if i < 0 or i >= len(th):
        return None
    src = th[i]
    for v in (e.get("videos") or []):
        if v and (v.get("thumb") == src or v.get("poster") == src):
            return v
    if e.get("videos"):
        return None
    mm = re.search(r"/youtube/([\w-]{6,})\.(?:jpe?g|png|webp)$", src, re.I)
    if mm:
        return {"name": mm.group(1)}
    return None


def feed_list(rows):
    """전체보기 — 기사·팬캠·feed:false(매체·팬 저장분에서 옮긴 기록) 제외, 사진·영상이 있는 게시물만"""
    return [e for e in rows if e["platform"] not in ("press", "fan", "poca") and e.get("feed") is not False and tl(e)]


def plat_list(rows, pid):
    return [e for e in rows if e["platform"] == pid]


def route_hay(e):
    return " ".join([e.get("title") or "", e.get("summary") or "", e.get("caption") or "",
                     e.get("captionKo") or "", e.get("date") or "",
                     " ".join(e.get("tags") or []), PLABEL.get(e["platform"], ""),
                     str(e.get("author") or ""), str(e.get("handle") or ""),
                     str(e.get("bundleTitle") or "")]).lower()


def route_rule_hit(r, e):
    if e["platform"] == "goods":
        return False
    if e["platform"] == "fan" and (e.get("title") or "").startswith("소장 영상"):
        return False
    if r.get("platforms") and e["platform"] not in r["platforms"]:
        return False
    if r.get("from") and e["date"] < r["from"]:
        return False
    if r.get("to") and e["date"] > r["to"]:
        return False
    if r.get("dates") and e["date"] not in r["dates"]:
        return False
    if r.get("tags") and not (set(r["tags"]) & set(e.get("tags") or [])):
        return False
    if r.get("kw") and not any(re.search(k, route_hay(e), re.I) for k in r["kw"]):
        return False
    for x in r.get("excl") or []:
        if re.search(x, route_hay(e), re.I):
            return False
    return True


def route_rows(st):
    # 앱의 routeRows 와 같음 — 합친 기록은 stations 에 적어 둔 정거장에도 붙는다
    return sorted([e for e in ALL if ((e.get("stations") or []) and st["n"] in e["stations"])
                   or any(route_rule_hit(r, e) for r in st.get("rules") or [])],
                  key=lambda e: (e["date"], e.get("time") or ""))


def media_name(e):
    """매체 이름 — 앱의 mediaNameOf 와 같은 규칙."""
    actor = (DATA.get("profile") or {}).get("name") or ""
    a = str(e.get("author") or "").strip()
    if e["platform"] in ("instagram", "xiaohongshu", "weibo", "douyin") and (not a or a == actor or a.startswith(actor)):
        return actor + " 본인"
    if a:
        i = a.find(" · ")
        return a[:i].strip() if i > 0 else a
    label = PLABEL.get(e["platform"], "")
    t = e.get("title") or ""
    j = t.find(" — ")
    if j > 0:
        src = t[:j].strip()
        if src and len(src) <= 20 and src != label:
            return src
    return label


def media_groups(rows):
    """플랫폼 순서 → 카드 많은 순으로 정렬한 매체 묶음 (앱의 routeMediaGroups 와 같은 규칙).

    여러 게시물을 한 박스로 합친 기록은 카드마다 적어 둔 매체(thumbMedia) 줄로 나뉜다.
    """
    groups, order = {}, []

    def group_of(e, name):
        key = (e["platform"], name)
        if key not in groups:
            groups[key] = {"p": e["platform"], "name": name, "rows": [], "photos": 0, "videos": 0, "cards": 0}
            order.append(key)
        return groups[key]

    for e in rows:
        name = media_name(e)
        th = tl(e)
        tm = e.get("thumbMedia") or []
        if not th:
            g = group_of(e, name)
            g["rows"].append(e)
            g["cards"] += 1          # 사진 없이 링크만 있는 기록 — 대체 카드 한 장
            continue
        for i in range(len(th)):
            g = group_of(e, tm[i] if i < len(tm) else name)
            if i == 0:
                g["rows"].append(e)
            g["cards"] += 1
            if video_of_thumb(e, i):
                g["videos"] += 1
            else:
                g["photos"] += 1
    pidx = {p["id"]: i for i, p in enumerate(DATA["platforms"])}
    order.sort(key=lambda k: (pidx.get(k[0], 99), -groups[k]["cards"], k[1]))
    return [groups[k] for k in order]


def media_title(g):
    label = PLABEL.get(g["p"], "")
    return label if g["name"] == label else label + " · " + g["name"]


ROUTE_COUNTS = {str(st["n"]): len(route_rows(st)) for st in RST}
ROUTE_SEEN = {e["id"] for st in RST for e in route_rows(st)}
STATION = [st for st in RST if st["n"] == 17][0]
STATION_ROWS = route_rows(STATION)
STATION_GROUPS = media_groups(STATION_ROWS)
STATION_NO_THUMB = [e for e in STATION_ROWS if not tl(e)]


FEED = feed_list(POSTS)
FEED_HIDDEN_IDS = {e["id"] for e in POSTS if e.get("feed") is False}
MEDIA_POSTS = [e for e in POSTS if tl(e)]
FAN = plat_list(POSTS, "fan")
PRESS = plat_list(POSTS, "press")
BEHIND = [e for e in ALL if e.get("behind")]
# 2026-12-12 사용자가 직접 고른 🎬 브이로그 탭 10건 — 팬미팅 비하인드 필름만 남긴다
BEHIND_KEEP = [
    "2026-12-01-inuff-reel-dgzgax-sfqw",
    "2026-12-01-inuff-reel-dgzm9wyyips",
    "2026-11-24-inuff-reel-dghzmqyydqm",
    "2026-11-04-inuff-reel-dfums9us_0x",
    "2026-10-22-inuff-reel-deynlirscvk",
    "2026-09-08-inuff-reel-ddbpmaasvyo",
    "2026-08-31-inuff-reel-dcs0tduyumy",
    "2026-08-24-inuff-reel-dca8dlxsmzc",
    "2026-08-13-inuff-reel-db-lipwsseu",
]

harness = r"""
var __registry = {};
function El(id){
  this.id = id; this.innerHTML = ""; this.textContent = ""; this.value = "";
  this.hidden = false; this.attrs = {}; this._h = {}; this.style = {};
  this.className = ""; this.src = ""; this.parentNode = null;
}
El.prototype.setAttribute = function(k, v){ this.attrs[k] = String(v); if (k === "src") this.src = String(v); };
El.prototype.getAttribute = function(k){ return this.attrs[k]; };
El.prototype.removeAttribute = function(k){ delete this.attrs[k]; if (k === "src") this.src = ""; };
El.prototype.addEventListener = function(t, f){ this._h[t] = f; };
El.prototype.focus = function(){};
El.prototype.select = function(){};
El.prototype.closest = function(){ return null; };
El.prototype.querySelectorAll = function(){ return []; };
El.prototype.appendChild = function(el){ if (el) { this.firstChild = el; el.parentNode = this; } return el; };
El.prototype.removeChild = function(el){ if (this.firstChild === el) this.firstChild = null; if (el) el.parentNode = null; return el; };

var __tabs = [];
["gallery", "route", "profile"].forEach(function(v){
  var b = new El("tab-" + v);
  b.setAttribute("data-view", v);
  b.setAttribute("aria-selected", "false");
  __tabs.push(b);
});

var document = {
  readyState: "complete",
  body: new El("body"),
  getElementById: function(id){
    if (!__registry[id]) __registry[id] = new El(id);
    return __registry[id];
  },
  querySelectorAll: function(sel){ return sel === ".tab" ? __tabs : []; },
  querySelector: function(){ return null; },
  createElement: function(tag){ var e = new El(""); e.tagName = String(tag).toUpperCase(); return e; },
  addEventListener: function(){}
};
var __winH = {};
var window = { scrollTo: function(){}, open: function(){}, addEventListener: function(t, f){ __winH[t] = f; } };
/* 히스토리 스텁 — pushState/back 을 브라우저처럼 흉내 낸다 (back 은 popstate 를 바로 던짐) */
var __hist = { list: [{ state: null }], i: 0, backs: 0 };
var history = {
  pushState: function(st){ __hist.list = __hist.list.slice(0, __hist.i + 1); __hist.list.push({ state: st }); __hist.i++; },
  replaceState: function(st){ __hist.list[__hist.i] = { state: st }; },
  back: function(){ __hist.backs++; if (__hist.i > 0) { __hist.i--; __firePop(); } }
};
function __firePop(){
  if (__winH.popstate) __winH.popstate({ state: __hist.list[__hist.i].state });
}
/* 손가락·브라우저 뒤로가기 = 그냥 back */
function userBack(){ history.back(); }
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

function count(html, needle){
  var n = 0, i = 0;
  while ((i = html.indexOf(needle, i)) !== -1) { n++; i += needle.length; }
  return n;
}
function tab(v){ for (var i=0;i<__tabs.length;i++) if (__tabs[i].attrs["data-view"]===v) return __tabs[i]; }
/* 크게 보기의 영상 iframe — 열 때마다 새로 만들어 #lbvidbox 에 넣는다 */
function lbFrame(){ var b = __registry["lbvidbox"]; return b ? b.firstChild : null; }
function lbFrameSrc(){ var f = lbFrame(); return f ? String(f.attrs["src"] || "") : ""; }
function fake(sel, val){
  return { target: { closest: function(s){ return s === sel ? { getAttribute: function(){ return val; } } : null; } } };
}

var out = {};
""".replace("FALLBACK", json.dumps(fallback)) + APP + r"""

var view = __registry["view"];

/* 1. 전체보기(메인) */
out.feedTiles = count(view.innerHTML, 'class="igtile');
out.feedImgs = count(view.innerHTML, '<img src="assets/');
out.feedMulti = count(view.innerHTML, 'class="igmulti"');
out.feedPlay = count(view.innerHTML, 'class="igplay"');
out.feedDates = count(view.innerHTML, 'class="igdate"');
out.feedPress = count(view.innerHTML, 'class="pcardx"');
out.feedCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
out.feedCatText = String(view.innerHTML.split("</div>")[0] || "");
out.feedNoBlurb = view.innerHTML.indexOf('class="cathead"') === -1 && view.innerHTML.indexOf("시우와 소속사·공식 브랜드가 올린") === -1;
out.hasPressIds = false;
PRESS_IDS.forEach(function(id){ if (view.innerHTML.indexOf('data-post="' + id + '"') !== -1) out.hasPressIds = true; });
out.hasFanIds = false;
FAN_IDS.forEach(function(id){ if (view.innerHTML.indexOf('data-post="' + id + '"') !== -1) out.hasFanIds = true; });
out.hasGoodsIds = false;
GOODS_IDS.forEach(function(id){ if (view.innerHTML.indexOf('data-post="' + id + '"') !== -1) out.hasGoodsIds = true; });
out.badHtml = view.innerHTML.indexOf("undefined") !== -1 || view.innerHTML.indexOf("NaN") !== -1;
out.countText = __registry["count"].innerHTML;
out.infoText = __registry["info"].innerHTML;

/* 1b. 대분류 칩 */
out.chips = count(__registry["chips"].innerHTML, 'data-platform="');
out.chipHTML = String(__registry["chips"].innerHTML || "");
out.chipLabels = (out.chipHTML.match(/<\/span>([^<]+)<span class="n">/g) || []).map(function(x){
  return x.replace("</span>", "").replace('<span class="n">', "");
});
out.chipAllPressed = out.chipHTML.indexOf('data-platform="all" aria-pressed="true"') !== -1;
out.chipWeibo = String((out.chipHTML.match(/data-platform="weibo"[\s\S]*?<\/button>/) || [""])[0]);

/* 1c. 🎬 비하인드 탭 — 플랫폼 탭과 별개로 behind 기록만 모아 본다 */
chip("behind");
out.behindPressed = __registry["chips"].innerHTML.indexOf('data-platform="behind" aria-pressed="true"') !== -1;
out.behindTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.behindHit = 0;
BEHIND_IDS.forEach(function(id){ if (view.innerHTML.indexOf('data-post="' + id + '"') !== -1) out.behindHit++; });
out.behindInfo = String(__registry["info"].innerHTML || "");
out.behindCalHidden = __registry["cal"].hidden;
out.behindBadHtml = view.innerHTML.indexOf("undefined") !== -1 || view.innerHTML.indexOf("NaN") !== -1;
chip("all");

/* 2. 플랫폼별 인스타 스타일 */
function chip(id){
  __registry["chips"]._h["click"](fake("[data-platform]", id));
}
chip("instagram");
out.igTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.igHtml = String(view.innerHTML);
out.igCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
out.igHeadHasLabel = view.innerHTML.indexOf("인스타") !== -1;
out.igOnly = view.innerHTML.indexOf('data-post="') !== -1 && count(view.innerHTML, 'class="rmsect pbox"') > 0;
out.igViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "instagram" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.igViolations++; });
chip("officecrush");
out.ocTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.ocCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
out.ocViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "officecrush" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.ocViolations++; });
chip("xiaohongshu");
out.xhsTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.xhsCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
chip("live");
out.livTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.livViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "live" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.livViolations++; });
chip("youtube");
out.ytTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.ytEmpty = view.innerHTML.indexOf("공식 유튜브 영상은 아직 없어요") !== -1;
chip("inuff");
out.inuffTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.inuffCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
out.inuffViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "inuff" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.inuffViolations++; });
chip("promo");
out.promoTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.promoHtml = String(view.innerHTML);
out.promoViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "promo" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.promoViolations++; });
out.xhsViolations = 0;
chip("xiaohongshu");
ALL_IDS.forEach(function(e){ if (e.platform !== "xiaohongshu" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.xhsViolations++; });
chip("weibo");
/* 💬 웨이보 탭만 12-11 이전 3열 사진 격자로 되돌렸다 (2026-12-13 사용자 지시) */
out.wbGrid = count(view.innerHTML, 'class="iggrid');
out.wbTiles = count(view.innerHTML, 'class="igtile');
out.wbBoxes = count(view.innerHTML, 'class="rmsect pbox"');
out.wbMulti = count(view.innerHTML, 'class="igmulti"');
out.wbDates = count(view.innerHTML, 'class="igdate"');
out.wbFirstPost = String((view.innerHTML.match(/class="igtile[^"]*" data-post="([^"]+)"/) || ["",""])[1]);
out.wbCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
out.wbViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "weibo" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.wbViolations++; });
/* 2c. 📚 잡지 — 이름별 박스 + 낱장 전체 펼침 + 정렬 토글 */
function boxNames(html){
  return (html.match(/class="mboxname">[^<]*/g) || []).map(function(x){ return x.replace('class="mboxname">', ''); });
}
chip("magazine");
out.magBoxes = count(view.innerHTML, 'class="mbox"') + count(view.innerHTML, 'class="mbox undecided"');
out.magTiles = count(view.innerHTML, 'class="rmcard');
out.magShotButtons = count(view.innerHTML, 'data-shot="');
out.magNilTiles = count(view.innerHTML, 'class="rmcard fallback"');
out.magCards = count(view.innerHTML, 'class="rmsect pbox"');
out.magRails = count(view.innerHTML, 'class="rmrail"');
out.magSlidetext = count(view.innerHTML, ' · 옆으로 →');
out.magTitles = (view.innerHTML.match(/<button type="button" class="pboxname"[^>]*>([\s\S]*?)<\/button>/g) || []).map(function(x){ return x.replace(/<[^>]*>/g, ''); });
out.magFirstCardPost = String((view.innerHTML.match(/class="pboxname" data-post="([^"]+)"/) || ["",""])[1]);
out.magNames = boxNames(view.innerHTML);
out.magHtml = String(view.innerHTML);
out.magInfo = String(__registry["info"].innerHTML || "");
out.magCalHidden = __registry["cal"].hidden === true;
out.magSortBtns = count(view.innerHTML, 'data-boxsort="');
out.magSortDesc = view.innerHTML.indexOf('data-boxsort="desc" aria-pressed="true"') !== -1;
out.magViolations = 0;
BOX_ROWS.forEach(function(e){ if (e.platform !== "magazine" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.magViolations++; });
out.magShots = 0;
BOX_ROWS.forEach(function(e){ if (e.platform === "magazine") out.magShots += e.shots; });
(function(){
  var mm = /class="rmcard[^"]*"[^>]*data-shot="(\d+)"/.exec(view.innerHTML);
  out.magShotIdx = mm ? Number(mm[1]) : -1;
  if (mm){
    __registry["view"]._h["click"](fake("[data-shot]", mm[1]));
    out.magLbOpen = __registry["lb"].hidden === false;
    out.magLbSrc = String(__registry["lbimg"].src || "");
    out.magLbVid = lbFrameSrc();
    __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  }
})();
__registry["view"]._h["click"](fake("[data-boxsort]", "asc"));
out.magAscNames = boxNames(view.innerHTML);
out.magAscPressed = view.innerHTML.indexOf('data-boxsort="asc" aria-pressed="true"') !== -1 &&
                    view.innerHTML.indexOf('data-boxsort="desc" aria-pressed="false"') !== -1;
out.magAscFirstTile = String((view.innerHTML.match(/class="rmcard[^"]*"[^>]*data-shot="(\d+)"/) || ["", ""])[1]);
__registry["view"]._h["click"](fake("[data-boxsort]", "desc"));
out.magDescNames = boxNames(view.innerHTML);
out.magDescPressed = view.innerHTML.indexOf('data-boxsort="desc" aria-pressed="true"') !== -1;

/* 2d. ✨ 앰배서더 — 브랜드별 박스 + 낱장 + 정렬 */
chip("ambassador");
out.ambBoxes = count(view.innerHTML, 'class="mbox"') + count(view.innerHTML, 'class="mbox undecided"');
out.ambTiles = count(view.innerHTML, 'class="rmcard');
out.ambDateBadges = count(view.innerHTML, 'class="rmdate"');
out.ambCards = count(view.innerHTML, 'class="rmsect pbox"');
out.ambNilCards = count(view.innerHTML, 'class="rmcard fallback"');
out.ambSlidetext = count(view.innerHTML, ' · 옆으로 →');
out.ambTitles = (view.innerHTML.match(/<button type="button" class="pboxname"[^>]*>([\s\S]*?)<\/button>/g) || []).map(function(x){ return x.replace(/<[^>]*>/g, ''); });
out.ambFirstCardPost = String((view.innerHTML.match(/class="pboxname" data-post="([^"]+)"/) || ["",""])[1]);
out.ambNames = boxNames(view.innerHTML);
out.ambInfo = String(__registry["info"].innerHTML || "");
out.ambSortBtns = count(view.innerHTML, 'data-boxsort="');
out.ambHtml = String(view.innerHTML);
out.ambViolations = 0;
BOX_ROWS.forEach(function(e){ if (e.platform !== "ambassador" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.ambViolations++; });
out.ambShots = 0;
BOX_ROWS.forEach(function(e){ if (e.platform === "ambassador") out.ambShots += e.shots; });
__registry["view"]._h["click"](fake("[data-boxsort]", "asc"));
out.ambAscNames = boxNames(view.innerHTML);
out.ambAscPressed = view.innerHTML.indexOf('data-boxsort="asc" aria-pressed="true"') !== -1;
__registry["view"]._h["click"](fake("[data-boxsort]", "desc"));
out.ambDescNames = boxNames(view.innerHTML);
/* ✨ 브랜드 버튼 줄 — 전체 + 브랜드 버튼, 누르면 그 브랜드 박스만, 다시 누르면 전체, 탭을 옮기면 해제 */
out.ambChips = [];
(function(){
  var re = /data-brand="([^"]*)" aria-pressed="[^"]*">([^<]*)<span class="n">(\d+)/g, mm;
  while ((mm = re.exec(view.innerHTML))) out.ambChips.push([mm[1], mm[2].replace(/\s+$/, ""), Number(mm[3])]);
})();
out.ambChipHtml = String((view.innerHTML.match(/<div class="bchips"[\s\S]*?<\/div>/) || [""])[0]);
out.ambNoFilterNote = count(view.innerHTML, 'class="bnote"');
__registry["view"]._h["click"](fake("[data-brand]", "SnackPaper"));
out.ambBrandFilterNames = boxNames(view.innerHTML);
out.ambBrandFilterPressed = view.innerHTML.indexOf('data-brand="SnackPaper" aria-pressed="true"') !== -1;
out.ambBrandFilterCards = count(view.innerHTML, 'class="rmsect pbox"');
out.ambBrandFilterNote = count(view.innerHTML, 'class="bnote"');
out.ambBrandFilterChips = count(view.innerHTML, 'class="bchip"');
__registry["view"]._h["click"](fake("[data-brand]", "SnackPaper"));
out.ambBrandAgainNames = boxNames(view.innerHTML);
out.ambBrandAgainNote = count(view.innerHTML, 'class="bnote"');
__registry["view"]._h["click"](fake("[data-brand]", "SEROVA"));
out.ambSerovaBefore = boxNames(view.innerHTML);
chip("magazine"); chip("ambassador");
out.ambSerovaReset = boxNames(view.innerHTML);
/* 브랜드 통합 박스 — Bio-E 박스 첫 카드를 열어 그 카드의 날짜·설명·원문 링크가 나오는지 */
(function(){
  var h = String(view.innerHTML || ""), i = h.indexOf('aria-label="Bio-E 아오바이이 — 공식 화보·사진 (1/3)');
  var m = i < 0 ? null : /data-shot="(\d+)"/.exec(h.slice(i));
  out.bioeShotIdx = m ? Number(m[1]) : -1;
  if (m){
    __registry["view"]._h["click"](fake("[data-shot]", m[1]));
    out.bioeLbOpen = __registry["lb"].hidden === false;
    out.bioeLbCap = String(__registry["lbcap"].textContent || "");
    out.bioeLbTitle = String(__registry["lbtitle"].textContent || "");
    out.bioeLbSum = String(__registry["lbsum"].textContent || "");
    out.bioeLbLinks = String(__registry["lblinks"].innerHTML || "");
    __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
    /* 두 번째 카드 = 12-08 12:00 게시물 — 그 카드의 날짜·시각이 박스 머리(12.09)가 아니라 그 카드 것으로 나와야 한다 */
    var re2 = /data-shot="(\d+)"/g, m2, k = 0, second = null;
    while ((m2 = re2.exec(h.slice(i)))) { k++; if (k === 2) { second = m2[1]; break; } }
    if (second !== null){
      __registry["view"]._h["click"](fake("[data-shot]", second));
      out.bioeLbCap2 = String(__registry["lbcap"].textContent || "");
      out.bioeLbSum2 = String(__registry["lbsum"].textContent || "");
      __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
    }
  }
  /* 게시물 상세로도 열어 카드를 넘길 때 날짜·원문 링크가 그 카드 것으로 바뀌는지 */
  __registry["view"]._h["click"](fake("[data-post]", "2026-12-09-bioe-ambassador-photo-1"));
  out.bioePostOpen = __registry["post"].hidden === false;
  out.bioePostDate1 = String(__registry["postdate"].textContent || "");
  out.bioePostLinks1 = String(__registry["postlinks"].innerHTML || "");
  __registry["post"]._h["click"](fake("[data-pnav]", "1"));
  out.bioePostDate2 = String(__registry["postdate"].textContent || "");
  out.bioePostLinks2 = String(__registry["postlinks"].innerHTML || "");
  __registry["post"]._h["click"](fake("[data-pclose]", "1"));
})();
/* 전체보기로 돌아가도 앰배서더 기록이 그대로 나온다 */
chip("all");
out.allHasAmb = 0;
out.allAmbWant = 0;
BOX_ROWS.forEach(function(e){
  if (e.platform !== "ambassador") return;
  if (e.shots) out.allAmbWant++;
  if (view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.allHasAmb++;
});
out.allTilesAfterBox = count(view.innerHTML, 'class="igtile');
chip("fanmeeting");
out.fmTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.fmSectionBoxes = count(view.innerHTML, 'class="rmsect fmfull"');
out.fmSectionCards = count(view.innerHTML, 'class="fmcard');
out.fmSectionFirst = view.innerHTML.indexOf('class="rmsect fmfull"') !== -1 &&
  (view.innerHTML.indexOf('class="rmsect pbox"') === -1 ||
   view.innerHTML.indexOf('class="rmsect fmfull"') < view.innerHTML.indexOf('class="rmsect pbox"'));
out.fmSectionHtml = String(view.innerHTML);
out.fmSectionNames = (view.innerHTML.match(/<h3 class="fmname">([^<]*)<\/h3>/g) || []).map(function(x){ return x.replace(/<[^>]*>/g, ''); });
out.fmSectionDates = (view.innerHTML.match(/<span class="fmdate">([^<]*)<\/span>/g) || []).map(function(x){ return x.replace(/<[^>]*>/g, ''); });
out.fmSectionDurs = (view.innerHTML.match(/<span class="fmdur">([^<]*)<\/span>/g) || []).map(function(x){ return x.replace(/<[^>]*>/g, ''); });
out.fmSectionBadges = (view.innerHTML.match(/<span class="fmbar"><i>([^<]*)<\/i>/g) || []).map(function(x){ return x.replace(/<[^>]*>/g, ''); });
/* 첫 칸(마카오 1차)을 누르면 아카이브 안 유튜브 임베드로 열린다 */
(function(){
  var mm = /class="fmcard[^"]*"[^>]*data-shot="(\d+)"/.exec(view.innerHTML);
  out.fmFirstIdx = mm ? Number(mm[1]) : -1;
  if (mm){
    __registry["view"]._h["click"](fake("[data-shot]", mm[1]));
    out.fmLbOpen = __registry["lb"].hidden === false;
    out.fmLbVid = lbFrameSrc();
    out.fmLbTitle = String(__registry["lbtitle"].textContent || "");
    out.fmLbLinks = String(__registry["lblinks"].innerHTML || "");
    out.fmLbCap = String(__registry["lbcap"].textContent || "");
    __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  }
})();
out.fmViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "fanmeeting" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.fmViolations++; });

/* 2b. 팬캠 */
chip("fan");
out.fanTiles = count(view.innerHTML, 'class="rmsect pbox"');
out.fanCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
out.fanHasLabel = view.innerHTML.indexOf("팬캠") !== -1;
out.fanHasMoved = view.innerHTML.indexOf('data-post="' + MOVED_ID + '"') !== -1;
out.fanDesc = view.innerHTML.indexOf("따로 저장한 사진") !== -1;
out.fanViolations = 0;
ALL_IDS.forEach(function(e){ if (e.platform !== "fan" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.fanViolations++; });

/* 3. 기사 */
chip("press");
out.pressCards = count(view.innerHTML, 'class="rmsect pbox"');
out.pressCat = String((view.innerHTML.match(/data-cathead="([^"]+)"/) || ["",""])[1]);
out.pressLinks = count(view.innerHTML, 'class="pboxlink"');
out.pressDates = count(view.innerHTML, 'class="pboxdate"');
out.pressTitles = count(view.innerHTML, 'class="pboxname"');
out.pressSums = count(view.innerHTML, 'class="pcx-sum"');
out.pressHasTiles = count(view.innerHTML, 'class="igtile');
out.pressFirstHref = String((view.innerHTML.match(/class="pboxlink" href="([^"]+)"/) || ["",""])[1]);

/* 3b. 전체로 복귀 */
chip("all");
out.backTiles = count(view.innerHTML, 'class="igtile');

/* 4. 인스타 게시물 스타일 상세 */
function openPost(id){
  __registry["view"]._h["click"](fake("[data-post]", id));
}
function postInfo(){
  return {
    hidden: __registry["post"].hidden === true ? "closed" : "open",
    name: String(__registry["postname"].textContent || ""),
    handle: String(__registry["posthandle"].textContent || ""),
    date: String(__registry["postdate"].textContent || ""),
    img: String(__registry["postimg"].src || ""),
    imgHidden: __registry["postimg"].hidden === true,
    dots: count(__registry["postdots"].innerHTML, 'class="pdot'),
    dotsOn: count(__registry["postdots"].innerHTML, 'pdot on'),
    dotsHtml: String(__registry["postdots"].innerHTML || ""),
    pcount: String(__registry["postdots"].innerHTML || ""),
    cap: String(__registry["postcap"].textContent || ""),
    capHidden: __registry["postcap"].hidden === true,
    capCls: String(__registry["postcap"].className || ""),
    capKo: String(__registry["postcapkotext"].textContent || ""),
    capKoHidden: __registry["postcapko"].hidden === true,
    tags: String(__registry["posttags"].innerHTML || ""),
    meta: String(__registry["postmeta"].textContent || ""),
    links: String(__registry["postlinks"].innerHTML || ""),
    prevHidden: __registry["postprev"].hidden === true,
    nextHidden: __registry["postnext"].hidden === true,
    playHidden: __registry["postplay"].hidden === true,
    phHidden: __registry["postph"].hidden === true
  };
}
openPost(MULTI_ID);
out.multi = postInfo();
out.multiTitle = String(__registry["post"].innerHTML.indexOf("undefined") !== -1);
out.multiDotsOnIdx = String(out.multi.dotsHtml).indexOf("pdot on");
__registry["post"]._h["click"](fake("[data-pnav]", "1"));
out.multiNext = postInfo();
out.multiStepChanged = out.multiNext.img !== out.multi.img;
out.multiDotsMoved = out.multiNext.dotsHtml.indexOf("pdot on") > out.multiDotsOnIdx;
__registry["post"]._h["click"](fake("[data-pnav]", "-1"));
out.multiBackImg = postInfo().img;
__registry["post"]._h["click"](fake("[data-pclose]", "1"));
out.multiClosed = __registry["post"].hidden === true;

openPost(BIG_ID);
out.big = postInfo();
__registry["post"]._h["click"](fake("[data-pclose]", "1"));

openPost(CAP_ID);
out.capPost = postInfo();
__registry["post"]._h["click"](fake("[data-pclose]", "1"));
openPost(NOCAP_ID);
out.nocapPost = postInfo();
__registry["post"]._h["click"](fake("[data-pclose]", "1"));
openPost(SINGLE_ID);
out.single = postInfo();
__registry["post"]._h["click"](fake("[data-pclose]", "1"));

/* 전체보기 첫 타일 = 최신 게시물 */
openPost(FIRST_ID);
out.first = postInfo();
/* 게시물 안 사진 → 전체화면 뷰어(라이트박스) */
__registry["post"]._h["click"](fake("[data-zoom]", "0"));
out.lbFromPost = __registry["lb"].hidden === false;
out.lbImg = String(__registry["lbimg"].src || "");
out.lbEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
out.lbPos = String(__registry["lbpos"].textContent || "");
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
__registry["post"]._h["click"](fake("[data-pclose]", "1"));

/* 5. 기사 카드 → 게시물 상세 없음(원문 링크) */
chip("press");
out.pressTileClickHasPost = false;
chip("all");

/* 6. 달력 (기본은 접힘 · 달력 버튼으로 펼침) */
out.calHiddenDefault = __registry["cal"].hidden === true;
__registry["chipcal"]._h["click"]({});
out.calShown = __registry["cal"].hidden === false;
out.calCells = count(__registry["cal"].innerHTML, 'class="calcell');
__registry["cal"]._h["click"](fake("[data-calnav]", "-1"));
out.calTrip = count(__registry["cal"].innerHTML, 'calcell trip');
__registry["cal"]._h["click"](fake("[data-calnav]", "1"));
out.calLabels = count(__registry["cal"].innerHTML, 'class="ev');
out.calNav = count(__registry["cal"].innerHTML, 'data-calnav');
out.calHTML = String(__registry["cal"].innerHTML || "");
function calCell(ds){ __registry["cal"]._h["click"](fake("[data-caldate]", ds)); }
function calNavClick(n){ __registry["cal"]._h["click"](fake("[data-calnav]", String(n))); }
calNavClick(1);
calCell("2026-12-02");
out.detDec2 = String(__registry["cal"].innerHTML || "");
calCell("2026-12-02");
out.detClosed = count(__registry["cal"].innerHTML, 'class="caldet"');
calCell("2026-12-18");
out.detDec18 = String(__registry["cal"].innerHTML || "");
calCell("2026-12-11");
out.detDec11 = String(__registry["cal"].innerHTML || "");
calCell("2026-12-25");
out.detEmpty = String(__registry["cal"].innerHTML || "");
__registry["cal"]._h["click"](fake("[data-calgoday]", "2026-12-02"));
out.dateFilterTiles = count(view.innerHTML, 'class="igtile');
out.dateBar = view.innerHTML.indexOf('class="datebar"') !== -1;
out.dateFilterOnlyDay = true;
ALL_IDS.forEach(function(e){
  if (e.date !== "2026-12-02" && view.innerHTML.indexOf('data-post="' + e.id + '"') !== -1) out.dateFilterOnlyDay = false;
});
__registry["cleardate"]._h["click"]({});
out.afterClearDateTiles = count(view.innerHTML, 'class="igtile');
__registry["chipcal"]._h["click"]({});
out.calHiddenAgain = __registry["cal"].hidden === true;

/* 7. 정렬 */
__registry["sort-asc"]._h["click"]({});
out.ascFirst = String((view.innerHTML.match(/data-post="([^"]+)"/) || ["",""])[1]);
out.ascPressed = __registry["sort-asc"].attrs["aria-pressed"] + "/" + __registry["sort-desc"].attrs["aria-pressed"];
__registry["sort-desc"]._h["click"]({});
out.descFirst = String((view.innerHTML.match(/data-post="([^"]+)"/) || ["",""])[1]);

/* 8. 검색 */
__registry["q"].value = "마카오";
__registry["q"]._h["input"]();
out.searchTiles = count(view.innerHTML, 'class="igtile');
out.searchInfo = __registry["info"].innerHTML;
__registry["q"].value = "없는키워드zzz";
__registry["q"]._h["input"]();
out.emptyShown = view.innerHTML.indexOf("조건에 맞는 게시물이 없어요") !== -1;
out.emptyBtn = view.innerHTML.indexOf("reset-filters") !== -1;
__registry["reset-filters"]._h["click"]({});
out.afterReset = count(view.innerHTML, 'class="igtile');

/* 9. 사진 전체(갤러리) */
tab("gallery")._h["click"]();
out.gTiles = count(view.innerHTML, 'class="gtile');
out.gImgs = count(view.innerHTML, '<img src="assets/');
out.gHasGoods = false;
GOODS_IDS.forEach(function(id){ if (view.innerHTML.indexOf('data-post="' + id + '"') !== -1) out.gHasGoods = true; });
out.tabSel = __tabs.map(function(b){ return b.attrs["data-view"] + ":" + b.attrs["aria-selected"]; }).join(",");
/* 갤러리 타일 → 라이트박스 */
(function(){
  var mm = /class="gtile[^"]*" type="button" data-shot="(\d+)"/.exec(view.innerHTML);
  out.gShot = mm ? Number(mm[1]) : -1;
  if (mm){
    __registry["view"]._h["click"](fake("[data-shot]", String(mm[1])));
    out.gLbOpen = __registry["lb"].hidden === false;
    out.gLbEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
    __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  }
})();

/* 10. 프로필 */
tab("profile")._h["click"]();
out.olinks = count(view.innerHTML, 'class="olink"');
out.sitems = count(view.innerHTML, 'class="sitem"');
out.ddays = count(view.innerHTML, 'class="dday');
out.hasName = view.innerHTML.indexOf("박시우") !== -1;
out.goFeed = view.innerHTML.indexOf("go-feed") !== -1;
__registry["go-feed"]._h["click"]({});
out.afterGoFeedTiles = count(view.innerHTML, 'class="igtile');

/* 10b. 🚇 타임라인 */
tab("route")._h["click"]();
out.routeTabSel = tab("route").attrs["aria-selected"];
out.routeGallerySel = tab("gallery").attrs["aria-selected"];
out.routeStops = count(view.innerHTML, 'data-station="');
out.routePeriods = count(view.innerHTML, 'class="rperiod"');
out.routeDots = count(view.innerHTML, 'class="rdot');
out.routeShots = count(view.innerHTML, 'class="rshot');
out.routeShotImgs = count(view.innerHTML, 'class="rshot"><img');
out.routeBlank = count(view.innerHTML, 'class="rshot blank"');
out.routeBadges = count(view.innerHTML, 'class="rty');
out.routeItems = {};
(function(){
  var re = /class="ritem">([^<]*)</g, m;
  while ((m = re.exec(view.innerHTML))) out.routeItems[m[1]] = 1;
})();
out.routeUpcoming = count(view.innerHTML, '>예정<');
out.routeTiles = count(view.innerHTML, 'class="igtile');
out.routeHero = count(view.innerHTML, 'class="rhero"');
out.routeInfo = String(__registry["info"].innerHTML || "");
out.routeHtml = String(view.innerHTML || "");
out.routeCounts = {};
(function(){
  var re = /data-station="(\d+)"[\s\S]{0,400}?기록 (\d+)건 열기/g, m;
  while ((m = re.exec(view.innerHTML))) out.routeCounts[m[1]] = Number(m[2]);
})();
(function(){
  var re = /class="rno">(\d+)</g, m, ns = [];
  while ((m = re.exec(view.innerHTML))) ns.push(Number(m[1]));
  out.routeNos = ns;
})();
out.routeOrder = (function(){
  var re = /data-station="(\d+)"/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) a.push(Number(m[1]));
  return a;
})();

/* 10c. 정거장 클릭 → 그 정거장 기록 목록 → 뒤로가기 */
var routeBase = __hist.i;
out.routeNavBase = routeBase;
__registry["view"]._h["click"](fake("[data-station]", STATION_N));
out.routeStationOpen = count(view.innerHTML, 'data-station="') === 0 && view.innerHTML.indexOf("타임라인으로") !== -1;
out.routeStationBack = count(view.innerHTML, 'data-routback="') === 1;
out.routeStationTiles = count(view.innerHTML, 'class="rmcard');
out.routeStationHead = count(view.innerHTML, 'class="ronehead"');
out.routeStationTitle = String((view.innerHTML.match(/<h2>([^<]+)<\/h2>/) || ["",""])[1]);
out.routeStationNav = __hist.i - routeBase;
out.routeStationIds = {};
(function(){
  var re = /data-post="([^"]+)"/g, m;
  while ((m = re.exec(view.innerHTML))) out.routeStationIds[m[1]] = 1;
})();
out.routeStationMeta = String((view.innerHTML.match(/class="rmeta">([^<]*)</) || ["",""])[1]);
out.routeStationSections = count(view.innerHTML, 'class="rmsect"');
out.routeStationRails = count(view.innerHTML, 'class="rmrail"');
out.routeStationPills = count(view.innerHTML, 'class="rmpill"');
out.routeStationGroups = (function(){
  var re = /<section class="rmsect" data-media="([^"]*)" data-mcount="(\d+)"/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) a.push([m[1], Number(m[2])]);
  return a;
})();
out.routeStationSectionShots = (function(){
  var re = /<section class="rmsect"[\s\S]*?<\/section>/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) a.push(count(m[0], 'data-shot="'));
  return a;
})();
out.routeStationSectionSrcs = (function(){
  var re = /<section class="rmsect"[\s\S]*?<\/section>/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) {
    var imgs = {}, r2 = /<img src="([^"]+)"/g, m2;
    while ((m2 = r2.exec(m[0]))) imgs[m2[1]] = 1;
    a.push(imgs);
  }
  return a;
})();
out.routeStationHeadText = (function(){
  var re = /<section class="rmsect"[\s\S]*?<div class="rmrail"/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) a.push(String((m[0].match(/class="rmhead">([\s\S]*)$/) || ["", ""])[1]));
  return a;
})();
out.routeStationShotSeq = (function(){
  var re = /data-shot="(\d+)"/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) a.push(Number(m[1]));
  return a;
})();
out.routeStationScroll = count(view.innerHTML, 'class="rmrail" role="list"');
out.routeStationHtml = String(view.innerHTML || "");
userBack();
out.routeBackToList = count(view.innerHTML, 'data-station="');
out.routeBackNav = __hist.i - routeBase;

/* 10d. 정거장 카드 → 크게 보기 → 뒤로가기 */
__registry["view"]._h["click"](fake("[data-station]", STATION_N));
out.routeLbPos = "";
(function(){
  var mm = /data-shot="(\d+)"/.exec(view.innerHTML);
  if (!mm) return;
  out.routeFirstShot = mm[1];
  __registry["view"]._h["click"](fake("[data-shot]", mm[1]));
  out.routePostOpen = __registry["lb"].hidden === false;
  out.routeLbEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
  out.routeLbPos = String(__registry["lbpos"].textContent || "");
})();
out.routePostNav = __hist.i - routeBase;
userBack();
out.routePostClosed = __registry["lb"].hidden === true;
out.routePostBackKeepsStation = __registry["lb"].hidden === true && count(view.innerHTML, 'data-station="') === 0 &&
  count(view.innerHTML, 'class="ronehead"') === 1;
out.routePostBackNav = __hist.i - routeBase;
/* 사진 카드(영상 아님) 하나 → 그 사진 크게 보기 */
out.routePhotoEntry = ""; out.routePhotoImg = "";
(function(){
  var mm = /<button class="rmcard" type="button" data-shot="(\d+)"/.exec(view.innerHTML);
  if (!mm) return;
  __registry["view"]._h["click"](fake("[data-shot]", mm[1]));
  out.routePhotoEntry = String(__registry["lbdetail"].attrs["data-entry"] || "");
  out.routePhotoImg = String(__registry["lbimg"].src || "");
  userBack();
})();
/* 사진 없는 기록의 대체 카드 → 게시물 상세 */
out.routeFallbackPost = "";
(function(){
  var mm = /class="rmcard fallback" data-post="([^"]+)"/.exec(view.innerHTML);
  if (!mm) return;
  out.routeFallbackPost = mm[1];
  __registry["view"]._h["click"](fake("[data-post]", mm[1]));
  out.routeFallbackOpen2 = __registry["post"].hidden === false;
  userBack();
})();
userBack();
out.routePostBackToList = count(view.innerHTML, 'data-station="');
out.routePostBackNav = __hist.i - routeBase;

/* 10d-2. 타임라인 1번(검사실의 제안) — STUDIO OAK 유튜브 6박스 */
__registry["view"]._h["click"](fake("[data-station]", "1"));
out.oakStOpen = count(view.innerHTML, 'class="ronehead"') === 1;
out.oakStMeta = String((view.innerHTML.match(/class="rmeta">([^<]*)</) || ["", ""])[1]);
out.oakStGroups = (function(){
  var re = /<section class="rmsect" data-media="([^"]*)" data-mcount="(\d+)"/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) a.push([m[1], Number(m[2])]);
  return a;
})();
out.oakStYtCards = count(view.innerHTML, 'src="assets/youtube/');
out.oakStTitles = (function(){
  var re = /<section class="rmsect" data-media="STUDIO OAK[^"]*"[\s\S]*?<\/section>/g, m, a = [];
  while ((m = re.exec(view.innerHTML))) a.push(m[0]);
  return a;
})();
out.oakStBadHtml = view.innerHTML.indexOf("undefined") !== -1;
out.oakStFirstVid = (function(){
  var mm = /<button class="rmcard vid"[^>]*data-shot="(\d+)"/.exec(view.innerHTML);
  if (!mm) return "";
  __registry["view"]._h["click"](fake("[data-shot]", mm[1]));
  out.oakLbOpen = __registry["lb"].hidden === false;
  out.oakLbFrame = lbFrameSrc();
  out.oakLbTitle = String(__registry["lbtitle"].textContent || "");
  out.oakLbLinks = String(__registry["lblinks"].innerHTML || "");
  userBack();
  return mm[1];
})();
userBack();
out.oakStBack = count(view.innerHTML, 'data-station="');

/* 10e. 정거장을 연 채 다른 탭으로 넘어가면 쌓아 둔 칸도 걷힌다 */
__registry["view"]._h["click"](fake("[data-station]", STATION_N));
tab("gallery")._h["click"]();
out.routeTabSwitchNav = __hist.i - routeBase;
out.routeTabSwitchView = count(view.innerHTML, 'class="gtile') > 0;
tab("route")._h["click"]();
out.routeBackListAgain = count(view.innerHTML, 'data-station="');
tab("gallery")._h["click"]();

/* 11. 구매품 구역 */
out.goodsPressed0 = String(__registry["chipgoods"].attrs["aria-pressed"] || "");
out.goodsChipText = String(__registry["chipgoods"].innerHTML || "");
__registry["chipgoods"]._h["click"]({});
out.goodsPressed1 = String(__registry["chipgoods"].attrs["aria-pressed"] || "");
out.goodsCards = count(view.innerHTML, 'data-goods="');
out.goodsFigs = count(view.innerHTML, '<button type="button" class="gfig');
out.goodsCalHidden = __registry["cal"].hidden === true;
out.goodsBadHtml = view.innerHTML.indexOf("undefined") !== -1;
__registry["chipgoods"]._h["click"]({});
out.goodsClosed = count(view.innerHTML, 'data-goods="') === 0;
out.afterGoodsTiles = count(view.innerHTML, 'class="igtile');

/* 13. 전신샷 구역 */
out.lookPressed0 = String(__registry["chiplook"].attrs["aria-pressed"] || "");
out.lookChipText = String(__registry["chiplook"].innerHTML || "");
out.lookCount = LOOKS.length;
__registry["chiplook"]._h["click"]({});
out.lookPressed1 = String(__registry["chiplook"].attrs["aria-pressed"] || "");
out.lookTiles = count(view.innerHTML, 'class="looktile');
out.lookImgs = count(view.innerHTML, '<img src="assets/');
out.lookBadges = count(view.innerHTML, 'class="lbadge');
out.lookCalHidden = __registry["cal"].hidden === true;
out.lookBadHtml = view.innerHTML.indexOf("undefined") !== -1;
out.lookInfo = String(__registry["info"].innerHTML || "");
out.lookBadShots = 0;
LOOK_SHOTS.forEach(function(src){ if (view.innerHTML.indexOf('src="' + src + '"') === -1) out.lookBadShots++; });
(function(){
  var mm = /class="looktile" data-shot="(\d+)"/.exec(view.innerHTML);
  out.lookShot = mm ? Number(mm[1]) : -1;
  if (mm){
    __registry["view"]._h["click"](fake("[data-shot]", String(mm[1])));
    out.lookLbOpen = __registry["lb"].hidden === false;
    __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  }
})();
__registry["chiplook"]._h["click"]({});
out.lookClosed = count(view.innerHTML, 'class="looktile') === 0;
out.afterLooksTiles = count(view.innerHTML, 'class="igtile');
__registry["chiplook"]._h["click"]({});
__registry["chips"]._h["click"](fake("[data-platform]", "fan"));
out.looksOffByPlatform = String(__registry["chiplook"].attrs["aria-pressed"]) === "false";
__registry["chips"]._h["click"](fake("[data-platform]", "all"));
out.afterLooksReset = count(view.innerHTML, 'class="igtile');

/* 13b. 🃏 포카·스캔본 탭 */
out.pocaChipText = String((__registry["chips"].innerHTML.match(/data-platform="poca"[\s\S]*?<\/button>/) || [""])[0]);
__registry["chips"]._h["click"](fake("[data-platform]", "poca"));
out.pocaPressed = __registry["chips"].innerHTML.indexOf('data-platform="poca" aria-pressed="true"') !== -1;
out.pocaTiles = count(view.innerHTML, 'class="looktile pocatile"');
out.pocaImgs = count(view.innerHTML, '<img src="assets/2026-11-28-poca-macao3');
out.pocaNums = count(view.innerHTML, 'class="pnum"');
out.pocaDriveLinks = count(view.innerHTML, "drive.google.com/drive/folders/");
out.pocaHero = (view.innerHTML.indexOf("소장 포토카드 스캔본") !== -1) && (view.innerHTML.indexOf("포카 · 스캔본") !== -1);
out.pocaInfo = String(__registry["info"].innerHTML || "");
out.pocaBadHtml = view.innerHTML.indexOf("undefined") !== -1 || view.innerHTML.indexOf("NaN") !== -1;
out.pocaBadShots = 0;
POCA_SHOTS.forEach(function(src){ if (view.innerHTML.indexOf('src="' + src + '"') === -1) out.pocaBadShots++; });
(function(){
  var mm = /class="looktile pocatile" data-shot="(\d+)"/.exec(view.innerHTML);
  out.pocaShot = mm ? Number(mm[1]) : -1;
  if (mm){
    __registry["view"]._h["click"](fake("[data-shot]", String(mm[1])));
    out.pocaLbOpen = __registry["lb"].hidden === false;
    out.pocaLbImg = String(__registry["lbimg"].src || "");
    __registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
  }
})();
__registry["chips"]._h["click"](fake("[data-platform]", "all"));
out.afterPocaTiles = count(view.innerHTML, 'class="igtile');
out.pocaInFeed = view.innerHTML.indexOf('data-post="' + POCA_ID + '"') !== -1;

/* 12. 사진 수정 메모 — 라이트박스 */
openPost(MULTI_ID);
__registry["post"]._h["click"](fake("[data-zoom]", "0"));
out.memoPanel = __registry["lbmemo"].hidden === false;
out.memoTarget = String(__registry["lbmtarget"].textContent || "");
__registry["lbmtext"].value = "10/19 MLB로 이동";
__registry["lbmsave"]._h["click"]({ stopPropagation: function(){} });
out.memoStore = Object.keys(JSON.parse(__ls["siwoo:memos"] || "{}")).length;
out.memoBar = __registry["memobar"].hidden === false;
out.memoKey = Object.keys(JSON.parse(__ls["siwoo:memos"] || "{}"))[0] || "";
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
__registry["post"]._h["click"](fake("[data-pclose]", "1"));

/* 13. 게시물 메모(카드) */
openPost(MULTI_ID);
__registry["post"]._h["click"](fake("[data-memo]", MULTI_ID));
out.memoModal = __registry["memobox"].hidden === false;
__registry["memotext"].value = "날짜 2026-09-24";
__registry["memosave"]._h["click"]({});
out.memoModalClosed = __registry["memobox"].hidden === true;
out.memoStore2 = Object.keys(JSON.parse(__ls["siwoo:memos"] || "{}")).length;
__registry["memocopy"]._h["click"]({});
out.copyShown = __registry["copybox"].hidden === false;
out.copyText = String(__registry["copytext"].value || "");
__registry["copyclose"]._h["click"]({});
__registry["post"]._h["click"](fake("[data-pclose]", "1"));

/* 14b. 웨이보 상세 — 영상은 드라이브 임베드, 사진은 캐러셀 */
chip("weibo");
openPost(WB_VIDEO_ID);
out.wbVid = postInfo();
out.wbVidPlay = __registry["postplay"].hidden === false;
out.wbVidMeta = String(__registry["postmeta"].textContent || "");
out.wbVidLinks = String(__registry["postlinks"].innerHTML || "");
__registry["post"]._h["click"](fake("[data-zoom]", "0"));
out.wbLbClass = String(__registry["lb"].className || "");
out.wbLbSrc = lbFrameSrc();
out.wbLbFrameHidden = !lbFrame();
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
__registry["post"]._h["click"](fake("[data-pclose]", "1"));
openPost(WB_PHOTO_ID);
out.wbPhoto = postInfo();
__registry["post"]._h["click"](fake("[data-zoom]", "0"));
out.wbLbKo = String(__registry["lbsumko"].textContent || "");
out.wbLbKoHidden = __registry["lbsumko"].hidden === true;
out.wbLbSum = String(__registry["lbsum"].textContent || "");
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
__registry["post"]._h["click"](fake("[data-pclose]", "1"));
openPost(NOKO_ID);
out.nokoPost = postInfo();
__registry["post"]._h["click"](fake("[data-pclose]", "1"));
chip("all");

/* 14. 태그 → 키워드 검색 */
openPost(MULTI_ID);
var kw = String((__registry["posttags"].innerHTML.match(/data-kw="([^"]+)"/) || ["",""])[1]);
out.kw = kw;
__registry["post"]._h["click"](fake("[data-kw]", kw));
out.kwClosed = __registry["post"].hidden === true;
out.kwQ = String(__registry["q"].value || "");
out.kwTiles = count(view.innerHTML, 'class="igtile');
__registry["reset-filters"]._h["click"]({});
out.kwReset = count(view.innerHTML, 'class="igtile');

/* 16. 휴대폰 뒤로가기(popstate)로 상세·라이트박스 닫기 */
function clickPost(sel, val){ __registry["post"]._h["click"](fake(sel, val)); }
function lbCloseBtn(){ __registry["lbclose"]._h["click"]({ stopPropagation: function(){} }); }
var navBase = __hist.i;
out.navBase = navBase;
out.navDepthBefore = __hist.i - navBase;

/* 16a. 상세 열고 뒤로가기 → 상세 닫힘 */
openPost(MULTI_ID);
out.navPostDepth = __hist.i - navBase;
userBack();
out.navBackClosesPost = __registry["post"].hidden === true && __hist.i === navBase;

/* 16b. 중첩: 상세 → 라이트박스 → 뒤로가기 두 번 (라이트박스 → 상세 순서) */
openPost(MULTI_ID);
clickPost("[data-zoom]", "0");
out.navNestedDepth = __hist.i - navBase;
out.navNestedLb = __registry["lb"].hidden === false;
userBack();
out.navBack1LbClosed = __registry["lb"].hidden === true;
out.navBack1PostStays = __registry["post"].hidden === false;
userBack();
out.navBack2PostClosed = __registry["post"].hidden === true;
out.navBack2Base = __hist.i === navBase;

/* 16c. X 로 닫으면 쌓아 둔 칸도 걷어 낸다 — 그 뒤 뒤로가기 한 번이면 상세가 닫힌다 */
openPost(MULTI_ID);
clickPost("[data-zoom]", "0");
lbCloseBtn();
out.navXDepth = __hist.i - navBase;
out.navXKeepsPost = __registry["post"].hidden === false;
userBack();
out.navAfterXClosesPost = __registry["post"].hidden === true && __hist.i === navBase;

/* 16d. 라이트박스 안에서 옆 사진으로 넘겨도 칸은 하나 */
openPost(MULTI_ID);
clickPost("[data-zoom]", "0");
__registry["lbnext"]._h["click"]({ stopPropagation: function(){} });
out.navStepDepth = __hist.i - navBase;
userBack();
out.navStepClosesLb = __registry["lb"].hidden === true && __registry["post"].hidden === false;
userBack();
out.navStepClosesPost = __registry["post"].hidden === true && __hist.i === navBase;

/* 16e. 메모 시트가 맨 위 — 뒤로가기는 메모만 닫는다 */
openPost(MULTI_ID);
clickPost("[data-memo]", MULTI_ID);
out.navMemoOpen = __registry["memobox"].hidden === false;
out.navMemoDepth = __hist.i - navBase;
userBack();
out.navMemoBackClosesMemo = __registry["memobox"].hidden === true;
out.navMemoBackKeepsPost = __registry["post"].hidden === false;
userBack();
out.navMemoBackClosesPost = __registry["post"].hidden === true && __hist.i === navBase;

/* 16f. 배경(빈 곳) 클릭으로 닫아도 칸이 걷힌다 */
openPost(MULTI_ID);
__registry["post"]._h["click"]({ target: __registry["post"] });
out.navBackdropClosesPost = __registry["post"].hidden === true && __hist.i === navBase;
openPost(MULTI_ID);
clickPost("[data-zoom]", "0");
__registry["lb"]._h["click"]({ target: __registry["lb"] });
out.navLbBackdropClosesLb = __registry["lb"].hidden === true && __registry["post"].hidden === false;
out.navLbBackdropDepth = __hist.i - navBase;
userBack();
out.navLbBackdropThenBack = __registry["post"].hidden === true && __hist.i === navBase;

/* 16g. 다 닫은 뒤 뒤로가기는 화면을 건드리지 않는다 */
userBack();
out.navIdleSafe = __registry["post"].hidden === true && __registry["lb"].hidden === true &&
  __registry["memobox"].hidden === true && __hist.i === navBase;

/* 16h. iframe 내비게이션이 끼어 state 가 지워진 칸(null) — 뒤로가기 한 번에 창 하나만 닫고 칸을 보정 */
openPost(MULTI_ID);
clickPost("[data-zoom]", "0");
__hist.list[__hist.i - 1] = { state: null };
userBack();
out.navNullClosesOne = __registry["lb"].hidden === true && __registry["post"].hidden === false;
out.navNullRepaired = __hist.i === navBase + 2;
userBack();
out.navNullThenPost = __registry["post"].hidden === true && __hist.i === navBase + 1;
userBack();
out.navNullIdle = __registry["post"].hidden === true && __registry["lb"].hidden === true;

/* 16i. 정거장 → 영상(iframe) → 뒤로가기 두 번 = 영상, 정거장 순서로 하나씩 */
(function(){
  var stBase = __hist.i;
  tab("route")._h["click"]();
  __registry["view"]._h["click"](fake("[data-station]", STVID_N));
  var re2 = /data-shot="(\d+)"/g, m2, found = "";
  while ((m2 = re2.exec(view.innerHTML))){
    __registry["view"]._h["click"](fake("[data-shot]", m2[1]));
    if (lbFrameSrc()){ found = m2[1]; break; }
    if (__registry["lb"].hidden === false) userBack();   /* 영상이 아닌 칸은 닫고 다음 칸 */
  }
  out.stVidShot = found;
  out.stVidFrame = lbFrameSrc();
  out.stVidOpen = found !== "" && __registry["lb"].hidden === false;
  userBack();
  out.stVidBack1 = __registry["lb"].hidden === true && count(view.innerHTML, 'class="ronehead"') === 1;
  out.stVidBack1Frame = lbFrameSrc();
  userBack();
  out.stVidBack2 = count(view.innerHTML, 'class="ronehead"') === 0 && count(view.innerHTML, 'data-station="') > 0;
  out.stVidNavClean = __hist.i === stBase;
  tab("gallery")._h["click"]();   /* 뒤 테스트는 사진 전체에서 시작 */
})();

/* 18. 🎙 인터뷰 게시판 — 전체·영상 인터뷰·서면 인터뷰 */
function subChips(){ var h = __registry["subtabs"].innerHTML, o = [], re = /class="subtab" data-sub="([^"]+)" aria-pressed="(true|false)">([^<]*)<span class="n">(\d+)/g, m;
  while ((m = re.exec(h))) o.push(m[1] + ":" + m[3] + ":" + m[4] + ":" + m[2]);
  return o; }
function clickSub(v){ __registry["subtabs"]._h["click"](fake("[data-sub]", v)); }
chip("interview");
out.ivBoard = view.innerHTML.indexOf('class="ivlist"') !== -1;
out.ivRows = count(view.innerHTML, 'class="ivrow"');
out.ivTitle = String((view.innerHTML.match(/<span class="ivmedia">([^<]*)/) || ["", ""])[1]);
out.ivDates = count(view.innerHTML, 'class="ivdate"');
out.ivQn = count(view.innerHTML, 'class="ivqn"');
out.ivKindBadge = count(view.innerHTML, 'class="ivkind"');
out.ivSubChips = subChips().join("|");
out.ivInfo = String(__registry["info"].innerHTML);
out.ivChipPressed = __registry["chips"].innerHTML.indexOf('data-platform="interview" aria-pressed="true"') !== -1;
var firstIv = String((view.innerHTML.match(/data-iv="([^"]+)"/) || ["", ""])[1]);
out.ivFirstId = firstIv;
__registry["view"]._h["click"](fake("[data-iv]", firstIv));
out.ivOpenShown = __registry["ivpost"].hidden === false;
out.ivQmarks = count(__registry["ivcontent"].innerHTML, 'class="qmark"');
out.ivParas = count(__registry["ivcontent"].innerHTML, 'class="aline"');
out.ivMediaHead = String(__registry["ivo"].innerHTML);
out.ivLink = String((__registry["ivcontent"].innerHTML.match(/class="ivlinks"[\s\S]*?<a href="([^"]+)/) || ["", ""])[1]);
out.ivBad = __registry["ivcontent"].innerHTML.indexOf("undefined") !== -1 ||
  __registry["ivcontent"].innerHTML.indexOf("NaN") !== -1;
__registry["ivclose"]._h["click"]({});
out.ivClosed = __registry["ivpost"].hidden === true;
/* 영상 인터뷰만 보기 */
clickSub("video");
out.ivVidRows = count(view.innerHTML, 'class="ivrow"');
out.ivVidBadges = count(view.innerHTML, 'class="ivkind"');
out.ivVidInfo = String(__registry["info"].innerHTML);
out.ivVidPressed = count(__registry["subtabs"].innerHTML, 'data-sub="video" aria-pressed="true"');
var firstVidIv = String((view.innerHTML.match(/data-iv="([^"]+)"/) || ["", ""])[1]);
out.ivVidFirst = firstVidIv;
/* 인스타 릴스로만 공개된 영상 인터뷰(MMM) — 임베드 대신 원문 링크 상자 */
__registry["view"]._h["click"](fake("[data-iv]", "iv-2026-12-02-mmm-mag"));
out.ivIgFrame = count(__registry["ivcontent"].innerHTML, 'class="ivvid"');
out.ivIgLinkBox = count(__registry["ivcontent"].innerHTML, 'class="ivvidlink"');
__registry["ivclose"]._h["click"]({});
/* 유튜브 영상 인터뷰(SOHU KOREA) — 본문 위에 임베드 iframe */
__registry["view"]._h["click"](fake("[data-iv]", "iv-2026-07-24-sohu-korea"));
out.ivVidFrame = String((__registry["ivcontent"].innerHTML.match(/class="ivvid"><iframe src="([^"]+)/) || ["", ""])[1]);
out.ivVidQmarks = count(__registry["ivcontent"].innerHTML, 'class="qmark"');
out.ivVidNote = count(__registry["ivcontent"].innerHTML, 'class="ivvnote"');
out.ivVidDur = count(__registry["ivcontent"].innerHTML, 'class="ivdur"');
out.ivVidLink = String((__registry["ivcontent"].innerHTML.match(/class="ivlinks"[\s\S]*?<a href="([^"]+)/) || ["", ""])[1]);
out.ivVidBad = __registry["ivcontent"].innerHTML.indexOf("undefined") !== -1;
__registry["ivclose"]._h["click"]({});
/* 서면 인터뷰만 보기 */
clickSub("text");
out.ivTextRows = count(view.innerHTML, 'class="ivrow"');
out.ivTextBadges = count(view.innerHTML, 'class="ivkind"');
out.ivTextPressed = count(__registry["subtabs"].innerHTML, 'data-sub="text" aria-pressed="true"');
var firstTextIv = String((view.innerHTML.match(/data-iv="([^"]+)"/) || ["", ""])[1]);
__registry["view"]._h["click"](fake("[data-iv]", firstTextIv));
out.ivTextQmarks = count(__registry["ivcontent"].innerHTML, 'class="qmark"');
out.ivTextFrame = count(__registry["ivcontent"].innerHTML, 'class="ivvid"');
__registry["ivclose"]._h["click"]({});
/* 샤오홍슈 — 전체·이미지·영상 */
chip("xiaohongshu");
out.xhsSubChips = subChips().join("|");
out.xhsRowsAll = count(view.innerHTML, 'class="rmhead"');
out.xhsInfoAll = String(__registry["info"].innerHTML);
clickSub("image");
out.xhsRowsImage = count(view.innerHTML, 'class="rmhead"');
out.xhsImageSub = count(__registry["subtabs"].innerHTML, 'data-sub="image" aria-pressed="true"');
clickSub("video");
out.xhsRowsVideo = count(view.innerHTML, 'class="rmhead"');
out.xhsVideoWord = count(view.innerHTML, "영상");
out.xhsInfoVideo = String(__registry["info"].innerHTML);
clickSub("all");
out.xhsRowsBack = count(view.innerHTML, 'class="rmhead"');
chip("all");
out.subOnAll = __registry["subtabs"].hidden;
out.subOnAllHtml = String(__registry["subtabs"].innerHTML || "");
chip("weibo");
out.subOnWeibo = __registry["subtabs"].hidden;
/* 사진 전체·타임라인·정거장 화면에서는 서브 탭을 띄우지 않는다 */
chip("interview");
tab("gallery")._h["click"]();
out.subOnGallery = __registry["subtabs"].hidden;
tab("route")._h["click"]();
out.subOnRoute = __registry["subtabs"].hidden;
tab("gallery")._h["click"]();
chip("all");

/* 19. 사진 칸에는 '관련 영상' 링크를 붙이지 않는다 — 모든 글에 동일하게 적용 */
function lbLinks(){ return String(__registry["lblinks"].innerHTML || ""); }
openPost(MIX_ID);
clickPost("[data-zoom]", String(MIX_PHOTO_I));
out.mixLbOpen = __registry["lb"].hidden === false;
out.mixLbPhotoLinks = lbLinks();
out.mixLbPhotoPlay = count(out.mixLbPhotoLinks, "data-play=");
out.mixLbPhotoVideoWord = out.mixLbPhotoLinks.indexOf("영상") !== -1;
out.mixLbPhotoMp4 = out.mixLbPhotoLinks.indexOf(".mp4") !== -1;
out.mixLbPhotoKeepsPhoto = out.mixLbPhotoLinks.indexOf("사진 폴더") !== -1 || out.mixLbPhotoLinks.indexOf("원문") !== -1 || out.mixLbPhotoLinks.indexOf("Drive 원본") !== -1;
out.mixLbPhotoMeta = String(__registry["lbcap"].textContent || "");
out.mixLbPhotoImg = String(__registry["lbimg"].src || "");
out.mixLbPhotoFrame = lbFrameSrc();
out.mixPostLinks = String(__registry["postlinks"].innerHTML || "");
out.mixPostPhotoVideoWord = out.mixPostLinks.indexOf("영상") !== -1;
userBack();
out.mixLbClosed = __registry["lb"].hidden === true;
out.mixPostStillOpen = __registry["post"].hidden === false;
userBack();
out.mixPostClosed = __registry["post"].hidden === true;
/* (b) 같은 묶음의 영상 칸 — 그 영상 자체는 그대로 열린다 */
openPost(MIX_ID);
for (var mi = 0; mi < MIX_VID_I; mi++) clickPost("[data-pnav]", "1");
out.mixVidPostPlay = __registry["postplay"].hidden === false;
clickPost("[data-zoom]", String(MIX_VID_I));
out.mixVidLbLinks = lbLinks();
out.mixVidLbPlay = count(out.mixVidLbLinks, "data-play=");
out.mixVidLbMeta = String(__registry["lbcap"].textContent || "");
userBack();
userBack();
/* (c) 순수 영상 게시물(스틸 한 장)도 재생 버튼은 남는다 */
openPost(VID_ID);
out.vidPostPlay = __registry["postplay"].hidden === false;
clickPost("[data-zoom]", "0");
out.vidLbLinks = lbLinks();
out.vidLbPlay = count(out.vidLbLinks, "data-play=");
userBack();
userBack();
out.endPostClosed = __registry["post"].hidden === true && __registry["lb"].hidden === true;

/* 20. 정거장 머리 날짜 — 여러 날에 걸친 정거장은 endDate 로 범위 */
function stationMeta(n){
  tab("route")._h["click"]();
  __registry["view"]._h["click"](fake("[data-station]", String(n)));
  var m2 = /class="rmeta">([^<]*)</.exec(view.innerHTML);
  var got = m2 ? m2[1] : "";
  userBack();
  return got;
}
out.st36meta = stationMeta(ST36_N);
out.st17meta = stationMeta(ST17_N);
/* Drive 백업이 없는 도착 영상 — 뷰어에서 임베드 주소 없이 커버·원문만 */
chip("all");
out.arrLb = (function(){
  openPost(ARR_ID);
  var r = { postOpen: __registry["post"].hidden === false };
  for (var ai = 0; ai < ARR_I; ai++) clickPost("[data-pnav]", "1");
  clickPost("[data-zoom]", String(ARR_I));
  r.lbOpen = __registry["lb"].hidden === false;
  r.frameSrc = lbFrameSrc();
  r.frameHidden = !lbFrame();
  r.img = String(__registry["lbimg"].src || "");
  r.links = lbLinks();
  r.meta = String(__registry["lbcap"].textContent || "");
  userBack(); userBack();
  return r;
})();

/* 21b. 🗑️ 숨기기 — 상세에서 한 장 숨기면 그 자리에서 사라지고, 배지·복사·되돌리기가 따라온다 */
function hideDB(){ return String(__ls[HIDE_KEY] || ""); }
function hideBadge(){ return __registry["hidebar"].hidden === false; }
function hideCountText(){ return String(__registry["hidecount"].textContent || ""); }
chip(HIDE_PLAT);
out.hideStartShots = count(view.innerHTML, 'data-shot="');
out.hideStartHasAsset = view.innerHTML.indexOf(HIDE_ASSET) !== -1;
__registry["view"]._h["click"](fake("[data-post]", HIDE_ID));
out.hidePostOpen = __registry["post"].hidden === false;
clickPost("[data-hide]", HIDE_ID + "|0");
out.hidePostClosed = __registry["post"].hidden === true;
out.hideBarShown = hideBadge();
out.hideCount1 = hideCountText();
out.hideStore1 = hideDB();
out.hideAssetGone = view.innerHTML.indexOf(HIDE_ASSET) === -1;
out.hideAssetCountAfter = count(view.innerHTML, 'data-shot="');
/* 복사 — 이 환경에는 클립보드가 없어 복사 창(#copybox)으로 떨어진다 */
__registry["hidecopy"]._h["click"]({ stopPropagation: function(){} });
out.hideCopyBox = __registry["copybox"].hidden === false;
out.hideCopyText = String(__registry["copytext"].value || "");
/* 되돌리기 — 저장소를 비우고 원래 사진·카드를 되살린다 */
__registry["hideundo"]._h["click"]({ stopPropagation: function(){} });
out.hideBarHiddenAgain = __registry["hidebar"].hidden === true;
out.hideStoreEmpty = hideDB();
out.hideRestored = view.innerHTML.indexOf(HIDE_ASSET) !== -1;
out.hideRestoredCount = count(view.innerHTML, 'data-shot="');
/* 사진을 하나씩 다 숨기면 게시물 카드도 목록에서 사라진다 */
for (var hi = 0; hi < HIDE_COUNT; hi++){
  __registry["view"]._h["click"](fake("[data-post]", HIDE_ID));
  clickPost("[data-hide]", HIDE_ID + "|0");
}
out.hideCardGone = view.innerHTML.indexOf('data-post="' + HIDE_ID + '"') === -1;
out.hideCountAll = hideCountText();
out.hideStoreAll = hideDB();
__registry["hideundo"]._h["click"]({ stopPropagation: function(){} });
out.hideCardBack = view.innerHTML.indexOf('data-post="' + HIDE_ID + '"') !== -1;
out.hideBadgeOff = __registry["hidebar"].hidden === true;
/* 27. 🍑 말랑콩떡시우 — 칸 자체가 도는 격자 (2026-12-14 사용자: “격자식으로 자동재생으로 올려 누르면 재생되게 말고”) */
chip("bolppalmuk");
out.bolPressed = __registry["chips"].innerHTML.indexOf('data-platform="bolppalmuk" aria-pressed="true"') !== -1;
out.bolHtml = String(view.innerHTML);
out.bolVideos = count(view.innerHTML, "<video autoplay loop muted playsinline");
out.bolTiles = count(view.innerHTML, 'class="boltile');
out.bolLoop = 0;
BOL_LOOPS.forEach(function(src){ if (view.innerHTML.indexOf('src="' + src + '"') !== -1) out.bolLoop++; });
out.bolPoster = count(view.innerHTML, 'poster="assets/');
out.bolNoPlayBtn = view.innerHTML.indexOf("igplay") === -1 && view.innerHTML.indexOf("playbig") === -1;
out.bolInfo = String(__registry["info"].innerHTML || "");
out.bolCalHidden = __registry["cal"].hidden;
out.bolHero = view.innerHTML.indexOf("말랑콩떡시우") !== -1;
out.bolBadHtml = view.innerHTML.indexOf("undefined") !== -1 || view.innerHTML.indexOf("NaN") !== -1;
out.bolOnly = 0;
BOL_IDS.forEach(function(id){ if (view.innerHTML.indexOf('data-shot="') !== -1 && out.bolHtml.indexOf(id) === -1) out.bolOnly++; });
out.bolFeedClean = true;
BOL_IDS.forEach(function(id){ if (view.innerHTML.indexOf('data-post="' + id + '"') !== -1) out.bolFeedClean = false; });
/* 칸을 누르면 크게 보기에서 그 칸의 경량 mp4 가 바로 재생된다 (Drive iframe 아님) */
view._h["click"](fake("[data-shot]", "1"));
out.bolLbHidden = __registry["lb"].hidden;
out.bolLbTag = lbFrame() ? String(lbFrame().tagName || "") : "";
out.bolLbSrc = lbFrameSrc();
out.bolLbControls = !!(lbFrame() && lbFrame().attrs && lbFrame().attrs["controls"] !== undefined);
out.bolLbTitle = String(__registry["lbtitle"].textContent || "");
out.bolLbLinks = String(__registry["lblinks"].innerHTML || "");
userBack();
out.bolLbClosed = __registry["lb"].hidden === true;
chip("all");

JSON.stringify(out);
"""

harness = harness.replace("MOVED_ID", json.dumps("2026-10-21-fan-oct-late"))
harness = harness.replace("STATION_N", json.dumps(str(STATION["n"])))
harness = harness.replace("ST36_N", json.dumps(str([st for st in RST if st["name"] == "MLB China 광저우 팬미팅"][0]["n"])))
harness = harness.replace("ST17_N", json.dumps(str([st for st in RST if st["name"] == "파리 패션위크"][0]["n"])))
harness = harness.replace("STVID_N", json.dumps(str([st for st in RST if st["name"] == "MLB China 광저우 팬미팅"][0]["n"])))
GW_BOX = [e for e in ALL if e["id"] == "2026-12-11-guangzhou-fansign"][0]
ARR_I = tl(GW_BOX).index("assets/2026-12-11-xhs-6b1bdc3c.jpg")   # 도착 영상 카드(9번째, 뒤에 12-12 현장 카드가 붙는다)
harness = harness.replace("ARR_ID", json.dumps(GW_BOX["id"]))
harness = harness.replace("ARR_I", json.dumps(ARR_I))
harness = harness.replace("PRESS_IDS", json.dumps([e["id"] for e in PRESS]))
harness = harness.replace("FAN_IDS", json.dumps([e["id"] for e in FAN]))
harness = harness.replace("GOODS_IDS", json.dumps([e["id"] for e in GOODS]))
harness = harness.replace("BEHIND_IDS", json.dumps([e["id"] for e in BEHIND]))
POCA = plat_list(ALL, "poca")
harness = harness.replace("LOOK_SHOTS", json.dumps([it["shot"] for it in LOOKS]))
harness = harness.replace("POCA_ID", json.dumps(POCA[0]["id"]))
harness = harness.replace("POCA_SHOTS", json.dumps([t for e in POCA for t in (e.get("thumbs") or [])]))
harness = harness.replace("LOOKS", json.dumps([it["shot"] for it in LOOKS]))
harness = harness.replace("ALL_IDS", json.dumps([e["id"] for e in ALL]))
harness = harness.replace("BOX_ROWS", json.dumps([
    {"id": e["id"], "platform": e["platform"], "date": e["date"],
     "magazine": e.get("magazine"), "brand": e.get("brand"), "shots": len(tl(e))}
    for e in ALL], ensure_ascii=False))
WB = plat_list(POSTS, "weibo")
KO_WEIBO = [e for e in WB if (e.get("captionKo") or "").strip()]
noko_post = [e for e in MEDIA_POSTS if (e.get("caption") or "").strip() and not (e.get("captionKo") or "").strip()][0]
harness = harness.replace("NOKO_ID", json.dumps(noko_post["id"]))
harness = harness.replace("WB_VIDEO_ID", json.dumps([e for e in WB if e.get("videos")][0]["id"]))
harness = harness.replace("WB_PHOTO_ID", json.dumps(max([e for e in WB if not e.get("videos")], key=lambda e: len(tl(e)))["id"]))


def pick(pred, key):
    rows = [e for e in MEDIA_POSTS if pred(e)]
    rows.sort(key=key, reverse=True)
    return rows


multi = pick(lambda e: len(tl(e)) > 1 and len(tl(e)) <= 12, lambda e: len(tl(e)))[0]
big = pick(lambda e: len(tl(e)) > 12, lambda e: len(tl(e)))[0]
single = pick(lambda e: len(tl(e)) == 1, lambda e: e["date"])[0]
cap_post = [e for e in MEDIA_POSTS if (e.get("caption") or "").strip()][0]
nocap_post = [e for e in MEDIA_POSTS if not (e.get("caption") or "").strip()][0]
first_feed = max(FEED, key=lambda e: (e["date"], e.get("time") or ""))


# 사진과 영상이 한 묶음에 섞인 기록 — 사진 칸에는 영상 링크를 붙이지 않는다
# (순수 영상 게시물은 그 영상 재생을 그대로 유지)
def _mix_shots(e):
    if not (e.get("videos") or []):
        return None
    th = tl(e)
    vids = [i for i in range(len(th)) if video_of_thumb(e, i)]
    photos = [i for i in range(len(th)) if video_of_thumb(e, i) is None]
    if not vids or not photos:
        return None
    return photos, vids


# 한 박스로 합친 기록(merged)은 카드마다 매체·원문이 따로 붙는 별도 규칙을 쓰므로 여기서는 뺀다
mix_posts = [e for e in ALL if _mix_shots(e)]   # 2026-12-12: 합친 박스도 사진·영상이 섞인 카드라 여기서 검사한다


def _has_video_link(e):
    for l in e.get("links") or []:
        if ".mp4" in str(l.get("url") or "") or "영상" in str(l.get("label") or ""):
            return True
    return False


mix_post = ([e for e in mix_posts if _has_video_link(e)] or mix_posts)[0]
MIX_PHOTO_I, MIX_VIDS = _mix_shots(mix_post)
MIX_VID_I = MIX_VIDS[0]
vid_post = [e for e in ALL if e["kind"] == "video" and len(tl(e)) == 1][0]
harness = harness.replace("MULTI_ID", json.dumps(multi["id"]))
harness = harness.replace("MIX_ID", json.dumps(mix_post["id"]))
harness = harness.replace("MIX_PHOTO_I", json.dumps(MIX_PHOTO_I))
harness = harness.replace("MIX_VID_I", json.dumps(MIX_VID_I))
harness = harness.replace("VID_ID", json.dumps(vid_post["id"]))
harness = harness.replace("BIG_ID", json.dumps(big["id"]))
harness = harness.replace("SINGLE_ID", json.dumps(single["id"]))
harness = harness.replace("NOCAP_ID", json.dumps(nocap_post["id"]))
harness = harness.replace("CAP_ID", json.dumps(cap_post["id"]))
harness = harness.replace("FIRST_ID", json.dumps(first_feed["id"]))
harness = harness.replace("HIDE_KEY", json.dumps("siwoo_hidden_v1"))
harness = harness.replace("HIDE_HEAD", json.dumps("시우 아카이브 삭제 요청:"))

HIDE = [e for e in FAN if e["id"] == "2026-11-22-fan-photobooth"][0]
HIDE_KEY = "siwoo_hidden_v1"
HIDE_HEAD = "시우 아카이브 삭제 요청:"
HIDE_ASSET = tl(HIDE)[0]
HIDE_COUNT = len(tl(HIDE))
harness = harness.replace("HIDE_PLAT", json.dumps(HIDE["platform"]))
harness = harness.replace("HIDE_ID", json.dumps(HIDE["id"]))
harness = harness.replace("HIDE_ASSET", json.dumps(HIDE_ASSET))
harness = harness.replace("HIDE_COUNT", json.dumps(HIDE_COUNT))

harness = harness.replace("BOL_IDS", json.dumps([e["id"] for e in ALL if e["platform"] == "bolppalmuk"]))
harness = harness.replace("BOL_LOOPS", json.dumps([v["loopSrc"] for e in ALL if e["platform"] == "bolppalmuk" for v in (e.get("videos") or [])]))
ctx = quickjs.Context()
pathlib.Path("/workspace/work/_harness_dump.js").write_text(harness, encoding="utf-8")
result = json.loads(ctx.eval(harness))

fails = []


def check(name, cond, extra=""):
    print(("  ✓ " if cond else "  ✗ ") + name + ((" — " + str(extra)) if extra != "" and not cond else ""))
    if not cond:
        fails.append(name)


print("[0] 데이터 분류")
check("기록 %d건 (말랑콩떡시우 짧은 영상 3편 + 도우인 공식 영상 10편 + STUDIO OAK 검사실의 제안 4박스 + 팬미팅 착장샷 20장 + 12-14 파리 패션위크 공식 영상 박스 2개)" % len(ALL), len(ALL) == 409, len(ALL))
check("platforms: press=기사 / fan=팬캠",
      PLABEL["press"] == "기사" and PLABEL["fan"] == "팬캠", (PLABEL["press"], PLABEL["fan"]))
check("platforms: inuff=inuffcompany / promo=행사 / live=라이브 / youtube=유튜브",
      PLABEL["inuff"] == "inuffcompany" and PLABEL["promo"] == "행사" and PLABEL["live"] == "라이브" and PLABEL["youtube"] == "유튜브",
      (PLABEL["inuff"], PLABEL["promo"], PLABEL.get("live"), PLABEL["youtube"]))
check("platforms에 official(공식·X) 없음",
      "official" not in PLABEL, list(PLABEL))
IG = plat_list(POSTS, "instagram")
XHS = plat_list(POSTS, "xiaohongshu")
INUFF = plat_list(POSTS, "inuff")
PROMO = plat_list(POSTS, "promo")
AMB = plat_list(POSTS, "ambassador")
LIVE = plat_list(POSTS, "live")
check("인스타는 시우 본인 계정만 (%d건)" % len(IG),
      all(not e.get("author") for e in IG) and len(IG) == 75, len(IG))
check("샤오홍슈는 시우 본인 계정만 (%d건 — 앰배서더에 잘못 있던 08-22 개인 글 1건 포함)" % len(XHS),
      all(not e.get("author") for e in XHS) and len(XHS) == 41, len(XHS))
WB = plat_list(POSTS, "weibo")
WB_MULTI = len([e for e in WB if len(tl(e)) > 1])   # 격자 칸에 장수 배지(igmulti)가 붙는 게시물
WB_FIRST = sorted(WB, key=lambda e: (e["date"], e.get("time") or "00:00"), reverse=True)[0]["id"]
check("웨이보는 시우 본인 계정만 (%d건)" % len(WB),
      all(not e.get("author") for e in WB) and len(WB) == 30, len(WB))
check("웨이보 사진 69장 + 영상 16편 = 썸네일 85장",
      sum(len(tl(e)) for e in WB) == 85 and
      len([e for e in WB if e["kind"] == "video"]) == 16 and
      sum(1 for e in WB if e["kind"] == "photo" and len(tl(e)) > 0) == 14,
      (sum(len(tl(e)) for e in WB), len([e for e in WB if e["kind"] == "video"])))
check("웨이보 영상 16편은 구글 드라이브 /preview 임베드",
      all(e.get("embed", "").startswith("https://drive.google.com/file/d/") and e["embed"].endswith("/preview")
          for e in WB if e["kind"] == "video"))
check("웨이보 기록마다 웨이보 원본 링크 + 드라이브 링크",
      all(any(l["label"].startswith("웨이보 원본") for l in e["links"]) and
          any("drive.google.com" in l["url"] for l in e["links"]) for e in WB))
check("웨이보 썸네일 = assets/{날짜}-weibo-...jpg (기록ID 추적 가능)",
      all(t.startswith("assets/") and "-weibo-" in t and e["id"].split("-weibo-")[1] in t
          for e in WB for t in tl(e)))
check("웨이보 캡션 = 원문 텍스트(한국어 요약 아님)",
      all(e.get("caption") for e in WB) and
      not any("원문 '" in (e.get("caption") or "") for e in WB))
check("웨이보 30건 모두 captionKo(한국어 번역)", len(KO_WEIBO) == 30, len(KO_WEIBO))
check("captionKo 는 한글이 들어간 다른 문장",
      all(re.search(r"[가-힣]", e["captionKo"]) and e["captionKo"].strip() != e["caption"].strip()
          for e in KO_WEIBO))
check("captionKo 에 중국어 원문 요약 문구 없음",
      not any("원문 '" in e["captionKo"] for e in KO_WEIBO))
check("웨이보 태그 1개씩", all(len(e.get("tags") or []) == 1 for e in WB))
check("inuffcompany에 소속사 글만 (%d건 — 시리즈별 1박스로 합친 뒤 · OFFICE CRUSH 공식물은 전용 탭)" % len(INUFF),
      len(INUFF) == 30 and all(e.get("author") for e in INUFF), len(INUFF))
check("inuffcompany에 인턴 계정(Siwoo_goodluck) 기록 없음 — 화보집 QR 도슨트 7편은 홍보(두두두)로 옮김",
      not any("Siwoo_goodluck" in (e.get("handle") or "") for e in INUFF))
check("inuffcompany에 사진전·쇼룸 기록이 남아 있음 (화보집·사진전 1박스 + 일정 릴스, 팬미팅·잡지로 옮긴 것만 빠짐)",
      any(e["id"] == "2026-12-05-inuff-rebirth" for e in INUFF) and
      any(e["id"] == "2026-11-25-inuff-reel-dgkkg3tsowc" for e in INUFF) and
      any(e["author"] == "이너프컴퍼니" and "Behind Film" not in e["title"] for e in INUFF))
check("홍보는 다른 계정 게시물만 (%d건 — 사진전 1박스로 합친 뒤 · 인사일런스 공지는 앰배서더에서 행사로 · 파리 패션위크 박스 3개(10.02 랑방·10.04 발렌티노·09.30 출국) · 광저우 귀국길은 통합 박스 안)" % len(PROMO),
      len(PROMO) == 13 and all(e.get("author") for e in PROMO), len(PROMO))
QR = [e for e in PROMO if e["id"] == "2026-12-03-promo-rebirth-exhibition"]
QR_TITLES = [t for t in (QR[0]["thumbTitles"] if QR else []) if t.startswith("화보집 QR 도슨트")]
QR_MEDIA = [m for t, m in zip(QR[0]["thumbTitles"], QR[0]["thumbMedia"]) if t.startswith("화보집 QR 도슨트")] if QR else []
check("홍보에 화보집 QR 도슨트는 사진전 1박스 안에 카드 7장 (인턴 계정 · 두두두 사진전 태그)",
      len(QR) == 1 and len(QR_TITLES) == 7 and len(QR[0].get("videos") or []) == 32 and
      "Siwoo_goodluck" in QR[0]["handle"] and "두두두 사진전" in QR[0]["tags"] and
      all("Siwoo_goodluck" in m for m in QR_MEDIA) and
      all(g for g in QR[0].get("shotLinks") or []), QR and QR[0].get("handle"))
check("홍보에 MLB 차이나(MLB品牌) 기록은 없음 — 앰배서더 [MLB Korea]/[MLB China] 박스로 (시우 본인 샤오홍슈 탭 41)",
      len([e for e in PROMO if e.get("author") == "MLB品牌"]) == 0 and len(XHS) == 41 and
      len([e for e in AMB if e.get("brand") == "MLB Korea"]) == 2 and
      len([e for e in AMB if e.get("brand") == "MLB China"]) == 3,
      [e.get("brand") for e in AMB if str(e.get("brand", "")).startswith("MLB")])
check("홍보에는 매거진·두두두가 남아 있고 브랜드 광고는 없음 (두두두 서울 2건 · SnackPaper 는 앰배서더로)",
      len([e for e in PROMO if e["author"] == "두두두 서울"]) == 2 and
      not any(e["author"] in ("OKSY", "Bio-E", "DPDP", "SnackPaper") for e in PROMO) and
      not any("brand" in e for e in PROMO))
def all_yt_ids(e):
    out = []
    for l in e.get("links") or []:
        for i in yt_ids({"links": [l]}):
            if i not in out:
                out.append(i)
    for g in e.get("shotLinks") or []:
        for i in yt_ids({"links": g}):
            if i not in out:
                out.append(i)
    return out


YTP = [i for e in PROMO for i in all_yt_ids(e)]
check("홍보에 유튜브 매체 영상이 합친 박스 안에 그대로 (카드 원문 링크까지 · 13편)",
      len(YTP) == len(set(YTP)) == 13, YTP)
ST29 = [st for st in RST if st["name"] == "MLB China 2.0 광고"][0]
ST29_IDS = {e["id"] for e in route_rows(ST29)}
check("타임라인 MLB China 2.0 정거장에 MLB 차이나 박스가 그대로 연결 (12-08 MLB品牌 카드 포함)",
      "2026-12-08-mlb-china-ambassador-photo-1" in ST29_IDS and
      any(t.startswith("[MLB China]") and "MLB品牌" in (e.get("thumbMedia") or [])
          for e in route_rows(ST29) for t in [e.get("title") or ""]),
      sorted(ST29_IDS)[:4])
ST34 = [st for st in RST if st["name"] == "두두두 서울 사진전 & 쇼룸"][0]
ST34_IDS = {e["id"] for e in route_rows(ST34)}
check("타임라인 두두두 사진전 정거장에 사진전 1박스(미디어데이·개막·QR 도슨트)가 남아 있음",
      "2026-12-03-promo-rebirth-exhibition" in ST34_IDS, sorted(ST34_IDS)[:4])
check("타임라인 두두두 사진전 정거장에 사진전 박스가 예약·쇼룸 기록과 함께 있음",
      {"2026-12-03-promo-rebirth-exhibition", "2026-11-16-exhibition-reservation"} <= ST34_IDS)
ST36 = [st for st in RST if st["name"] == "MLB China 광저우 팬미팅"][0]
ST36_GROUPS = media_groups(route_rows(ST36))
check("광저우 팬미팅 정거장은 '팬캠'(영상 15편 — 12-13 귀국길 2편 포함) · '팬 사진'(사진 8장) 두 줄 — 카드 많은 순",
      [g["name"] for g in ST36_GROUPS] == ["팬캠", "팬 사진"] and
      ST36_GROUPS[0]["videos"] == 15 and ST36_GROUPS[1]["photos"] == 8,
      [(g["name"], g["photos"], g["videos"]) for g in ST36_GROUPS])
GW = [e for e in ALL if e["id"] == "2026-12-11-guangzhou-fansign"]
check("광저우 출국·도착·12-12 현장·하이바이·12-13 토끼귀·귀국길 18건은 행사 탭 한 박스 (통합 기록 1건 · 카드 23장)",
      len(GW) == 1 and GW[0]["platform"] == "promo" and GW[0].get("merged") is True and
      len(tl(GW[0])) == 23 and not any(e["id"].startswith("2026-12-11-xhs-") for e in ALL)
      and not any(e["id"] == "2026-12-13-xhs-6b1e0328" for e in ALL),
      len(GW))
check("통합 박스 기간 = 12.11~13 (dateFrom·dateTo · 스무 날짜 12-11)",
      GW[0]["date"] == "2026-12-11" and GW[0].get("dateFrom") == "2026-12-11" and
      GW[0].get("dateTo") == "2026-12-13",
      (GW[0]["date"], GW[0].get("dateFrom"), GW[0].get("dateTo")))
check("통합 박스 글쓴이 = 팬 사진 · 팬캠 / 카드마다 매체 이름 (팬 사진 5 · 팬캠 13 + 꽃 사진 1 + 12-13 사진 2 + 귀국길 영상 2)",
      GW[0].get("author") == "팬 사진 · 팬캠" and
      GW[0]["thumbMedia"] == ["팬 사진"] * 5 + ["팬캠"] * 13 + ["팬 사진"] * 3 + ["팬캠"] * 2,
      GW[0].get("thumbMedia"))
check("통합 박스 카드마다 제목·원문 링크 (12-11 9장·12-12 10장·12-13 4장, 도착 카드는 Drive 없이 원문만)",
      len(GW[0]["thumbTitles"]) == 23 and len(GW[0]["shotLinks"]) == 23 and
      all(g and g[0]["url"].startswith("https://www.rednote.com/discovery/item/6b1b")
          for g in GW[0]["shotLinks"][:9]) and
      all(g[0]["url"].startswith("https://www.rednote.com/discovery/item/6b1d")
          for g in GW[0]["shotLinks"][9:21]) and
      GW[0]["shotLinks"][21][0]["url"] == "https://www.rednote.com/discovery/item/6b1e0328000000001203ef33" and
      "1KjZ4VlHL7l779B5wtLlell6xCYxZ-Gnp" in json.dumps(GW[0]["shotLinks"][21]) and
      "1O2mzH24TFP05d3GfAS52zdv5VsFA7w1R" in json.dumps(GW[0]["shotLinks"][22]) and
      [l["url"] for l in GW[0]["shotLinks"][8]] ==
      ["https://www.rednote.com/discovery/item/6b1bdc3c000000000401dc2f",
       "http://xhslink.com/o/7l2mGMAOmlZ"] and
      sum(1 for l in GW[0]["shotLinks"][8] if "drive.google.com" in l["url"]) == 0,
      GW[0]["shotLinks"][8])
check("통합 박스 영상 15편 — 카드 6~18과 끝 2칸(귀국길)에 붙고, 도착 영상만 임베드 없이 커버만",
      [v["thumb"] for v in GW[0]["videos"]] == tl(GW[0])[5:18] + tl(GW[0])[21:23] and
      all(v.get("dur") for v in GW[0]["videos"]) and
      len([v for v in GW[0]["videos"] if v.get("embed")]) == 14 and
      not GW[0]["videos"][3].get("embed") and not GW[0]["videos"][3].get("videoUrl"),
      [(v["thumb"], bool(v.get("embed"))) for v in GW[0]["videos"]])
check("통합 박스는 12-11 달력 라벨을 늘리지 않음 (noCal) ",
      GW[0].get("noCal") is True and
      [s["calLabel"] for s in DATA["schedule"] if s["date"] == "2026-12-11"] == ["광저우출국"])
check("12-13 토끼귀·꽃받침 사진 2장이 카드 20·21로 붙고 800px 썸네일·원문 링크를 가짐",
      tl(GW[0])[19:21] == ["assets/2026-12-13-xhs-6b1d8d3c-01.jpg",
                           "assets/2026-12-13-xhs-6b1d8d3c-02.jpg"] and
      GW[0]["thumbDates"][19:21] == ["2026-12-13", "2026-12-13"] and
      GW[0]["thumbMedia"][19:21] == ["팬 사진", "팬 사진"] and
      all("토끼귀" in t or "꽃받침" in t for t in GW[0]["thumbTitles"][19:21]) and
      all("哈哈哈拖鞋女士" in t for t in GW[0]["thumbTitles"][19:21]) and
      [g[0]["url"] for g in GW[0]["shotLinks"][19:21]] ==
      ["https://www.rednote.com/discovery/item/6b1d8d3c000000000d03b3ac"] * 2 and
      not any("drive.google.com" in l["url"] for g in GW[0]["shotLinks"][19:21] for l in g),
      (tl(GW[0])[19:21], GW[0]["thumbTitles"][19:21]))
check("12-13 귀국길 영상 2편이 박스 끝 카드 22·23으로 붙고 앱 안에서 재생 (Drive 임베드)",
      tl(GW[0])[21:] == ["assets/2026-12-13-xhs-6b1e0328.jpg",
                         "assets/2026-12-13-guangzhou-airport-fancam-2.jpg"] and
      GW[0]["thumbDates"][21:] == ["2026-12-13", "2026-12-13"] and
      GW[0]["thumbMedia"][21:] == ["팬캠", "팬캠"] and
      all("귀국길" in t for t in GW[0]["thumbTitles"][21:]) and
      all(v.get("embed", "").endswith("/preview") for v in GW[0]["videos"][-2:]) and
      [v["name"] for v in GW[0]["videos"][-2:]] ==
      ["2026-12-13-xhs-6b1e0328.mp4", "2026-12-13-guangzhou-airport-fancam-2.mp4"] and
      all(asset_ok(t) for t in tl(GW[0])[21:]),
      (tl(GW[0])[21:], GW[0]["thumbTitles"][21:]))
check("12-13 사진 카드는 영상 칸에 들어가지 않음 (영상 15편 · 사진 카드 20·21은 영상 아님)",
      len(GW[0]["videos"]) == 15 and
      "assets/2026-12-13-xhs-6b1d8d3c-01.jpg" not in [v["thumb"] for v in GW[0]["videos"]] and
      "assets/2026-12-13-xhs-6b1d8d3c-02.jpg" not in [v["thumb"] for v in GW[0]["videos"]])
COSMO = [st for st in RST if st["name"] == "코스모폴리탄 맨 9월호"][0]
COSMO_ROWS = route_rows(COSMO)
COSMO_GROUPS = media_groups(COSMO_ROWS)
COSMO_IDS = {e["id"] for e in COSMO_ROWS}
check("타임라인 15번 정거장 = 코스모폴리탄 맨 9월호 (SISLEY·DPDP 사이)",
      COSMO["n"] == 15 and COSMO["date"] == "2026-09-15" and COSMO["type"] == "화보" and
      COSMO["item"] == "잡지 화보" and COSMO["sub"] == "첫 국내 매거진 화보 · 2026.09" and
      COSMO["thumb"] == "assets/2026-09-15-inuff-01.jpg",
      (COSMO["n"], COSMO["date"], COSMO["type"], COSMO["item"], COSMO.get("thumb")))
check("코스모폴리탄 정거장 = 비하인드 사진 16장(이너프) + 매거진 박스(화보 3장·필름) + 유튜브 (3건)",
      COSMO_IDS == {"2026-09-15-inuff-photos", "2026-09-15-mag-cosmopolitan",
                    "2026-09-15-youtube-uPcL7DGh9Eg"} and
      sum(g["photos"] for g in COSMO_GROUPS) == 19 and
      sum(g["videos"] for g in COSMO_GROUPS) == 2,
      (sorted(COSMO_IDS), sum(g["photos"] for g in COSMO_GROUPS),
       sum(g["videos"] for g in COSMO_GROUPS)))
check("코스모폴리탄 정거장에 발렌티노 베이징·소장 영상이 섞이지 않음",
      not ({"2026-11-23-valentino-beijing", "2026-11-25-own-videos"} & COSMO_IDS),
      sorted(COSMO_IDS))
check("타임라인 안내문 정거장 수 = 실제 정거장 수 (%d)" % len(RST),
      ("%d개 정거장" % len(RST)) in (ROUTE.get("note") or ""), ROUTE.get("note"))
check("코스모폴리탄 인터뷰 호수 = 2026년 9월호",
      [it["issue"] for it in (DATA.get("interviews") or [])
       if it["id"] == "iv-2026-09-11-cosmopolitan"] == ["2026년 9월호 · 코스모폴리탄 맨"],
      [it["issue"] for it in (DATA.get("interviews") or [])
       if it["id"] == "iv-2026-09-11-cosmopolitan"])
GW_BOX = [e for e in ALL if e["id"] == "2026-12-11-guangzhou-fansign"][0]
ARR_I = tl(GW_BOX).index("assets/2026-12-11-xhs-6b1bdc3c.jpg")   # 도착 영상 = 9번째 카드
ARR = GW_BOX
check("도착 영상은 Drive 백업을 두지 않고 샤오홍슈 원문만 (링크·임베드 비움)",
      [l["url"] for l in ARR["shotLinks"][ARR_I]] == ["https://www.rednote.com/discovery/item/6b1bdc3c000000000401dc2f",
                                           "http://xhslink.com/o/7l2mGMAOmlZ"] and
      not ARR["videos"][3].get("embed") and not ARR["videos"][3].get("videoUrl") and
      ARR["videos"][3].get("thumb") == ARR["thumbs"][ARR_I] and
      "1nX--MW77JE57BhepJal0f2igEz76xO4R" not in json.dumps(ARR, ensure_ascii=False),
      ARR["shotLinks"][ARR_I])
check("도착 영상 카드는 커버와 함께 영상 칸으로 남는다 (재생 표시용)",
      video_of_thumb(ARR, ARR_I) is not None and any(l.get("url") for l in ARR["shotLinks"][ARR_I]),
      ARR["thumbs"][ARR_I])
YT = plat_list(POSTS, "youtube")

def yt_id(e):
    return re.search(r"-youtube-(.+)$", e["id"]).group(1)

OAK = [e for e in YT if e.get("author") == "STUDIO OAK"]
OAK_IDS = {e["id"] for e in OAK}
YT_SINGLE = [e for e in YT if re.search(r"-youtube-(.+)$", e["id"])]
OAK_BOXES = {"2026-06-19-oak-greeting": ("STUDIO OAK · 인사·대본리딩", 4),
             "2026-06-30-oak-commentary": ("STUDIO OAK · 코멘터리", 5),
             "2026-06-27-oak-behind": ("STUDIO OAK · 비하인드", 5),
             "2026-06-28-oak-content": ("STUDIO OAK · 채널 콘텐츠", 5)}

check("유튜브 %d건 — 이너프컴퍼니 공식 채널 25(롱폼 19 · 쇼츠 6) + STUDIO OAK 검사실의 제안 4박스" % len(YT),
      len(YT) == 29 and len(YT_SINGLE) == 25 and len(OAK) == 4 and
      all(e.get("author") == "이너프컴퍼니" for e in YT_SINGLE) and
      len([e for e in YT_SINGLE if "(쇼츠 " in e["title"]]) == 6, len(YT))
check("이너프컴퍼니 유튜브마다 썸네일 assets/youtube/{영상ID}.jpg+유튜브 임베드",
      all(tl(e) == ["assets/youtube/%s.jpg" % yt_id(e)] and
          e.get("embed") == "https://www.youtube.com/embed/" + yt_id(e)
          for e in YT_SINGLE), [e["id"] for e in YT_SINGLE][:1])
check("STUDIO OAK 4박스 = 인사·대본리딩 4 · 코멘터리 5 · 비하인드 5 · 채널 콘텐츠 5 (19장, 쇼츠 제외)",
      len(OAK) == 4 and
      {e["id"]: (e["thumbMedia"][0], len(tl(e))) for e in OAK} == OAK_BOXES and
      sum(len(tl(e)) for e in OAK) == 19,
      {e["id"]: len(tl(e)) for e in OAK})
check("OAK 카드마다 assets/youtube/{영상ID}.jpg 썸네일 + 같은 영상의 유튜브 원문 링크",
      all(re.match(r"assets/youtube/[\w-]{6,}\.jpg$", src) and
          any(re.search(r"/([\w-]{6,})\.jpg$", src).group(1) in l["url"] for l in e["shotLinks"][i]) and
          (video_of_thumb(e, i) or {}).get("name") == re.search(r"/([\w-]{6,})\.jpg$", src).group(1)
          for e in OAK for i, src in enumerate(tl(e))),
      [e["id"] for e in OAK if not all(re.match(r"assets/youtube/", s) for s in tl(e))])
check("OAK 카드마다 제목·촬영일·설명·원문 링크가 있고 날짜는 06-19~07-31",
      all(len(e["thumbTitles"]) == len(e["thumbDates"]) == len(e["thumbNotes"]) ==
          len(e["shotLinks"]) == len(tl(e)) and
          all("유튜브" in l["label"] and "youtube.com/" in l["url"] for g in e["shotLinks"] for l in g)
          for e in OAK) and
      min(e["dateFrom"] for e in OAK) == "2026-06-19" and max(e["date"] for e in OAK) == "2026-07-31",
      [(e["id"], e["dateFrom"], e["date"]) for e in OAK])
check("OAK 4박스는 타임라인 1번(검사실의 제안) 정거장에만 붙음",
      sorted({st["n"] for st in RST for e in route_rows(st) if e["id"] in OAK_IDS}) == [1],
      sorted({st["n"] for st in RST for e in route_rows(st) if e["id"] in OAK_IDS}))
OAK_ST = [st for st in RST if st["n"] == 1][0]
OAK_SECT = {g["name"]: g["cards"] for g in media_groups(route_rows(OAK_ST)) if g["name"].startswith("STUDIO OAK")}
check("1번 정거장 매체 섹션에 STUDIO OAK 4줄 (4·5·5·5장)",
      OAK_SECT == {"STUDIO OAK · 인사·대본리딩": 4, "STUDIO OAK · 코멘터리": 5,
                   "STUDIO OAK · 비하인드": 5, "STUDIO OAK · 채널 콘텐츠": 5}, OAK_SECT)
check("라이브 16건 (인스타그램 라이브 14 · 웨이디안 라이브방송 2) — 10-08 SEROVA 라이브는 앰배서더 SEROVA 박스로 옮김",
      len(LIVE) == 16 and
      len([e for e in LIVE if e["id"].endswith("-weidian-live")]) == 2 and
      len([e for e in LIVE if "-live-" in e["id"] and e["id"] != "2026-11-29-instagram-live"]) == 13,
      len(LIVE))
IGLIVE = [e for e in LIVE if e["id"] == "2026-11-29-instagram-live" or "-live-" in e["id"]]
check("인스타그램 라이브 14건 모두 유튜브 @yomizzing 원본으로 연결",
      len(IGLIVE) == 14 and
      all(e.get("kind") == "video" and
          "youtube.com/watch?v=" in (e.get("sourceUrl") or "") and
          len(tl(e)) == 1 and tl(e)[0] == e.get("thumb") and
          any("@yomizzing" in l["label"] and "youtube.com/watch?v=" in l["url"] for l in e["links"])
          for e in IGLIVE),
      [e["id"] for e in IGLIVE][:2])
EMBED_OK = {"O0aoNinliP4", "-DzNcDdkZ-E", "qHdremNwxA8", "i0ZoPpu55Mo", "U2TupnjK8d4"}
IGLIVE_BY_VID = {("O0aoNinliP4" if e["id"] == "2026-11-29-instagram-live" else e["id"].split("-live-", 1)[1]): e
                 for e in IGLIVE}
check("임베드 되는 5건은 페이지 안에서 재생 (assets/youtube + embed)",
      all(v in IGLIVE_BY_VID and
          IGLIVE_BY_VID[v].get("embed") == "https://www.youtube.com/embed/" + v and
          tl(IGLIVE_BY_VID[v]) == ["assets/youtube/%s.jpg" % v] for v in EMBED_OK),
      EMBED_OK)
check("외부 재생이 막힌 9건은 임베드 없이 유튜브에서 보기 (videos 스텁 · 재생 표시만)",
      len([e for e in IGLIVE if not e.get("embed")]) == 9 and
      all(not e.get("videoUrl") and len(e.get("videos") or []) == 1 and
          e["videos"][0].get("thumb") == e["thumb"] and not e["videos"][0].get("embed") and
          not e["videos"][0].get("videoUrl")
          for e in IGLIVE if not e.get("embed")))
check("팬캠 53건 (MLB 명동 행사 3건을 1박스로 합친 뒤)",
      len(FAN) == 53, len(FAN))
check("팬캠에 팬사인회 영상은 없음 — 팬미팅 탭으로 옮김",
      not any(e["id"] == "2026-12-05-xhs-6b13b1b4" for e in FAN))
check("기사 22건 (매거진·팬미팅 보도는 각 탭으로 옮김)", len(PRESS) == 22, len(PRESS))
check("전체보기 대상 = 기사·팬캠·포카·feed:false 빼고 사진·영상 있는 게시물",
      len(FEED) == len([e for e in POSTS if e["platform"] not in ("press", "fan", "poca")
                        and e.get("feed") is not False and tl(e)]), len(FEED))
check("전체보기에 기사·팬캠 없음",
      not any(e["platform"] in ("press", "fan") for e in FEED))
check("전체보기에 매체·팬 저장분에서 옮긴 feed:false 기록 없음",
      not any(e.get("feed") is False for e in FEED))

print()
print("[0b] 잡지·팬미팅 탭 분류")
MAG = plat_list(POSTS, "magazine")
FM = plat_list(POSTS, "fanmeeting")
OC = plat_list(POSTS, "officecrush")
check("platforms: magazine=잡지(📖) / fanmeeting=팬미팅(🎤)",
      PLABEL.get("magazine") == "잡지" and PLABEL.get("fanmeeting") == "팬미팅",
      (PLABEL.get("magazine"), PLABEL.get("fanmeeting")))
check("platforms 순서: 유튜브 → 잡지 → 팬미팅 → 포카 → 팬캠 → 말랑콩떡시우 → 기사 → 구매품",
      [p["id"] for p in DATA["platforms"]] == CATS[1:] + ["goods"],
      [p["id"] for p in DATA["platforms"]])
check("잡지 %d건 (같은 잡지·호수끼리 1박스로 합친 뒤)" % len(MAG), len(MAG) == 11, len(MAG))
check("팬미팅 %d건 (팬사인회 4건·애플우드 2건을 각 1박스로 합친 뒤)" % len(FM),
      len(FM) == 31, len(FM))
check("잡지 = 매거진 커버·화보·인터뷰·Behind Film",
      all(e.get("author") for e in MAG) and
      any("ELLEMEN" in e["title"] or "ELLEMEN" in (e.get("author") or "") for e in MAG) and
      any("하퍼스바자" in e["title"] or "BAZAAR" in e["title"] for e in MAG) and
      any("SnackPaper" in e["title"] for e in MAG) and
      any("LOADING" in e["title"] for e in MAG) and
      any("FIGARO" in e["title"] for e in MAG) and
      any("KINO" in e["title"] for e in MAG) and
      any("PowerCircle" in e["title"] for e in MAG) and
      any("IngredIents" in e["title"] or "IngredIENTS" in e["title"] for e in MAG),
      sorted(e["title"][:24] for e in MAG))
check("잡지에 전시 현장 취재(매거진 릴스)·브랜드 화보는 없음",
      not any(e["id"].startswith("2026-12-0") for e in MAG) and
      not any(e.get("tags") == ["OKSY"] or e.get("tags") == ["KIMTRUE且初"] for e in MAG))
check("팬미팅 = 마카오·방콕·호찌민·홍콩 팬미팅 + OFFICE CRUSH 일정 카드 + 팬사인회",
      any("MACAU" in e["title"] for e in FM) and
      any("BANGKOK" in e["title"] for e in FM) and
      any("HO CHI MINH" in e["title"] for e in FM) and
      any("HONGKONG" in e["title"] for e in FM) and
      any("OFFICE CRUSH" in e["title"] for e in FM) and
      any("팬사인회" in e["title"] or e.get("bundleTitle") == "화보집 발매 기념 팬사인회" for e in FM))
check("팬미팅에 두두두 사진전·쇼룸 기록은 없음 (전시는 기존 탭 그대로)",
      not any("사진전" in e["title"] and "팬사인회" not in e["title"] for e in FM) and
      not any("쇼룸" in e["title"] for e in FM))
check("팬미팅에 OFFICE CRUSH 공식 일정 카드 — X 중복 카드는 없음",
      any(e["id"] == "2026-12-01-officecrush-schedule" for e in FM) and
      not any(e["id"] == "2026-11-30-officecrush-comingsoon" for e in FM))
OC_TOUR = [e for e in OC if e["id"] == "2026-12-10-officecrush-tour"]
check("OFFICE CRUSH 탭 = 투어 1박스 (릴스 2편은 카드 2장 + 영상 2편으로 남음)",
      len(OC_TOUR) == 1 and len(OC_TOUR[0].get("videos") or []) == 2 and
      any("티저 릴스 · 인턴슈" in t for t in OC_TOUR[0]["thumbTitles"]) and
      any("티저 릴스 · 대표슈" in t for t in OC_TOUR[0]["thumbTitles"]))
check("팬미팅에 OFFICE CRUSH 전용 계정 게시물은 없음 (전용 계정 탭으로 분리)",
      len([e for e in FM if "officecrush_psw" in (e.get("handle") or "")]) == 0)
check("OFFICE CRUSH 탭 = 전용 계정 게시물 8건이 1박스 (카드 9장 · 영상 2편)",
      len(OC) == 1 and len(tl(OC[0])) == 9 and len(OC[0].get("videos") or []) == 2 and
      len(OC[0]["thumbTitles"]) == 9 and
      all("officecrush_psw" in (e.get("handle") or "") for e in OC), len(OC))
OC_WANT = ["홍콩 팬미팅 포스터 · 인턴", "홍콩 팬미팅 포스터 · CEO",
           "마카오 팬미팅 포스터 · 인턴", "마카오 팬미팅 포스터 · CEO",
           "추가 도시 칭다오", "아시아 투어 메인 포스터",
           "아시아 투어 티저 릴스 · 인턴슈", "아시아 투어 티저 릴스 · 대표슈"]
check("OFFICE CRUSH 1박스 안에 11-30 티저·포스터 + 12-05·12-08 홍콩·마카오 포스터(CEO·인턴) + 12-10 칭다오가 카드로",
      len(OC) == 1 and all(any(w in t for t in OC[0]["thumbTitles"]) for w in OC_WANT) and
      all(g and g[0]["url"].startswith("https://www.instagram.com/") for g in OC[0]["shotLinks"]),
      [t[:22] for t in (OC[0]["thumbTitles"] if OC else [])])
check("OFFICE CRUSH 탭 이미지 = 포스터 5장 + 칭다오 2장 + 릴스 커버 2장",
      sum(len(tl(e)) for e in OC) == 9, sum(len(tl(e)) for e in OC))
check("시우 본인 계정 탭 (인스타 75 · 샤오홍슈 41 · 웨이보 30)",
      len(IG) == 75 and len(XHS) == 41 and len(WB) == 30 and
      not any(e["platform"] in ("instagram", "xiaohongshu", "weibo") for e in MAG + FM))
check("매체·팬 저장분에서 옮긴 기록은 feed:false (전체보기 제외)",
      all(e.get("feed") is False for e in MAG + FM if e["id"] in FEED_HIDDEN_IDS))


def is_video_shot(e, i):
    """앱의 isVideoShot 과 같은 규칙 — 썸네일이 영상 포스터이거나, 영상뿐인 글의 한 장짜리 스틸."""
    if video_of_thumb(e, i):
        return True
    if not (e.get("kind") == "video" or (e.get("videos") or []) or e.get("videoUrl")):
        return False
    return len(tl(e)) <= 1


def box_order(rows, field, sort):
    """앱의 boxGroups 와 같은 규칙 — 박스 이름 목록(미분류는 늘 맨 끝)."""
    groups = {}
    for e in rows:
        name = (e.get(field) or "").strip() or "미분류 (확인 필요)"
        g = groups.setdefault(name, {"name": name, "undecided": not (e.get(field) or "").strip(),
                                     "min": (e.get("dateFrom") or e["date"]),
                                     "max": (e.get("dateTo") or e["date"]), "photos": 0, "videos": 0, "nil": 0})
        # 여러 게시물을 한 박스로 합친 기록은 dateFrom·dateTo 로 원래 기간을 적는다 (앱의 boxGroups 와 같음)
        g["min"] = min(g["min"], e.get("dateFrom") or e["date"])
        g["max"] = max(g["max"], e.get("dateTo") or e["date"])
        t = tl(e)
        if not t:
            g["nil"] += 1
            continue
        for i in range(len(t)):
            if is_video_shot(e, i):
                g["videos"] += 1
            else:
                g["photos"] += 1
    out = sorted(groups.values(), key=lambda g: (
        g["undecided"],
        (-(int(g["max"].replace("-", ""))) if sort == "desc" else int(g["min"].replace("-", ""))),
        g["name"]))
    return out


def box_stat(rows, field, sort="desc"):
    g = box_order(rows, field, sort)
    return {"boxes": len(g), "photos": sum(x["photos"] for x in g),
            "videos": sum(x["videos"] for x in g), "nil": sum(x["nil"] for x in g),
            "undecided": sum(1 for x in g if x["undecided"]),
            "names": [x["name"] for x in g]}



def box_info_expect(rows, field, word, sort="desc"):
    """앱의 boxInfoHTML 과 같은 문자열."""
    st = box_stat(rows, field, sort)
    bits = []
    if st["photos"]:
        bits.append("사진 <b>%s</b>장" % format(st["photos"], ","))
    if st["videos"]:
        bits.append("영상 <b>%s</b>편" % format(st["videos"], ","))
    if not bits:
        bits.append("사진 <b>0</b>장")
    s = "<b>%d</b>%s · %s" % (st["boxes"], word, " · ".join(bits))
    if st["undecided"]:
        s += " · 미분류 <b>%d</b>박스" % st["undecided"]
    return s


print()
print("[0c] 📚 잡지 · ✨ 앰배서더 박스 분류 (2026-12-11)")
AMB = plat_list(POSTS, "ambassador")
MAGS = sorted({(e.get("magazine") or "").strip() or "미분류 (확인 필요)" for e in MAG})
AMB_BRANDS = sorted({e.get("brand") for e in AMB})
MAG_ST = box_stat(MAG, "magazine", "desc")
MAG_ST_ASC = box_stat(MAG, "magazine", "asc")
AMB_ST = box_stat(AMB, "brand", "desc")
AMB_ST_ASC = box_stat(AMB, "brand", "asc")
check("platforms: ambassador=앰배서더(✨)", PLABEL.get("ambassador") == "앰배서더" and
      [p for p in DATA["platforms"] if p["id"] == "ambassador"][0].get("emoji") == "✨",
      PLABEL.get("ambassador"))
check("잡지 20건 모두 magazine(잡지명) 필드 — 못 정한 1건은 빈 문자열",
      all(isinstance(e.get("magazine"), str) for e in MAG) and
      len([e for e in MAG if not e["magazine"].strip()]) == 1,
      {e["id"]: e.get("magazine") for e in MAG if not (e.get("magazine") or "").strip()})
check("잡지 박스 %d종 = %r" % (len(MAGS), MAGS),
      len(MAGS) == MAG_ST["boxes"] and
      {"ELLEMEN 新青年", "하퍼스 바자 맨", "마리끌레르 코리아", "코스모폴리탄", "마담 피가로", "LOADING",
       "KINO Magazine", "SnackPaper", "PowerCircles", "IngredIENTS", "미분류 (확인 필요)"} == set(MAGS),
      MAGS)
check("잡지 박스 안 낱장 = 사진 %d장 · 영상 %d편 · 링크 %d건 (숨기지 않고 전부)" % (MAG_ST["photos"], MAG_ST["videos"], MAG_ST["nil"]),
      MAG_ST["photos"] + MAG_ST["videos"] + MAG_ST["nil"] == sum(len(tl(e)) or 1 for e in MAG),
      MAG_ST)
check("잡지 박스 순서 = 최신순 · 미분류 맨 끝",
      result["magDescNames"] == MAG_ST["names"] and MAG_ST["names"][-1] == "미분류 (확인 필요)",
      (result["magDescNames"], MAG_ST["names"]))
check("잡지 정렬 토글 오래된순으로 누르면 순서가 뒤집힘 (미분류는 그대로 끝)",
      result["magAscNames"] == MAG_ST_ASC["names"] and result["magAscNames"] != result["magDescNames"] and
      result["magAscNames"][-1] == "미분류 (확인 필요)",
      (result["magAscNames"], MAG_ST_ASC["names"]))
check("잡지 이름표 %d줄 · 낱장 수·정렬 토글 = 화면" % MAG_ST["boxes"],
      result["magBoxes"] == MAG_ST["boxes"] and
      result["magShotButtons"] == result["magShots"] == MAG_ST["photos"] + MAG_ST["videos"] and
      result["magTiles"] == MAG_ST["photos"] + MAG_ST["videos"] + MAG_ST["nil"] and
      result["magSortBtns"] == 2 and
      result["magSortDesc"] is True and result["magAscPressed"] is True and result["magDescPressed"] is True,
      (result["magBoxes"], result["magTiles"], result["magShots"], result["magShotButtons"]))
MAG_MULTI = len([e for e in MAG if 1 < len(tl(e)) <= 3])
MAG_WIDE = len([e for e in MAG if len(tl(e)) > 3])
MAG_NIL = len([e for e in MAG if not tl(e)])
check("잡지 = 게시물마다 1열 풀폭 박스 %d개 (2열 좁은 카드 아님 · 사진 없는 기록 %d개는 '사진 없음' 카드)" % (len(MAG), MAG_NIL),
      result["magCards"] == len(MAG) and
      result["magNilTiles"] == MAG_NIL and len(result["magTitles"]) == len(MAG) and
      result["magRails"] == len(MAG) - MAG_NIL,
      (result["magCards"], result["magNilTiles"], result["magRails"], len(result["magTitles"])))
check("사진이 3장을 넘는 게시물 %d개만 '옆으로 →' 안내 (그 이하는 안내 없이 한눈에)" % MAG_WIDE,
      result["magSlidetext"] == MAG_WIDE, (result["magSlidetext"], MAG_WIDE))
check("잡지 박스 제목 = '날짜 · 제목' (끝의 '(사진 N장)' 꼬리는 뺌)",
      len(result["magTitles"]) == len(MAG) and
      all(re.match(r"^\d{2}\.\d{2} \S", t) and not re.search(r"\(사진\s*\d+\s*장", t) for t in result["magTitles"]),
      result["magTitles"][:3])
MAG_FIRST_BOX_IDS = {e["id"] for e in MAG
                     if ((e.get("magazine") or "").strip() or "미분류 (확인 필요)") == MAG_ST["names"][0]}
check("카드 제목을 누르면 그 게시물 상세 (data-post = 첫 박스의 카드)",
      result["magFirstCardPost"] in MAG_FIRST_BOX_IDS, (result["magFirstCardPost"], sorted(MAG_FIRST_BOX_IDS)[:2]))
check("타일의 1/9 같은 분수 번호 없음 · 1열 박스 뼈대(rmsect/rmrail/rmcard) 그대로",
      "boxnum" not in result["magHtml"] and "boxnum" not in HTML and
      ".pboxname{" in HTML and ".rmsect{" in HTML and ".rmrail{" in HTML and
      ".mboxposts{display:flex;flex-direction:column" in HTML and
      "grid-template-columns:repeat(2,minmax(0,1fr));gap:7px" not in HTML)
check("잡지 박스 정보줄 = N종 잡지 · 사진 X장 · 영상 Y편",
      box_info_expect(MAG, "magazine", "종 잡지") in result["magInfo"],
      (box_info_expect(MAG, "magazine", "종 잡지"), result["magInfo"]))
check("잡지 낱장을 누르면 라이트박스로 바로 열림",
      result["magLbOpen"] is True and
      (result["magLbSrc"].startswith("assets/") or "drive.google.com" in result["magLbVid"]),
      (result["magLbOpen"], result["magLbSrc"], result["magLbVid"]))
check("잡지 탭에서는 달력 숨김", result["magCalHidden"] is True)
check("잡지 탭에 다른 플랫폼 안 섞임", result["magViolations"] == 0, result["magViolations"])
check("박스 낱장 영상 배지 = 글자 없는 원형 재생 아이콘 (vtag)",
      ".rmcard .vtag{" in HTML and ".rmcard .vtag svg{width:12px" in HTML)
check("앰배서더 %d건 — 브랜드 %d곳 박스 (브랜드 안에서 사진·영상 박스로 나눔)" % (len(AMB), len(AMB_BRANDS)),
      len(AMB) == 39 and all(e.get("brand") for e in AMB) and len(AMB_BRANDS) == 13, AMB_BRANDS)
check("앰배서더 브랜드 13곳 = Bio-E·DPDP·INTO YOU·OKSY·KIMTRUE·MLB Korea·MLB China·SnackPaper·바세린 + Ongredients·PLUG-IN PET·SEROVA·Sisley Paris (웨이디안은 전용 탭 · 인사일런스는 행사 탭)",
      {"Bio-E", "DPDP", "INTO YOU", "OKSY", "KIMTRUE且初", "MLB Korea", "MLB China", "SnackPaper", "바세린",
       "Ongredients", "PLUG-IN PET", "SEROVA", "Sisley Paris"} == set(AMB_BRANDS),
      AMB_BRANDS)
check("앰배서더 이름표 = 브랜드별 · 최신순 · 낱장 전부",
      result["ambBoxes"] == AMB_ST["boxes"] and result["ambNames"] == AMB_ST["names"] and
      result["ambTiles"] == AMB_ST["photos"] + AMB_ST["videos"] + AMB_ST["nil"] and
      result["ambShots"] == AMB_ST["photos"] + AMB_ST["videos"] and
      result["ambSortBtns"] == 2 and result["ambDescNames"] == AMB_ST["names"],
      (result["ambNames"], AMB_ST["names"]))
AMB_MULTI = len([e for e in AMB if 1 < len(tl(e)) <= 3])
AMB_WIDE = len([e for e in AMB if len(tl(e)) > 3])
AMB_NIL = len([e for e in AMB if not tl(e)])
check("앰배서더 = 게시물마다 1열 풀폭 박스 %d개 · '옆으로 →' %d개 · '사진 없음' 카드 %d개" % (len(AMB), AMB_WIDE, AMB_NIL),
      result["ambCards"] == len(AMB) and result["ambSlidetext"] == AMB_WIDE and result["ambNilCards"] == AMB_NIL,
      (result["ambCards"], result["ambSlidetext"], result["ambNilCards"]))
check("앰배서더 박스 제목 = '날짜 · 제목' ('(사진 N장)' 꼬리 없음)",
      len(result["ambTitles"]) == len(AMB) and
      all(re.match(r"^\d{2}\.\d{2} \S", t) and not re.search(r"\(사진\s*\d+\s*장", t) for t in result["ambTitles"]),
      result["ambTitles"][:3])
check("앰배서더 정렬 토글 = 오래된순으로 뒤집힘",
      result["ambAscNames"] == AMB_ST_ASC["names"] and result["ambAscNames"] != result["ambDescNames"] and
      result["ambAscPressed"] is True,
      (result["ambAscNames"], AMB_ST_ASC["names"]))
AMB_BOX_COUNT = {}
for e in AMB:
    AMB_BOX_COUNT[e["brand"]] = AMB_BOX_COUNT.get(e["brand"], 0) + 1
AMB_CHIPS = result["ambChips"]
check("✨ 브랜드 버튼 = 전체 + %d개 브랜드 · 각 버튼에 박스 수 (전체 %d박스)" % (len(AMB_BOX_COUNT), len(AMB)),
      len(AMB_CHIPS) == len(AMB_BOX_COUNT) + 1 and AMB_CHIPS[0][0] == "" and AMB_CHIPS[0][1] == "전체" and
      AMB_CHIPS[0][2] == len(AMB) and {c[0]: c[2] for c in AMB_CHIPS[1:]} == AMB_BOX_COUNT and
      [c[0] for c in AMB_CHIPS[1:]] == AMB_ST["names"],
      (AMB_CHIPS, AMB_BOX_COUNT))
check("브랜드 버튼 줄 = 앰배서더 탭 상단(정렬 토글과 같은 .boxbar 안) · 가로 스크롤 .bchips",
      ".bchips{display:flex" in HTML and ".bchip{" in HTML and ".bchip .n{" in HTML and ".bnote{" in HTML and
      'role="group" aria-label="브랜드 바로 보기"' in result["ambChipHtml"] and
      'class="bchips"' in result["ambChipHtml"] and
      "data-boxsort=" not in result["ambChipHtml"],
      result["ambChipHtml"][:160])
check("SnackPaper 버튼을 누르면 그 브랜드 4박스만 위에 남음 (카드 35장 · '박스만 보는 중' 안내)",
      result["ambBrandFilterNames"] == ["SnackPaper"] and result["ambBrandFilterCards"] == AMB_BOX_COUNT["SnackPaper"] and
      result["ambBrandFilterPressed"] is True and result["ambBrandFilterNote"] == 1 and
      result["ambBrandFilterChips"] == len(AMB_CHIPS),
      (result["ambBrandFilterNames"], result["ambBrandFilterCards"], result["ambBrandFilterNote"]))
check("같은 버튼을 다시 누르면 전체 보기로 돌아옴 (13브랜드 박스 전부 · 안내 사라짐)",
      result["ambBrandAgainNames"] == AMB_ST["names"] and result["ambBrandAgainNote"] == 0,
      (len(result["ambBrandAgainNames"]), result["ambBrandAgainNote"]))
check("다른 브랜드(SEROVA)만 보다가 다른 탭에 다녀오면 필터가 풀려 전체로",
      result["ambSerovaBefore"] == ["SEROVA"] and result["ambSerovaReset"] == AMB_ST["names"],
      (result["ambSerovaBefore"], len(result["ambSerovaReset"])))
check("앰배서더 박스 정보줄 = N개 브랜드 · 사진 X장 · 영상 Y편",
      box_info_expect(AMB, "brand", "개 브랜드") in result["ambInfo"],
      (box_info_expect(AMB, "brand", "개 브랜드"), result["ambInfo"]))
check("앰배서더 탭에 다른 플랫폼 안 섞임", result["ambViolations"] == 0, result["ambViolations"])
check("전체보기(all)에 앰배서더 기록이 그대로 (%d건)" % result["allAmbWant"],
      result["allHasAmb"] == result["allAmbWant"] and result["allAmbWant"] > 0,
      (result["allHasAmb"], result["allAmbWant"]))
check("행사(promo) 탭에는 행사·매체 게시물만 — 브랜드 공식 광고 없음",
      len(plat_list(POSTS, "promo")) == 13 and
      not any("brand" in e for e in plat_list(POSTS, "promo")),
      len(plat_list(POSTS, "promo")))
INSIL = [e for e in plat_list(POSTS, "promo") if e["id"] == "2026-12-07-insilence-taipei-store-manager-dgpxewlex2n"]
check("인사일런스 타이베이 일일 점장 공지는 📢 행사 탭 (앰배서더에서 이동 · brand 없음 · author 인사일런스)",
      len(INSIL) == 1 and INSIL[0].get("author") == "인사일런스" and "brand" not in INSIL[0] and
      not any(e["id"] == INSIL[0]["id"] for e in plat_list(POSTS, "ambassador")),
      [e["id"] for e in plat_list(POSTS, "promo")])

print()
print("[1] 전체보기 (메인)")
check("첫 화면이 전체보기 — 게시물 타일 %d개" % len(FEED), result["feedTiles"] == len(FEED),
      "%s vs %s" % (result["feedTiles"], len(FEED)))
check("타일마다 대표 썸네일 1장", result["feedImgs"] == len(FEED),
      "%s vs %s" % (result["feedImgs"], len(FEED)))
exp_multi = len([e for e in FEED if len(tl(e)) > 1])
check("2장 이상 묶음에 멀티포토 배지 %d개" % exp_multi, result["feedMulti"] == exp_multi,
      "%s vs %s" % (result["feedMulti"], exp_multi))
exp_play = len([e for e in FEED if video_of_thumb(e, 0)])
check("영상 게시물에 재생 아이콘 %d개" % exp_play, result["feedPlay"] == exp_play,
      "%s vs %s" % (result["feedPlay"], exp_play))
check("타일마다 날짜", result["feedDates"] == len(FEED), result["feedDates"])
check("전체보기에 기사 카드 없음", result["feedPress"] == 0, result["feedPress"])
check("전체보기에 기사 항목 없음", result["hasPressIds"] is False)
check("전체보기에 팬캠 항목 없음", result["hasFanIds"] is False)
check("전체보기에 구매품 없음", result["hasGoodsIds"] is False)
check("전체보기 상단 사설 박스 없음", result["feedCat"] == "" and result["feedNoBlurb"] is True,
      "%r / %r" % (result["feedCat"], result["feedNoBlurb"]))
check("undefined/NaN 없음", not result["badHtml"])
check("헤더 총 건수", str(len(POSTS)) in result["countText"], result["countText"])
exp_photos = sum(len(tl(e)) for e in POSTS)
check("정보줄 기록·사진 수", ("<b>%d</b> 기록" % len(POSTS)) in result["infoText"] and
      ("사진 <b>{:,}</b>장".format(exp_photos)) in result["infoText"], result["infoText"])

print()
print("[1b] 대분류 칩")
check("칩 20개 (말랑콩떡시우·도우인 탭 추가)", result["chips"] == 20, result["chips"])
check("🎬 비하인드 칩이 선택 표시", result["behindPressed"] is True)
check("비하인드 탭 = 비하인드 기록 %d건 전부" % len(BEHIND), result["behindTiles"] == len(BEHIND),
      "%s vs %s" % (result["behindTiles"], len(BEHIND)))
check("비하인드 탭에 비하인드 기록이 빠짐없이 등장", result["behindHit"] == len(BEHIND),
      "%s vs %s" % (result["behindHit"], len(BEHIND)))
check("브이로그 탭 정보줄", ("<b>%d</b>건 브이로그" % len(BEHIND)) in result["behindInfo"], result["behindInfo"])
check("비하인드 탭에서는 달력 숨김", result["behindCalHidden"] is True or result["behindCalHidden"] == "true",
      result["behindCalHidden"])
check("비하인드 탭에 undefined/NaN 없음", result["behindBadHtml"] is False)
check("비하인드 상세에 #비하인드 태그 칩", '<span class="ptag bh">#비하인드</span>' in HTML and "lbtags .bhtag" in HTML)
check("정거장 영상 카드 재생 버튼 = 글자 없는 원형 (vtag)",
      '<span class="vtag" aria-hidden="true">' in HTML and ".rmcard .vtag{" in HTML and
      '.rmcard .vtag svg{width:12px' in HTML)
check("🎬 비하인드 표시 = 사용자가 고른 팬미팅 비하인드 필름 %d건" % len(BEHIND_KEEP),
      sorted(e["id"] for e in BEHIND) == sorted(BEHIND_KEEP), sorted(e["id"] for e in BEHIND))
check("behind 는 true 만 (형식)", all(e["behind"] is True for e in ALL if "behind" in e))
check("비하인드는 전부 팬미팅 비하인드 영상",
      {e["platform"] for e in BEHIND} == {"fanmeeting"} and all(e.get("kind") == "video" for e in BEHIND),
      sorted({e["platform"] for e in BEHIND}))
check("behind 를 뺀 %d건은 원래 탭에 그대로" % (len(ALL) - len(BEHIND)), len(ALL) - len(BEHIND) == 397)
check("칩 이름 = 전체보기·말랑콩떡시우·인스타·OFFICE CRUSH·샤오홍슈·웨이보·도우인·inuffcompany·행사·앰배서더·웨이디안·라이브·유튜브·잡지·브이로그·인터뷰·팬미팅·포카·스캔본·팬캠·기사",
      result["chipLabels"] == ["전체보기", "말랑콩떡시우", "인스타", "OFFICE CRUSH", "샤오홍슈", "웨이보", "도우인", "inuffcompany", "행사", "앰배서더", "웨이디안", "라이브", "유튜브", "잡지", "브이로그", "인터뷰", "팬미팅", "포카·스캔본", "팬캠", "기사"],
      result["chipLabels"])
check("전체보기 칩이 선택 상태", result["chipAllPressed"] is True)
check("웨이보 칩 아이콘 = 작은 눈 로고 SVG (💬 아님)",
      "<svg" in result["chipWeibo"] and "💬" not in result["chipWeibo"] and "웨이보" in result["chipWeibo"],
      result["chipWeibo"])

print()
print("[2] 개별 플랫폼 탭 — 정거장 상세와 같은 1열 풀폭 박스 (2026-12-12)")
for key, pid in (("ig", "instagram"), ("oc", "officecrush"), ("xhs", "xiaohongshu"), ("inuff", "inuff"),
                 ("promo", "promo"), ("liv", "live"), ("yt", "youtube"),
                 ("fm", "fanmeeting")):
    rows = plat_list(POSTS, pid)
    got = result[key + "Tiles"]
    if key == "ig":
        check("인스타 박스 %d개" % len(rows), got == len(rows), "%s vs %s" % (got, len(rows)))
    else:
        # section 으로 묶은 기록은 탭 맨 위 한 박스(.rmsect fmfull)로 빠지므로 1열 박스 수에서 뺀다
        want = len(rows) - len([e for e in rows if (e.get("section") or "").strip()])
        check("%s 박스 %d개" % (PLABEL[pid], want), got == want, "%s vs %s" % (got, want))
check("인스타 상단 사설 박스 없음", result["igCat"] == "", result["igCat"])
check("인스타 탭에 다른 플랫폼 안 섞임", result["igViolations"] == 0, result["igViolations"])
check("OFFICE CRUSH 상단 사설 박스 없음", result["ocCat"] == "", result["ocCat"])
check("OFFICE CRUSH 탭에 다른 플랫폼 안 섞임", result["ocViolations"] == 0, result["ocViolations"])
check("샤오홍슈 상단 사설 박스 없음", result["xhsCat"] == "", result["xhsCat"])
check("샤오홍슈 탭에 다른 플랫폼 안 섞임", result["xhsViolations"] == 0, result["xhsViolations"])
check("웨이보 탭 = 12-11 이전 3열 사진 격자 %d칸 (1열 박스 아님)" % len(WB),
      result["wbTiles"] == len(WB) and result["wbBoxes"] == 0 and result["wbGrid"] == 1,
      "칸 %s / 기대 %s · 1열 박스 %s · 격자 %s" % (result["wbTiles"], len(WB), result["wbBoxes"], result["wbGrid"]))
check("웨이보 격자 칸마다 날짜 배지", result["wbDates"] == len(WB),
      "%s vs %s" % (result["wbDates"], len(WB)))
check("웨이보 사진 여러 장 게시물은 칸에 장수 배지 (사진 2장 이상 %d건)" % WB_MULTI,
      result["wbMulti"] == WB_MULTI, "%s vs %s" % (result["wbMulti"], WB_MULTI))
check("웨이보 칸을 누르면 그 게시물 상세가 열림 (data-post)",
      result["wbFirstPost"] == WB_FIRST, "%s vs %s" % (result["wbFirstPost"], WB_FIRST))
check("웨이보 상단 사설 박스 없음", result["wbCat"] == "", result["wbCat"])
check("웨이보 탭에 다른 플랫폼 안 섞임", result["wbViolations"] == 0, result["wbViolations"])
check("inuffcompany 상단 사설 박스 없음", result["inuffCat"] == "", result["inuffCat"])
check("잡지 탭에 다른 플랫폼 안 섞임", result["magViolations"] == 0, result["magViolations"])
check("팬미팅 탭에 다른 플랫폼 안 섞임", result["fmViolations"] == 0, result["fmViolations"])
check("inuffcompany 탭에 다른 플랫폼 안 섞임", result["inuffViolations"] == 0, result["inuffViolations"])
check("홍보 탭에 다른 플랫폼 안 섞임", result["promoViolations"] == 0, result["promoViolations"])
check("라이브 탭에 다른 플랫폼 안 섞임", result["livViolations"] == 0, result["livViolations"])
check("유튜브 박스 %d개" % len(YT), result["ytTiles"] == len(YT), result["ytTiles"])
check("유튜브 빈 안내 문구 없음", result["ytEmpty"] is False)
for key, pid, rows in (("ig", "instagram", IG), ("promo", "promo", PROMO)):
    h = result[key + "Html"]
    want_cards = sum(len(tl(e)) or 1 for e in rows)   # 사진 없는 기록은 대체 카드 1장
    want_rails = len(rows)                            # 박스마다 가로 줄 하나 (사진 없으면 대체 카드)
    check("%s 탭 = 게시물마다 1열 박스 · [%s] 배지 · 날짜 · 사진 N장" % (PLABEL[pid], PLABEL[pid]),
          h.count('<section class="rmsect pbox"') == len(rows) and
          ('<span class="rmpill"' in h and ">" + PLABEL[pid] + "</span>" in h) and
          h.count('class="pboxdate"') == len(rows) and
          h.count('class="rmrail"') == want_rails and
          h.count('class="rmcard') == want_cards and
          'class="igtile' not in h,
          (h.count('<section class="rmsect pbox"'), len(rows), h.count('class="pboxdate"'), h.count('class="rmrail"')))
    check("%s 탭 박스 머리에 '사진 N장' 안내" % PLABEL[pid],
          re.search(r'<span class="rmcount">사진 \d+장', h) is not None or
          re.search(r'<span class="rmcount">영상 \d+편', h) is not None,
          h[h.find('rmcount'):h.find('rmcount') + 60])

print()
print("[2a] 🎤 팬미팅 탭 — 『검사실의 제안』 팬미팅 풀버전 9편 (2026-12-12)")
FULL = [e for e in FM if (e.get("section") or "").strip()]
FULL_IDS = ["2026-08-09-youtube-GpoT7VPcZ3U", "2026-08-22-youtube-En7-nZ50E9o",
            "2026-08-22-youtube-zp-ESYeNI3c", "2026-08-29-youtube-0s1n27ZbrKA",
            "2026-09-05-youtube-YEr4EbJof0A", "2026-09-06-youtube-TrkM5alozIU",
            "2026-10-18-youtube-ArhXuaxcSRs", "2026-10-31-youtube-USCSer8wcPU",
            "2026-11-21-youtube-sN1Thrw-xBQ"]
check("section 『%s』 = 9편" % DATA["entries"][0].get("section", ""),
      len(FULL) == 9 and all(e.get("section") == "『검사실의 제안』 팬미팅 풀버전" for e in FULL),
      len(FULL))
check("9편 id — 8.09 마카오 1차 → 11.21 호치민",
      sorted(e["id"] for e in FULL) == sorted(FULL_IDS),
      sorted(set(FULL_IDS) - {e["id"] for e in FULL}))
check("9편 모두 kind=video · 유튜브 링크 1편(본체) · embed 는 youtube/embed",
      all(e["kind"] == "video" and len(e.get("videos") or []) == 1 and
          e["embed"].startswith("https://www.youtube.com/embed/") and
          len(yt_ids(e)) == 1 and
          e["thumbs"] == ["assets/youtube/%s.jpg" % e["videos"][0]["name"]] for e in FULL),
      [(e["id"], len(yt_ids(e))) for e in FULL])
check("9편 모두 썸네일 파일이 저장소에 있음 (800px JPEG)",
      all((ROOT / t).is_file() for e in FULL for t in tl(e)),
      [t for e in FULL for t in tl(e) if not (ROOT / t).is_file()])
check("9편 길이(초)가 원제·설명과 일치",
      [f["videos"][0]["dur"] for f in sorted(FULL, key=lambda e: (e["date"], e.get("time") or ""))] ==
      [4439, 6500, 7382, 6371, 5665, 5867, 6001, 6432, 6165],
      [f["videos"][0]["dur"] for f in sorted(FULL, key=lambda e: (e["date"], e.get("time") or ""))])
check("팬미팅 탭 맨 위 = 섹션 박스 1개 · 칸 9장 · 섹션 뒤에 기존 기록 31박스",
      result["fmSectionBoxes"] == 1 and result["fmSectionCards"] == 9 and
      result["fmSectionFirst"] is True and result["fmTiles"] == len(FM) - 9,
      (result["fmSectionBoxes"], result["fmSectionCards"], result["fmSectionFirst"], result["fmTiles"]))
check("섹션 머리 = 『검사실의 제안』 팬미팅 풀버전 · 영상 9편 · 유튜브",
      result["fmSectionNames"] == ["『검사실의 제안』 팬미팅 풀버전"] and
      "영상 9편 · 유튜브" in result["fmSectionHtml"] and
      "2026.08.09 → 2026.11.21" in result["fmSectionHtml"],
      result["fmSectionNames"])
check("칸마다 날짜·길이·회차 이름 (08.09 → 11.21 · 1:13:59 → 1:42:45)",
      result["fmSectionDates"] == ["08.09", "08.22", "08.22", "08.29", "09.05", "09.06",
                                  "10.18", "10.31", "11.21"] and
      result["fmSectionDurs"] == ["1:13:59", "1:48:20", "2:03:02", "1:46:11", "1:34:25",
                                 "1:37:47", "1:40:01", "1:47:12", "1:42:45"] and
      result["fmSectionBadges"] == ["마카오 1차", "서울 14:00", "서울 19:00", "방콕 1차", "홍콩 1일차",
                                     "홍콩 2일차", "마카오 앵콜", "방콕 앵콜", "호치민"],
      (result["fmSectionDates"], result["fmSectionDurs"], result["fmSectionBadges"]))
check("첫 칸을 누르면 아카이브 안에서 유튜브 임베드가 열림 (GpoT7VPcZ3U)",
      result["fmLbOpen"] is True and
      "youtube.com/embed/GpoT7VPcZ3U" in (result["fmLbVid"] or ""),
      (result["fmLbOpen"], result["fmLbVid"]))
check("크게 보기에 ‘유튜브에서 보기’ 원문 링크가 함께 있음",
      "유튜브에서 보기" in (result["fmLbLinks"] or "") and
      "youtube.com/watch?v=GpoT7VPcZ3U" in (result["fmLbLinks"] or ""),
      result["fmLbLinks"])
check("9편은 전체보기 격자에도 그대로 나옴 (팬미팅 탭에서만 묶음)",
      all(any(e["id"] == f["id"] for e in FEED) for f in FULL),
      [f["id"] for f in FULL if not any(e["id"] == f["id"] for e in FEED)])
check("9편은 타임라인 해당 정거장(마카오·서울·방콕·홍콩·앵콜·호치민)에 붙음",
      all(any(route_rule_hit(r, f) for st in RST for r in st["rules"]) for f in FULL),
      [f["id"] for f in FULL if not any(route_rule_hit(r, f) for st in RST for r in st["rules"])])

print()
print("[2b] 팬캠")
check("팬캠 박스 %d개" % len(FAN), result["fanTiles"] == len(FAN), "%s vs %s" % (result["fanTiles"], len(FAN)))
check("팬캠 상단 사설 박스 없음", result["fanCat"] == "", result["fanCat"])
check("팬캠 설명 문구 없음", result["fanDesc"] is False)
check("팬 저장분은 팬캠 탭에 남아 있음 (2026-10-21 야간 스냅·팬사인회 현장)", result["fanHasMoved"] is True)
check("팬캠 탭에 다른 플랫폼 안 섞임", result["fanViolations"] == 0, result["fanViolations"])

print()
print("[3] 기사 전용")
check("기사 카드 %d개" % len(PRESS), result["pressCards"] == len(PRESS),
      "%s vs %s" % (result["pressCards"], len(PRESS)))
check("기사 상단 사설 박스 없음", result["pressCat"] == "", result["pressCat"])
check("카드마다 날짜·제목", result["pressDates"] == len(PRESS) and result["pressTitles"] == len(PRESS),
      "%s / %s" % (result["pressDates"], result["pressTitles"]))
check("기사 카드에 AI 요약 없음", result["pressSums"] == 0, result["pressSums"])
check("카드마다 원문 링크", result["pressLinks"] == len(PRESS), "%s vs %s" % (result["pressLinks"], len(PRESS)))
check("기사 탭에 사진 격자 없음", result["pressHasTiles"] == 0, result["pressHasTiles"])
check("첫 기사 원문 주소", result["pressFirstHref"].startswith("https://"), result["pressFirstHref"])
check("전체보기로 복귀", result["backTiles"] == len(FEED), result["backTiles"])

print()
print("[4] 인스타 게시물 스타일 상세")
mu = result["multi"]
check("게시물 열림", mu["hidden"] == "open", mu["hidden"])
check("프로필 이름", mu["name"] != "", mu["name"])
check("플랫폼 핸들 표기", mu["handle"] != "", mu["handle"])
check("날짜 표기", re.match(r"^\d{4}\.\d{2}\.\d{2}", mu["date"] or "") is not None, mu["date"])
check("대표 사진 표시", mu["img"].startswith("assets/") and mu["imgHidden"] is False, mu["img"])
check("점 인디케이터 %d개 (사진 장수만큼)" % len(tl(multi)), mu["dots"] == len(tl(multi)),
      "%s vs %s" % (mu["dots"], len(tl(multi))))
check("첫 점이 활성", mu["dotsOn"] == 1, mu["dotsOn"])
check("좌우 캐러셀 버튼", mu["prevHidden"] is False and mu["nextHidden"] is False)
check("원문 글 있는 게시물은 캡션 그대로", result["capPost"]["cap"] == cap_post["caption"] and
      result["capPost"]["capHidden"] is False, result["capPost"]["cap"][:40])
check("원문 글 없는 게시물은 캡션 비움", result["nocapPost"]["cap"] == "" and
      result["nocapPost"]["capHidden"] is True, repr(result["nocapPost"]["cap"])[:40])
check("태그 버튼", mu["tags"].count('data-kw="') >= 1, mu["tags"][:60])
check("플랫폼·종류 메타", mu["meta"] != "", mu["meta"])
check("원문·크게 보기 링크", ('href="http' in mu["links"]) and ('data-zoom=' in mu["links"]), mu["links"][:80])
check("다음 사진으로 넘김", result["multiStepChanged"] is True)
check("넘기면 점 인디케이터 이동", result["multiDotsMoved"] is True)
check("이전 사진으로 복귀", result["multiBackImg"] == mu["img"], result["multiBackImg"])
check("게시물 닫기", result["multiClosed"] is True)

bg = result["big"]
check("사진 %d장 게시물은 점 대신 순번" % len(tl(big)), "/" in bg["pcount"] and bg["dots"] == 0,
      bg["pcount"][:40])
sg = result["single"]
check("사진 1장 게시물은 캐러셀·점 없음", sg["prevHidden"] is True and sg["dots"] == 0)
check("첫 타일 = 최신 게시물", result["first"]["name"] != "" and result["first"]["img"].startswith("assets/"),
      result["first"]["img"])
check("게시물 사진 클릭 → 전체화면 뷰어", result["lbFromPost"] is True)
check("뷰어가 그 게시물", result["lbEntry"] == first_feed["id"], result["lbEntry"])
check("뷰어 순번 표기", "/" in result["lbPos"], result["lbPos"])

print()
print("[6] 달력")
check("기본은 접힘", result["calHiddenDefault"] is True)
check("🗓 달력 버튼으로 펼침", result["calShown"] is True)
check("달력 칸 렌더", result["calCells"] >= 28, result["calCells"])
check("출국~입국 음영", result["calTrip"] >= 10, result["calTrip"])
check("칸 안 일정 글자", result["calLabels"] >= 3, result["calLabels"])
check("월 이동 버튼 2개", result["calNav"] == 2, result["calNav"])

def cal_cell(html, ds):
    m = re.search(r'<button[^>]*data-caldate="' + ds + r'"[^>]*>([\s\S]*?)</button>', html)
    return m.group(0) if m else ""

def ev_count(cell):
    return len(re.findall(r'class="ev(?: |")', cell))

cell1212 = cal_cell(result["calHTML"], "2026-12-12")
check("12/12 칸에 일정 2개가 같이 (MLB팬미 · OKSY발매)",
      ev_count(cell1212) == 2 and "MLB팬미" in cell1212 and "OKSY발매" in cell1212,
      cell1212[:220])
check("12/12 칸은 두 줄용 class(ev2)로 높이를 더 줌",
      'ev2' in cell1212.split('>')[0] and 'evs multi' in cell1212, cell1212.split('>')[0])
cell1211 = cal_cell(result["calHTML"], "2026-12-11")
TODAY = datetime.date.today().isoformat()
if TODAY.startswith("2026-12"):
    cell_today = cal_cell(result["calHTML"], TODAY)
    check("오늘(%s) 칸에 오늘 표시(aria-current)는 한 곳뿐" % TODAY,
          'aria-current="date"' in cell_today and result["calHTML"].count('aria-current="date"') == 1,
          cell_today[:200])
else:
    check("달력 오늘 표시는 한 칸에만", result["calHTML"].count('aria-current="date"') == 1, TODAY)
check("12/11 칸 = 광저우출국 한 줄",
      "광저우출국" in cell1211 and ev_count(cell1211) == 1,
      cell1211[:220])
check("12/11 상세 — 인천 → 광저우 출국 일정·메모",
      "인천 → 광저우 출국" in result["detDec11"] and "12-12 MLB China 팬미팅" in result["detDec11"]
      and "기록 1건" in result["detDec11"],
      result["detDec11"][:300])
cell1215 = cal_cell(result["calHTML"], "2026-12-15")
check("일정 1개인 날은 예전 그대로 한 줄",
      ev_count(cell1215) == 1 and "multi" not in cell1215 and 'ev2' not in cell1215.split('>')[0],
      cell1215[:180])
check("12/2 날짜 상세 — 일정·시간",
      'class="caldet"' in result["detDec2"] and "두두두 서울 미디어 데이" in result["detDec2"] and "16:00" in result["detDec2"])
check("같은 날짜 다시 → 상세 닫힘", result["detClosed"] == 0, result["detClosed"])
check("미래 일정 12/18", "훠궈 식사 이벤트" in result["detDec18"])
check("일정 없는 날 안내", "등록된 일정이 없어요" in result["detEmpty"])
check("날짜 상세 → 그 날짜만 보기", result["dateBar"] is True and result["dateFilterOnlyDay"] is True)
check("그 날짜 게시물만 (%d건)" % len([e for e in FEED if e["date"] == "2026-12-02"]),
      result["dateFilterTiles"] == len([e for e in FEED if e["date"] == "2026-12-02"]),
      result["dateFilterTiles"])
check("날짜 필터 해제", result["afterClearDateTiles"] == len(FEED), result["afterClearDateTiles"])
check("달력 다시 접힘", result["calHiddenAgain"] is True)

print()
print("[7] 정렬·검색")
oldest_feed = min(FEED, key=lambda e: (e["date"], e.get("time") or ""))
check("과거순 첫 게시물", result["ascFirst"] == oldest_feed["id"], result["ascFirst"])
check("정렬 토글 상태", result["ascPressed"] == "true/false", result["ascPressed"])
check("최신순 복귀", result["descFirst"] == first_feed["id"], result["descFirst"])
q_hits = [e for e in FEED if "마카오" in json.dumps(e, ensure_ascii=False)]
check("'마카오' 결과 %d개" % len(q_hits), result["searchTiles"] == len(q_hits),
      "%s vs %s" % (result["searchTiles"], len(q_hits)))
q_all = [e for e in POSTS if "마카오" in json.dumps(e, ensure_ascii=False)]
check("검색 정보줄", ("<b>%d</b>건" % len(q_all)) in result["searchInfo"] and "전체" in result["searchInfo"],
      result["searchInfo"])
check("빈 결과 안내", result["emptyShown"] is True)
check("초기화 후 전체 복귀", result["afterReset"] == len(FEED), result["afterReset"])

print()
print("[9] 사진 전체(갤러리)")
exp_g = sum(len(tl(e)) for e in MEDIA_POSTS)
exp_gtiles = exp_g + len([e for e in POSTS if not tl(e)])
check("갤러리 타일 = 모든 사진 %d장 + 사진 없는 기록 %d칸" % (exp_g, len([e for e in POSTS if not tl(e)])),
      result["gTiles"] == exp_gtiles, "%s vs %s" % (result["gTiles"], exp_gtiles))
check("갤러리 사진 수", result["gImgs"] == exp_g, result["gImgs"])
check("갤러리에 구매품 없음", result["gHasGoods"] is False)
check("탭 선택 상태", result["tabSel"] == "gallery:true,route:false,profile:false", result["tabSel"])
check("갤러리 타일 → 전체화면 뷰어", result.get("gLbOpen") is True, result.get("gLbOpen"))

print()
print("[10] 프로필")
check("공식 링크", result["olinks"] == len(DATA["official"]), result["olinks"])
check("프로필에서 일정 제거", result["sitems"] == 0 and result["ddays"] == 0,
      (result["sitems"], result["ddays"]))
check("프로필 이름", result["hasName"] is True)
check("전체보기로 버튼", result["goFeed"] is True)
check("프로필 → 전체보기 복귀", result["afterGoFeedTiles"] == len(FEED), result["afterGoFeedTiles"])

print()
print("[10b] 🚇 타임라인")
m_tab = re.search(r'<button class="tab"[^>]*data-view="route"[^>]*>(.*?)</button>', HTML, re.S)
TAB_ICON = m_tab.group(1) if m_tab else ""
check("타임라인 탭 히스토리 시계 — 중심 cx=12 정렬",
      "M4.96 10.85" in TAB_ICON and "12 8.55V12.35" in TAB_ICON and
      "13.05" not in TAB_ICON and "13.05" not in HTML and "15.63" not in HTML,
      TAB_ICON[:120])
check("타임라인 탭 선택 상태", result["routeTabSel"] == "true" and result["routeGallerySel"] == "false",
      (result["routeTabSel"], result["routeGallerySel"]))
check("정거장 %d개 표시" % len(RST), result["routeStops"] == len(RST), result["routeStops"])
check("타임라인은 최신순 — 최근 정거장이 맨 위",
      result["routeOrder"] == sorted([st["n"] for st in RST], reverse=True), result["routeOrder"][:5])
check("4개 시기 구분 헤더", result["routePeriods"] == 4, result["routePeriods"])
check("정거장마다 노선 원", result["routeDots"] == len(RST), result["routeDots"])
check("정거장 번호는 화면에 없음", result["routeNos"] == [] and 'class="rno"' not in result["routeHtml"],
      result["routeNos"][:6])
check("한 줄마다 사진 자리 %d개" % len(RST), result["routeShots"] == len(RST), result["routeShots"])
SHOT_ST = [st for st in RST if (st.get("thumb") or "").strip()]
check("대표 사진 연결 정거장 %d곳" % len(SHOT_ST), result["routeShotImgs"] == len(SHOT_ST) and
      all(result["routeHtml"].count(st["thumb"]) == 1 for st in SHOT_ST),
      (result["routeShotImgs"], [st["n"] for st in SHOT_ST]))
check("나머지 %d개는 빈 사진 자리" % (len(RST) - len(SHOT_ST)), result["routeBlank"] == len(RST) - len(SHOT_ST), result["routeBlank"])
check("빈 사진 자리에 숫자 없음",
      not re.search(r'class="rshot blank"[^>]*>(?:\s*)(?!<svg)\d', result["routeHtml"]))
check("유형 다색 배지 없음", result["routeBadges"] == 0, result["routeBadges"])
route_items = {html.unescape(k) for k in result["routeItems"]}
check("둘째 줄 품목 요약", route_items == {st["item"] for st in RST},
      sorted(route_items - {st["item"] for st in RST})[:4] or "없음")
check("둘째 줄 예시(드라마·잡지 화보·팬미팅 · 마카오)",
      {"드라마", "잡지 화보", "팬미팅 · 마카오"} <= route_items,
      sorted(route_items)[:6])
check("타임라인 화면에 게시물 타일 없음", result["routeTiles"] == 0, result["routeTiles"])
check("타임라인 상단 안내 카드 없음", result["routeHero"] == 0 and
      "박시우 활동 타임라인" not in result["routeHtml"] and "class=\"rstat\"" not in result["routeHtml"],
      result["routeHero"])
check("타임라인은 최근 구간 헤더부터 시작 (최신순)",
      result["routeHtml"].startswith('<div class="route view-enter"><section class="rperiod"') and
      "11~12월" in result["routeHtml"][:300], result["routeHtml"][:140])
check("정보줄 = 정거장·연결 기록", ("<b>%d</b>개 정거장" % len(RST) in result["routeInfo"]) and
      ("기록 <b>%d</b>건 연결" % len(ROUTE_SEEN)) in result["routeInfo"], result["routeInfo"])
check("정거장별 연결 기록 수 %r" % ROUTE_COUNTS,
      result["routeCounts"] == ROUTE_COUNTS,
      [(k, result["routeCounts"].get(k), v) for k, v in ROUTE_COUNTS.items() if result["routeCounts"].get(k) != v][:5])
check("기록 0건 정거장도 타임라인에 남음 (홍콩 패션위크)",
      result["routeCounts"].get("12") == 0 and "홍콩 패션위크" in result["routeHtml"])
check("예정 정거장 2개 배지 (12-12 OKSY 발매로 예정 해제)", result["routeUpcoming"] == 2, result["routeUpcoming"])
check("정거장 이름·품목", all(t in result["routeHtml"] for t in
      ["검사실의 제안 드라마", "마담 피가로 화보", "두두두 서울 사진전", "박시우 홍콩 팬미팅",
       html.escape("사진전 & 쇼룸"), "단독 투어 팬미팅"]))
check("정거장 %d 클릭 → 그 정거장 기록 목록" % STATION["n"],
      result["routeStationOpen"] is True and result["routeStationHead"] == 1)
check("목록 상단에 정거장 제목·'← 타임라인으로'", result["routeStationTitle"] == STATION["name"] and
      result["routeStationBack"] is True, result["routeStationTitle"])
exp_cards = sum(len(tl(e)) or 1 for e in STATION_ROWS)
check("정거장 기록 %d건이 사진·영상 카드 %d장으로" % (len(STATION_ROWS), exp_cards),
      result["routeStationTiles"] == exp_cards,
      "%s vs %s" % (result["routeStationTiles"], exp_cards))
check("사진 없는 기록만 대체 카드(게시물 상세로)", set(result["routeStationIds"]) == {e["id"] for e in STATION_NO_THUMB},
      "%s vs %s" % (sorted(result["routeStationIds"])[:2], [e["id"] for e in STATION_NO_THUMB][:2]))
check("대체 카드를 누르면 게시물 상세가 열림", result["routeFallbackOpen2"] is True, result["routeFallbackPost"])

exp_titles = [media_title(g) for g in STATION_GROUPS]
exp_mcounts = [g["cards"] for g in STATION_GROUPS]
exp_section_shots = [len([s for e in g["rows"] for s in tl(e)]) for g in STATION_GROUPS]
check("매체 %d곳이 세로 섹션으로 나뉨" % len(STATION_GROUPS),
      result["routeStationSections"] == len(STATION_GROUPS) and
      result["routeStationRails"] == len(STATION_GROUPS) and
      result["routeStationScroll"] == len(STATION_GROUPS),
      "%s / %s" % (result["routeStationSections"], result["routeStationRails"]))
check("섹션 머리 = 매체 이름·장수, 순서는 플랫폼 순서 → 많은 순",
      [g[0] for g in result["routeStationGroups"]] == exp_titles,
      [g[0] for g in result["routeStationGroups"]])
check("섹션마다 카드 수가 머리에 적힌 수와 같음",
      [g[1] for g in result["routeStationGroups"]] == exp_mcounts, [g[1] for g in result["routeStationGroups"]])
check("플랫폼 배지가 매체 섹션마다 하나", result["routeStationPills"] == len(STATION_GROUPS),
      result["routeStationPills"])
_sec_diff = [(i, media_title(g), sorted(result["routeStationSectionSrcs"][i]),
              sorted({src for e in g["rows"] for src in tl(e)}))
             for i, g in enumerate(STATION_GROUPS)
             if set(result["routeStationSectionSrcs"][i]) != {src for e in g["rows"] for src in tl(e)}]
check("섹션 안 카드 = 그 매체 사진만 (가로 줄 순서대로)",
      result["routeStationSectionShots"] == exp_section_shots and not _sec_diff,
      "%s | %s" % (result["routeStationSectionShots"], _sec_diff[:1]))
check("매체 헤더에 플랫폼 이름·매체명·'사진 N장'이 함께 적힘",
      all(PLABEL[g["p"]] in result["routeStationHeadText"][i] and "사진 " in result["routeStationHeadText"][i]
          for i, g in enumerate(STATION_GROUPS) if g["photos"]),
      result["routeStationHeadText"][:2])
check("영상은 '영상 N편'으로 셈", all(("영상 %d편" % g["videos"]) in result["routeStationHeadText"][i]
      for i, g in enumerate(STATION_GROUPS) if g["videos"]), result["routeStationHeadText"])
check("사진 없이 링크만 있는 매체는 '기록 N건'으로 셈",
      all(("기록 %d건" % len(g["rows"])) in result["routeStationHeadText"][i]
          for i, g in enumerate(STATION_GROUPS) if not g["photos"] and not g["videos"]),
      result["routeStationHeadText"][-1])
check("정거장 머리에 매체 수·사진 수·영상 수",
      ("매체 %d곳" % len(STATION_GROUPS)) in result["routeStationMeta"] and
      ("사진 %d장" % sum(g["photos"] for g in STATION_GROUPS)) in result["routeStationMeta"],
      result["routeStationMeta"])
check("광저우 팬미팅 정거장 머리 날짜 = 2026.12.11 ~ 12.13 (11~13일 행사)",
      result["st36meta"].startswith("2026.12.11 ~ 12.13 · "), result["st36meta"])
check("endDate 없는 정거장은 날짜 한 줄 그대로 (파리 패션위크 = 2026.10.02)",
      result["st17meta"].startswith("2026.10.02 · ") and "~" not in result["st17meta"], result["st17meta"])
check("도착 영상 뷰어 — 빈 임베드 없이 커버 사진이 열린다",
      result["arrLb"]["lbOpen"] is True and result["arrLb"]["frameSrc"] == "" and
      result["arrLb"]["frameHidden"] is True and
      result["arrLb"]["img"].startswith("assets/2026-12-11-xhs-6b1bdc3c"), result["arrLb"])
check("도착 영상 뷰어 — 샤오홍슈 원문 바로가기 버튼만 (엉뚱한 영상 재생 버튼 없음)",
      "샤오홍슈 원문" in result["arrLb"]["links"] and "xhslink" in result["arrLb"]["links"] and
      "drive.google.com" not in result["arrLb"]["links"] and
      "data-play=" not in result["arrLb"]["links"],
      result["arrLb"]["links"])
check("카드 순서 = 섹션 순서 (0부터 빈틈없이)",
      result["routeStationShotSeq"] == list(range(sum(exp_section_shots))), result["routeStationShotSeq"][:6])
check("정거장 카드를 넘기면 정거장 전체(%d장)를 이어서 봄" % sum(exp_section_shots),
      result["routeLbPos"] == "1 / %d" % sum(exp_section_shots), result["routeLbPos"])
check("정거장 사진 카드 → 그 사진 크게 보기",
      result["routePhotoImg"].startswith("assets/") and result["routePhotoEntry"] in {e["id"] for e in STATION_ROWS},
      "%s / %s" % (result["routePhotoEntry"], result["routePhotoImg"]))

print()
print("[10c-2] 타임라인 1번 『검사실의 제안』 — STUDIO OAK 유튜브 4박스 19편")
check("1번 정거장이 열림 (제목·머리글 하나)", result["oakStOpen"] is True, result["oakStMeta"])
OAK_SEC = {g[0].split(" · ", 1)[1]: g[1] for g in result["oakStGroups"] if "STUDIO OAK" in g[0]}
check("1번 정거장 화면에 STUDIO OAK 4줄이 각각 따로",
      OAK_SEC == {"STUDIO OAK · 인사·대본리딩": 4, "STUDIO OAK · 코멘터리": 5, "STUDIO OAK · 비하인드": 5,
                  "STUDIO OAK · 채널 콘텐츠": 5},
      result["oakStGroups"])
check("줄마다 카드 수 = 4·5·5·5 (합 19장)", sum(OAK_SEC.values()) == 19, sum(OAK_SEC.values()))
check("STUDIO OAK 줄 머리에 '영상 N편'과 유튜브 배지",
      all("영상 " in s and "유튜브" in s and "rmpill" in s for s in result["oakStTitles"]),
      len(result["oakStTitles"]))
check("1번 정거장 화면에 undefined 없음", result["oakStBadHtml"] is False)
check("첫 영상 카드를 누르면 유튜브 임베드가 그 자리에서 열림",
      result["oakLbOpen"] is True and "youtube.com/embed/" in result["oakLbFrame"],
      result["oakLbFrame"][:120])
check("크게 보기 카드마다 제목·유튜브 원문 링크",
      result["oakLbTitle"].strip() != "" and "유튜브 원문" in result["oakLbLinks"] and
      "youtube.com/" in result["oakLbLinks"],
      (result["oakLbTitle"], result["oakLbLinks"][:120]))
check("뒤로 가면 타임라인 목록", result["oakStBack"] > 0, result["oakStBack"])
check("뒤로가기 → 크게 보기만 닫히고 정거장 유지",
      result["routePostClosed"] is True and result["routePostBackKeepsStation"] is True,
      "%s / %s" % (result["routePostClosed"], result["routePostBackKeepsStation"]))
check("정거장에 undefined·NaN 없음",
      "undefined" not in result["routeStationHtml"] and "NaN" not in result["routeStationHtml"])
check("정거장을 열면 히스토리 한 칸", result["routeStationNav"] == 1, result["routeStationNav"])
check("뒤로가기 → 타임라인으로", result["routeBackToList"] == len(RST) and result["routeBackNav"] == 0,
      (result["routeBackToList"], result["routeBackNav"]))
check("정거장 목록 → 게시물 상세", result["routePostOpen"] is True and result["routePostNav"] == 2,
      result["routePostNav"])
check("뒤로가기 1번 → 상세만 닫히고 정거장 목록은 남음", result["routePostBackKeepsStation"] is True)
check("뒤로가기 2번 → 타임라인으로", result["routePostBackToList"] == len(RST) and result["routePostBackNav"] == 0,
      (result["routePostBackToList"], result["routePostBackNav"]))
check("정거장을 연 채 탭을 옴겨도 히스토리 안 꼬임",
      result["routeTabSwitchNav"] == 0 and result["routeTabSwitchView"] is True,
      (result["routeTabSwitchNav"], result["routeTabSwitchView"]))
check("다시 타임라인 탭 → 정거장 %d개" % len(RST), result["routeBackListAgain"] == len(RST), result["routeBackListAgain"])

print()
print("[11] 구매품 구역")
check("구매품 버튼 처음엔 꺼짐", result["goodsPressed0"] == "false", result["goodsPressed0"])
check("구매품 버튼 건수", ("구매품" in result["goodsChipText"]) and (str(len(GOODS)) in result["goodsChipText"]),
      result["goodsChipText"])
check("구매품 누르면 열림", result["goodsPressed1"] == "true", result["goodsPressed1"])
check("구매품 카드 %d개" % len(GOODS), result["goodsCards"] == len(GOODS), result["goodsCards"])
check("구매품 사진 %d장" % sum(len(tl(e)) for e in GOODS),
      result["goodsFigs"] == sum(len(tl(e)) for e in GOODS), result["goodsFigs"])
check("구매품에선 달력 숨김", result["goodsCalHidden"] is True)
check("구매품 undefined 없음", not result["goodsBadHtml"])
check("다시 누르면 닫힘", result["goodsClosed"] is True)
check("닫으면 전체보기 복귀", result["afterGoodsTiles"] == len(FEED), result["afterGoodsTiles"])

print()
print("[12] 수정 메모")
check("라이트박스에 사진 메모", result["memoPanel"] is True)
check("메모 대상 = 기록ID·날짜·파일명",
      "2026." in result["memoTarget"] and ".jpg" in result["memoTarget"], result["memoTarget"])
check("메모 저장", result["memoStore"] == 1, result["memoStore"])
check("저장 키 = 사진(기록ID:번호)", result["memoKey"].startswith("p:" + multi["id"] + ":"), result["memoKey"])
check("플로팅 메모 바", result["memoBar"] is True)
check("게시물 메모 모달", result["memoModal"] is True)
check("게시물 메모 저장·닫힘", result["memoModalClosed"] is True and result["memoStore2"] == 2,
      "%s / %s" % (result["memoModalClosed"], result["memoStore2"]))
check("모아 복사 창", result["copyShown"] is True)
check("복사 포맷 [기록ID | 날짜 | 파일명]",
      bool(re.search(r"^- \[[^\]|]+ \| \d{4}-\d{2}-\d{2}( \| [^\]]+)?\] .+", result["copyText"], re.M)),
      result["copyText"][:120])

print()
print("[13] 전신샷 구역")
check("전신샷 버튼 처음엔 꺼짐", result["lookPressed0"] == "false", result["lookPressed0"])
check("전신샷 버튼 착장 수", ("전신샷" in result["lookChipText"]) and (str(len(LOOKS)) in result["lookChipText"]),
      result["lookChipText"])
check("전신샷 누르면 열림", result["lookPressed1"] == "true", result["lookPressed1"])
check("전신샷 타일 %d장" % len(LOOKS), result["lookTiles"] == len(LOOKS), result["lookTiles"])
check("전신샷 사진 %d장" % len(LOOKS), result["lookImgs"] == len(LOOKS), result["lookImgs"])
check("전신샷 = 기록의 사진 그대로", result["lookBadShots"] == 0, result["lookBadShots"])
check("전신샷 날짜 배지", result["lookBadges"] == len(LOOKS), result["lookBadges"])
check("전신샷 정보줄", "착장" in result["lookInfo"], result["lookInfo"])
check("전신샷엔 달력 숨김", result["lookCalHidden"] is True)
check("전신샷 undefined 없음", not result["lookBadHtml"])
check("전신샷 타일 → 전체화면 뷰어", result.get("lookLbOpen") is True, result.get("lookLbOpen"))
check("다시 누르면 닫힘", result["lookClosed"] is True)
check("닫으면 전체보기 복귀", result["afterLooksTiles"] == len(FEED), result["afterLooksTiles"])
check("플랫폼 누르면 전신샷 꺼짐", result["looksOffByPlatform"] is True)
check("전신샷 후 전체보기 복귀", result["afterLooksReset"] == len(FEED), result["afterLooksReset"])

print()
print("[13b] 🃏 포카·스캔본 탭 (2026-12-10)")
check("포카 칩 있음 · 기록 1건", ("포카·스캔본" in result["pocaChipText"]) and ("<span class=\"n\">1</span>" in result["pocaChipText"]),
      result["pocaChipText"])
check("포카 탭 누르면 열림", result["pocaPressed"] is True)
check("포카 카드 6장", result["pocaTiles"] == 6, result["pocaTiles"])
check("포카 사진 = assets 6장", result["pocaImgs"] == 6 and result["pocaBadShots"] == 0,
      "%s/%s" % (result["pocaImgs"], result["pocaBadShots"]))
check("카드 번호 01~06", result["pocaNums"] == 6, result["pocaNums"])
check("Drive 원본 폴더 링크 2곳 (시우·윤식)", result["pocaDriveLinks"] == 2, result["pocaDriveLinks"])
check("포카 구역 머리글", result["pocaHero"] is True)
check("포카 정보줄", "건" in result["pocaInfo"], result["pocaInfo"])
check("포카 undefined 없음", not result["pocaBadHtml"])
check("포카 카드 → 전체화면 뷰어", result.get("pocaLbOpen") is True and result.get("pocaLbImg", "").startswith("assets/2026-11-28-poca-macao3"),
      "%s/%s" % (result.get("pocaLbOpen"), result.get("pocaLbImg")))
check("전체보기에는 포카 스캔본이 섞이지 않음", result["pocaInFeed"] is False)
check("포카 탭 뒤 전체보기 복귀", result["afterPocaTiles"] == len(FEED), result["afterPocaTiles"])

print()
print("[14] 태그 → 키워드 모아보기")
check("게시물 태그 클릭 → 그 키워드로 검색", result["kwClosed"] is True and result["kwQ"] == result["kw"],
      "%r / %r" % (result["kwQ"], result["kw"]))
check("키워드 결과 있음", result["kwTiles"] > 0, result["kwTiles"])
check("초기화 후 전체 복귀", result["kwReset"] == len(FEED), result["kwReset"])

print()
print("[15] 웨이보 상세")
wv = result["wbVid"]
check("웨이보 영상 게시물 열림", wv["hidden"] == "open", wv["hidden"])
check("웨이보 프로필 이름 = 박시우", wv["name"] == "박시우", wv["name"])
check("웨이보 핸들 = 웨이보 @parksiwoo朴时宇", wv["handle"] == "웨이보 @parksiwoo朴时宇", wv["handle"])
check("영상 게시물에 재생 표시", result["wbVidPlay"] is True)
check("메타 = 웨이보 · 영상", "웨이보" in result["wbVidMeta"] and "영상" in result["wbVidMeta"], result["wbVidMeta"])
check("웨이보 원문 + 드라이브 원본 링크",
      "weibo.com" in result["wbVidLinks"] and "drive.google.com" in result["wbVidLinks"],
      result["wbVidLinks"][:100])
check("영상 사진 클릭 → 라이트박스 드라이브 임베드",
      "lb-video" in result["wbLbClass"] and result["wbLbSrc"].endswith("/preview") and
      result["wbLbFrameHidden"] is False, (result["wbLbClass"], result["wbLbSrc"][:60]))
wp = result["wbPhoto"]
wb_photo = [e for e in WB if e["id"] == max([e for e in WB if not e.get("videos")], key=lambda e: len(tl(e)))["id"]][0]
check("웨이보 사진 게시물 점 인디케이터 %d개" % len(tl(wb_photo)), wp["dots"] == len(tl(wb_photo)),
      "%s vs %s" % (wp["dots"], len(tl(wb_photo))))
check("웨이보 사진 게시물 캡션 = 원문", wp["cap"] == wb_photo["caption"] and wp["capHidden"] is False,
      wp["cap"][:40])
check("원문 아래 한국어 번역 = captionKo", wp["capKo"] == wb_photo["captionKo"] and wp["capKoHidden"] is False,
      wp["capKo"][:40])
check("라이트박스에도 원문 + 한국어 번역",
      result["wbLbSum"] == wb_photo["caption"] and result["wbLbKo"] == wb_photo["captionKo"] and
      result["wbLbKoHidden"] is False, result["wbLbKo"][:40])
check("번역 없는 게시물은 번역 블록 숨김",
      result["nokoPost"]["capKo"] == "" and result["nokoPost"]["capKoHidden"] is True,
      repr(result["nokoPost"]["capKo"])[:40])
check("웨이보 게시물 undefined 없음", not result["wbVid"]["name"].startswith("undefined") and
      result["wbLbSrc"] != "undefined")

print()
print("[16] 휴대폰 뒤로가기로 창 닫기")
check("처음엔 쌓인 히스토리 없음", result["navBase"] == 0, result["navBase"])
check("상세를 열면 히스토리 한 칸", result["navPostDepth"] == 1, result["navPostDepth"])
check("뒤로가기 → 상세 닫힘", result["navBackClosesPost"] is True)
check("상세 → 라이트박스 = 두 칸", result["navNestedDepth"] == 2 and result["navNestedLb"] is True,
      (result["navNestedDepth"], result["navNestedLb"]))
check("뒤로가기 1번 → 라이트박스만 닫히고 상세는 남음",
      result["navBack1LbClosed"] is True and result["navBack1PostStays"] is True)
check("뒤로가기 2번 → 상세 닫힘·원래 자리",
      result["navBack2PostClosed"] is True and result["navBack2Base"] is True)
check("X 로 라이트박스 닫으면 칸도 하나 줄어듦", result["navXDepth"] == 1 and result["navXKeepsPost"] is True,
      (result["navXDepth"], result["navXKeepsPost"]))
check("히스토리 안 꼬임 — 뒤로가기 1번에 상세가 닫힘",
      result["navAfterXClosesPost"] is True, result["navAfterXClosesPost"])
check("라이트박스 사진 넘기기는 칸을 더 쌓지 않음", result["navStepDepth"] == 2, result["navStepDepth"])
check("넘긴 뒤 뒤로가기 → 라이트박스 → 상세",
      result["navStepClosesLb"] is True and result["navStepClosesPost"] is True)
check("메모 시트까지 열면 두 칸", result["navMemoDepth"] == 2 and result["navMemoOpen"] is True,
      (result["navMemoDepth"], result["navMemoOpen"]))
check("뒤로가기 → 메모만 닫히고 상세는 남음",
      result["navMemoBackClosesMemo"] is True and result["navMemoBackKeepsPost"] is True)
check("뒤로가기 한 번 더 → 상세 닫힘", result["navMemoBackClosesPost"] is True)
check("상세 배경 클릭으로 닫혀도 칸이 걷힌다", result["navBackdropClosesPost"] is True)
check("라이트박스 배경 클릭 → 라이트박스만 닫힘",
      result["navLbBackdropClosesLb"] is True and result["navLbBackdropDepth"] == 1,
      (result["navLbBackdropClosesLb"], result["navLbBackdropDepth"]))
check("그 뒤 뒤로가기 → 상세 닫힘", result["navLbBackdropThenBack"] is True)
check("다 닫은 뒤 뒤로가기는 화면을 건드리지 않음", result["navIdleSafe"] is True)
check("상태가 지워진 칸으로 돌아와도(iframe 내비게이션) 뒤로가기 한 번 = 창 하나만",
      result["navNullClosesOne"] is True, result["navNullClosesOne"])
check("그때 히스토리 칸을 남은 창 수로 보정", result["navNullRepaired"] is True, result["navNullRepaired"])
check("보정 뒤 뒤로가기 → 남은 상세가 닫힘", result["navNullThenPost"] is True)
check("그 다음 뒤로가기는 화면을 건드리지 않음", result["navNullIdle"] is True)
check("정거장 영상 카드 → 영상 열림(iframe 새로 만듦)",
      result["stVidOpen"] is True and result["stVidFrame"] != "",
      (result["stVidShot"], result["stVidFrame"][:60]))
check("뒤로가기 1번 → 영상만 닫히고 정거장 유지",
      result["stVidBack1"] is True and result["stVidBack1Frame"] == "",
      (result["stVidBack1"], result["stVidBack1Frame"][:40]))
check("뒤로가기 2번 → 정거장 닫히고 타임라인 복귀", result["stVidBack2"] is True)
check("정거장·영상 히스토리 칸이 원래대로", result["stVidNavClean"] is True)

print()
print("[17] 영상 라이트박스 — 닫기 버튼이 드라이브 팝아웃·상단 줄을 덮지 않는다")
check("영상 모드에서 무대를 상단 바 아래 ~ 하단 바 위로 내림 (.lb.lb-video .lbstage)",
      ".lb.lb-video .lbstage{" in HTML and
      "--lbtop, calc(46px + env(safe-area-inset-top))" in HTML and
      "--lbbot, calc(41px + env(safe-area-inset-bottom))" in HTML)
check("사진 볼 때는 예전처럼 화면 전체 무대 (.lbstage inset:0 그대로)",
      ".lbstage{\n    position:absolute;inset:0;" in HTML.replace("\r", ""))
check("영상 모드 스와이프 가장자리는 플레이어 위·아래 조작 줄을 피함 (.lb.lb-video .lbedge)",
      ".lb.lb-video .lbedge{" in HTML and "+ 56px), 18%)" in HTML and "+ 48px), 18%)" in HTML)
check("상단 바·하단 바 실제 높이를 재어 --lbtop/--lbbot 에 넣는다 (syncLBVideoBox)",
      "function syncLBVideoBox()" in HTML and 'setProperty("--lbtop"' in HTML and
      'setProperty("--lbbot"' in HTML)
check("영상 열 때 두 곳 + 화면 크기 바뀔 때 다시 잰다",
      HTML.count("syncLBVideoBox();") >= 3 and
      'addEventListener("resize", function(){ if (state.lbOpen) syncLBVideoBox(); })' in HTML)

print()
print("[18] 🎙 인터뷰 게시판 — 전체·영상 인터뷰·서면 인터뷰 (2026-12-13)")
IV = DATA.get("interviews") or []
IV_VIDEO = [i for i in IV if i.get("kind") == "video"]
IV_TEXT = [i for i in IV if (i.get("kind") or "text") == "text"]
IV_QA = sum(len(i.get("qa") or []) for i in IV)
IV_SORTED = sorted(IV, key=lambda it: it["date"], reverse=True)
IV_VIDEO_SORTED = sorted(IV_VIDEO, key=lambda it: it["date"], reverse=True)
check("interviews %d편 (영상 %d · 서면 %d) · Q&A %d개" % (len(IV), len(IV_VIDEO), len(IV_TEXT), IV_QA),
      len(IV) == 6 and len(IV_VIDEO) == 4 and len(IV_TEXT) == 2 and IV_QA == 29,
      (len(IV), len(IV_VIDEO), len(IV_TEXT), IV_QA))
check("인터뷰 탭은 게시판 목록 (ivlist · 줄 %d개)" % len(IV),
      result["ivBoard"] is True and result["ivRows"] == len(IV), (result["ivBoard"], result["ivRows"]))
check("목록 제목 = 매체 이름 (%s)" % IV_SORTED[0]["outlet"], result["ivTitle"] == IV_SORTED[0]["outlet"], result["ivTitle"])
check("줄마다 날짜·편수 표기 붙음", result["ivDates"] == len(IV) and result["ivQn"] == len(IV),
      (result["ivDates"], result["ivQn"]))
check("영상 인터뷰 줄에만 ▶ 영상 배지 (%d개)" % len(IV_VIDEO), result["ivKindBadge"] == len(IV_VIDEO),
      result["ivKindBadge"])
check("서브 탭 = 전체·영상 인터뷰·서면 인터뷰 (편수 포함)",
      result["ivSubChips"] == "all:전체:%d:true|video:영상 인터뷰:%d:false|text:서면 인터뷰:%d:false"
      % (len(IV), len(IV_VIDEO), len(IV_TEXT)), result["ivSubChips"])
check("인터뷰 칩이 선택 표시", result["ivChipPressed"] is True)
check("정보줄 = 편수·질문 수", ("<b>%d</b>편 인터뷰" % len(IV)) in result["ivInfo"] and
      ("질문 <b>%d</b>개" % IV_QA) in result["ivInfo"], result["ivInfo"])
check("제목(매체)을 누르면 본문이 열림", result["ivOpenShown"] is True)
check("본문 헤더 = 매체·호수", IV_SORTED[0]["outlet"] in result["ivMediaHead"], result["ivMediaHead"])
check("본문에 원문 링크", result["ivLink"].startswith("https://"), result["ivLink"])
check("본문에 undefined/NaN 없음", result["ivBad"] is False)
check("닫기 → 목록으로", result["ivClosed"] is True)
check("영상 인터뷰 탭 = %d줄 · 모두 ▶ 배지 · 탭 선택 표시" % len(IV_VIDEO),
      result["ivVidRows"] == len(IV_VIDEO) and result["ivVidBadges"] == len(IV_VIDEO)
      and result["ivVidPressed"] == 1,
      (result["ivVidRows"], result["ivVidBadges"], result["ivVidPressed"]))
check("영상 탭 정보줄 = %d편" % len(IV_VIDEO), ("<b>%d</b>편 인터뷰" % len(IV_VIDEO)) in result["ivVidInfo"],
      result["ivVidInfo"])
check("영상 인터뷰 본문에 유튜브 임베드 iframe (SOHU KOREA)",
      result["ivVidFrame"].startswith("https://www.youtube.com/embed/"), result["ivVidFrame"])
check("인스타 릴스 영상 인터뷰(MMM)는 임베드 대신 원문 링크 상자",
      result["ivIgFrame"] == 0 and result["ivIgLinkBox"] == 1,
      (result["ivIgFrame"], result["ivIgLinkBox"]))
check("영상 인터뷰 본문 = 영상 길이 · 글로 옮긴 Q&A 없음 안내", result["ivVidDur"] == 1 and result["ivVidQmarks"] == 0)
check("영상 인터뷰 본문에 원문 링크", result["ivVidLink"].startswith("https://"), result["ivVidLink"])
check("영상 인터뷰 본문에 undefined 없음", result["ivVidBad"] is False)
check("서면 인터뷰 탭 = %d줄 · ▶ 배지 없음 · 탭 선택 표시" % len(IV_TEXT),
      result["ivTextRows"] == len(IV_TEXT) and result["ivTextBadges"] == 0 and result["ivTextPressed"] == 1,
      (result["ivTextRows"], result["ivTextBadges"], result["ivTextPressed"]))
check("서면 인터뷰 본문 = Q&A 질문 표시 · 영상 없음",
      result["ivTextQmarks"] >= 1 and result["ivTextFrame"] == 0,
      (result["ivTextQmarks"], result["ivTextFrame"]))

print()
print("[18b] 📕 샤오홍슈 탭 서브 탭 — 전체·이미지·영상 (2026-12-13)")
XHS_VIDEO = [e for e in XHS if e.get("kind") == "video" or e.get("videos") or e.get("videoUrl")]
check("샤오홍슈 서브 탭 = 전체·이미지·영상 (%d/%d/%d)" % (len(XHS), len(XHS) - len(XHS_VIDEO), len(XHS_VIDEO)),
      result["xhsSubChips"] == "all:전체:%d:true|image:이미지:%d:false|video:영상:%d:false"
      % (len(XHS), len(XHS) - len(XHS_VIDEO), len(XHS_VIDEO)), result["xhsSubChips"])
check("전체 = 41박스", result["xhsRowsAll"] == len(XHS), result["xhsRowsAll"])
check("이미지 = 사진 글 %d박스 · 탭 선택 표시" % (len(XHS) - len(XHS_VIDEO)),
      result["xhsRowsImage"] == len(XHS) - len(XHS_VIDEO) and result["xhsImageSub"] == 1,
      (result["xhsRowsImage"], result["xhsImageSub"]))
check("영상 = 영상 글 %d박스" % len(XHS_VIDEO), result["xhsRowsVideo"] == len(XHS_VIDEO), result["xhsRowsVideo"])
check("영상 탭 박스마다 영상 표기", result["xhsVideoWord"] >= len(XHS_VIDEO), result["xhsVideoWord"])
check("전체로 돌아오면 41박스", result["xhsRowsBack"] == len(XHS))
check("다른 탭에서는 서브 탭이 숨는다 (전체보기·웨이보)",
      result["subOnAll"] is True and result["subOnWeibo"] is True and result["subOnAllHtml"] == "",
      (result["subOnAll"], result["subOnWeibo"]))
check("사진 전체·타임라인 화면에서는 서브 탭 숨김",
      result["subOnGallery"] is True and result["subOnRoute"] is True,
      (result["subOnGallery"], result["subOnRoute"]))

print()
print("[19] 사진 칸의 무관한 영상 링크 제거 — 모든 글")
check("묶음(%s) 사진 칸 라이트박스가 열림" % mix_post["id"], result.get("mixLbOpen") is True)
check("사진 칸에 '▶ 영상 보기' 버튼 없음", result.get("mixLbPhotoPlay") == 0, result.get("mixLbPhotoPlay"))
check("사진 칸 링크에 영상·.mp4 없음",
      result.get("mixLbPhotoVideoWord") is False and result.get("mixLbPhotoMp4") is False,
      result.get("mixLbPhotoLinks"))
check("사진 칸 게시물 상세 링크에도 영상 없음", result.get("mixPostPhotoVideoWord") is False,
      result.get("mixPostLinks"))
check("사진 칸에는 사진·원문 링크는 남음", result.get("mixLbPhotoKeepsPhoto") is True,
      result.get("mixLbPhotoLinks"))
check("사진 칸은 사진으로 열림 (영상 프레임 없음)",
      result.get("mixLbPhotoFrame") == "" and str(result.get("mixLbPhotoImg") or "").startswith("assets/"),
      (result.get("mixLbPhotoImg"), result.get("mixLbPhotoFrame")))
check("사진 칸 정보줄은 사진으로 표기",
      "사진" in str(result.get("mixLbPhotoMeta") or "") and "· 영상" not in str(result.get("mixLbPhotoMeta") or ""),
      result.get("mixLbPhotoMeta"))
check("라이트박스 닫으면 상세로 돌아옴", result.get("mixLbClosed") is True and result.get("mixPostStillOpen") is True)
check("상세까지 닫힘", result.get("mixPostClosed") is True)
check("같은 묶음의 영상 칸은 재생 버튼 유지", result.get("mixVidPostPlay") is True)
check("영상 칸 라이트박스에 영상 링크·재생 유지",
      result.get("mixVidLbPlay") >= 1 and "영상" in str(result.get("mixVidLbLinks") or ""),
      (result.get("mixVidLbPlay"), str(result.get("mixVidLbLinks") or "")[:120]))
check("순수 영상 게시물(%s)도 재생 버튼 유지" % vid_post["id"],
      result.get("vidPostPlay") is True and result.get("vidLbPlay") >= 1,
      (result.get("vidPostPlay"), result.get("vidLbPlay")))
check("테스트 끝 상태 = 모든 창 닫힘", result.get("endPostClosed") is True)

print()
print("[20] 게시글마다 본체 영상 한 편 — 연관 영상 붙이지 않음 (2026-12-09)")
SERIES_OK = {"2026-11-20-mtn-airport", "2026-12-02-rebirth-exhibit-media-day",
             "2026-12-05-mtn-star-jikcam-shorts",
             "2026-09-30-paris-departure-videos"}   # 출국길 1·2편, 행사 탭에서 주제별로 합친 박스
multi_vid = [e["id"] for e in ALL if len(set(yt_ids(e))) > 1 and e["id"] not in SERIES_OK]
check("유튜브 영상이 2편 이상 달린 게시글 0건 (시리즈 기록 제외)", multi_vid == [], multi_vid[:6])
ma = [e for e in ALL if e["id"] == "2026-11-20-mtn-airport"]
check("MTN STAR 출국길 = 시리즈 2편 유지",
      ma and len(ma[0]["links"]) == 2 and len(ma[0]["thumbs"]) == 2, ma and len(ma[0]["links"]))

print()
print("[18c] 🕒 18번 파리 패션위크 정거장 · 🎬 브이로그 제목 (2026-12-13)")
ST18 = [st for st in RST if st["n"] == 18][0]
check("18번 정거장 대표 사진 = 발렌티노 현장 컷", ST18.get("thumb") == "assets/2026-10-04-paris-press-reels-02.jpg"
      and asset_ok(ST18["thumb"]), ST18.get("thumb"))
PARIS = [e for e in ALL if e["id"] == "2026-10-04-paris-press-reels"]
check("파리 매체 박스가 18번 정거장에 붙음 (랑방·발렌티노·출국 3박스)",
      len(PARIS) == 1 and 18 in (PARIS[0].get("stations") or []) and PARIS[0]["platform"] == "promo"
      and len(PARIS[0]["thumbs"]) == 3 and all(asset_ok(t) for t in PARIS[0]["thumbs"]),
      PARIS and PARIS[0].get("stations"))
check("매체 카드마다 원문 링크·작성일·설명",
      len(PARIS[0]["shotLinks"]) == 3 and len(PARIS[0]["thumbDates"]) == 3 and
      len(PARIS[0]["thumbNotes"]) == 3 and
      all(g[0]["url"].startswith("https://www.instagram.com/reel/") for g in PARIS[0]["shotLinks"][:2]) and
      PARIS[0]["shotLinks"][2][0]["url"].startswith("https://www.youtube.com/watch?v="))
# 2026-12-14: 파리 패션위크 공식 영상 — 랑방·출국 박스가 18번 정거장에 함께 붙는다.
LANVIN = [e for e in ALL if e["id"] == "2026-10-02-lanvin-pfw-videos"]
DEPART = [e for e in ALL if e["id"] == "2026-09-30-paris-departure-videos"]
check("파리 패션위크 랑방 박스 — 영상 2편·18번 정거장",
      len(LANVIN) == 1 and LANVIN[0]["platform"] == "promo" and LANVIN[0].get("merged") is True
      and len(tl(LANVIN[0])) == 2 and 18 in (LANVIN[0].get("stations") or []),
      LANVIN and LANVIN[0].get("stations"))
check("파리 패션위크 출국 박스 — 방송 3사+뉴소스 영상 4편·18번 정거장·포스터 assets",
      len(DEPART) == 1 and DEPART[0]["platform"] == "promo" and DEPART[0].get("merged") is True
      and len(tl(DEPART[0])) == 4 and 18 in (DEPART[0].get("stations") or [])
      and all(asset_ok(t) for t in DEPART[0]["thumbs"]),
      (DEPART and len(tl(DEPART[0])), DEPART and DEPART[0].get("stations")))
PLACES = ("서울", "마카오", "방콕", "홍콩", "호찌민", "아시아")
no_place = [e["title"] for e in BEHIND if not any(p in e["title"] for p in PLACES)]
check("브이로그 %d건 모두 제목에 나라·팬미팅명이 있음" % len(BEHIND), no_place == [], no_place)

print()
print("[21] 📢 행사 탭 — 같은 주제·같은 날짜는 1박스로 (2026-12-12)")
MERGED = [e for e in PROMO if e.get("merged")]
WANT_MERGED = {"2026-10-02-lanvin-pfw-videos": 2, "2026-09-30-paris-departure-videos": 4,
               "2026-10-04-paris-press-reels": 3, "2026-12-08-mlb-myeongdong-reels": 7,
               "2026-12-03-promo-rebirth-exhibition": 38,
               "2026-12-05-mtn-star-jikcam-shorts": 2, "2026-12-11-guangzhou-fansign": 23,
               "2026-11-15-dpdp-yangzhou-event": 8}
check("행사 탭에 합친 박스 %d개 — 10.02 랑방·09.30 파리 출국·10.04 발렌티노·12.08 MLB·12.02~03 사진전(미디어데이·개막·QR)·12.05 MTN·12.11 광저우·11.15 DPDP" % len(MERGED),
      {e["id"] for e in MERGED} == set(WANT_MERGED), sorted(e["id"] for e in MERGED))
check("합친 박스마다 카드 수 = 원본 게시물의 사진·영상 합",
      {e["id"]: len(tl(e)) for e in MERGED} == WANT_MERGED,
      {e["id"]: len(tl(e)) for e in MERGED})
for e in MERGED:
    th = tl(e)
    tag = e["id"]
    ok_len = (len(e.get("thumbMedia") or []) == len(th) == len(e.get("thumbTitles") or [])
              == len(e.get("shotLinks") or []))
    ok_file = all(asset_ok(t) for t in th)
    ok_links = all(len(g) and all(l.get("label") and str(l.get("url", "")).startswith("http") for l in g)
                   for g in e.get("shotLinks") or [])
    ok_vid = all(vd.get("thumb") in th for vd in e.get("videos") or [])
    ok_title = all(t.strip() for t in e.get("thumbTitles") or [])
    check("%s — 카드 %d장: 매체·제목·원문 링크가 카드마다 있고 썸네일 파일도 있음" % (tag, len(th)),
          ok_len and ok_file and ok_links and ok_vid and ok_title,
          (ok_len, ok_file, ok_links, ok_vid, ok_title))
MLB = [e for e in MERGED if e["id"] == "2026-12-08-mlb-myeongdong-reels"][0]
check("12.08 MLB 박스 = 영상 7편 · 매체 3곳 (엠엠엠 2 · 패스트페이퍼 3 · 셀패진 2)",
      len(MLB.get("videos") or []) == 7 and
      MLB["thumbMedia"].count("엠엠엠 매거진") == 2 and MLB["thumbMedia"].count("패스트페이퍼") == 3 and
      MLB["thumbMedia"].count("셀패진") == 2, MLB["thumbMedia"])
check("12.08 MLB 박스 머리 = [행사] 12.08 · MLB 명동 플래그십 스토어 오픈 행사 — 매체 릴스 모음 · 영상 7편 · 옆으로 →",
      "MLB 명동 플래그십 스토어 오픈 행사 — 매체 릴스 모음" in result["promoHtml"] and
      '<i class="pboxdate">12.08</i>' in result["promoHtml"] and
      result["promoHtml"].count("영상 7편 · 옆으로 →") >= 1,
      (result["promoHtml"].count("영상 7편 · 옆으로 →"),))
check("광저우 통합 박스 머리 = 12.11~13 · 출국·현장·귀국 · 사진 8장 · 영상 15편 (폰에서 한 줄)",
      '<i class="pboxdate">12.11~13</i>' in result["promoHtml"] and
      "MLB China 광저우 팬미팅 — 출국 · 현장 · 귀국" in result["promoHtml"] and
      result["promoHtml"].count("사진 8장 · 영상 15편 · 옆으로 →") >= 1,
      (result["promoHtml"].count("12.11~13"), result["promoHtml"].count("영상 15편")))
check("행사 탭 = 1열 풀폭 박스 %d개 (합친 박스 포함, 다른 플랫폼 안 섞임)" % len(PROMO),
      result["promoTiles"] == len(PROMO) and result["promoViolations"] == 0,
      (result["promoTiles"], len(PROMO)))
SNACK = [e for e in AMB if e.get("brand") == "SnackPaper"]
SNACK_CARDS = [t for e in SNACK for t in (e.get("thumbTitles") or [])]
check("스낵페이퍼 Summer Romance 9장은 새 SnackPaper 사진 박스에 합쳐지고, 중복 2장을 뺀 58장만 남음",
      len(SNACK) == 4 and sum(len(tl(e)) for e in SNACK) == 58 and
      sum(1 for t in SNACK_CARDS if t.startswith("SnackPaper — Summer Romance｜내가 영원히")) == 8 and
      [sum(1 for t in (e.get("thumbTitles") or []) if t.startswith("SnackPaper — Summer Romance｜내가 영원히")) for e in sorted(SNACK, key=lambda x: x.get("boxSeq") or 0)] == [0, 0, 8, 0],
      (len(SNACK), sum(len(tl(e)) for e in SNACK), SNACK_CARDS[:2]))

print()
print("[23] ✨ 앰배서더 — 브랜드마다 사진 박스(15장 이하) + 영상 박스로 분리 (2026-12-12)")
AMB_WANT = {
    "2026-12-09-bioe-ambassador-photo-1": ("Bio-E", 15, 0),
    "2026-12-09-bioe-ambassador-photo-2": ("Bio-E", 15, 0),
    "2026-12-09-bioe-ambassador-photo-3": ("Bio-E", 8, 0),
    "2026-12-09-bioe-ambassador-video": ("Bio-E", 12, 12),
    "2026-12-08-mlb-korea-ambassador-photo": ("MLB Korea", 8, 0),
    "2026-12-08-mlb-korea-ambassador-video": ("MLB Korea", 1, 1),
    "2026-12-08-mlb-china-ambassador-photo-1": ("MLB China", 15, 0),
    "2026-12-08-mlb-china-ambassador-photo-2": ("MLB China", 5, 0),
    "2026-12-08-mlb-china-ambassador-video": ("MLB China", 3, 3),
    "2026-12-12-oksy-ambassador-all": ("OKSY", 11, 3),
    "2026-11-17-intoyou-ambassador-photo-1": ("INTO YOU", 14, 0),
    "2026-11-17-intoyou-ambassador-photo-2": ("INTO YOU", 14, 0),
    "2026-11-17-intoyou-ambassador-video": ("INTO YOU", 5, 5),
    "2026-11-19-dpdp-ambassador-photo-1": ("DPDP", 15, 0),
    "2026-11-19-dpdp-ambassador-photo-2": ("DPDP", 15, 0),
    "2026-11-19-dpdp-ambassador-photo-3": ("DPDP", 11, 0),
    "2026-11-19-dpdp-ambassador-video": ("DPDP", 8, 8),
    "2026-12-04-vaseline-ambassador-photo-1": ("바세린", 15, 0),
    "2026-12-04-vaseline-ambassador-photo-2": ("바세린", 9, 0),
    "2026-12-04-vaseline-ambassador-video": ("바세린", 9, 9),
    "2026-08-26-kimtrue-ambassador-photo-1": ("KIMTRUE且初", 15, 0),
    "2026-08-26-kimtrue-ambassador-photo-2": ("KIMTRUE且初", 14, 0),
    "2026-08-26-kimtrue-ambassador-photo-3": ("KIMTRUE且初", 5, 0),
    "2026-08-26-kimtrue-ambassador-video": ("KIMTRUE且初", 7, 7),
    "2026-12-13-ongredients-ambassador-photo-1": ("Ongredients", 15, 0),
    "2026-12-13-ongredients-ambassador-photo-2": ("Ongredients", 15, 0),
    "2026-12-13-ongredients-ambassador-photo-3": ("Ongredients", 5, 0),
    "2026-12-13-ongredients-ambassador-video": ("Ongredients", 5, 5),
    "2026-12-13-plug-in-pet-ambassador-photo-1": ("PLUG-IN PET", 14, 0),
    "2026-12-13-plug-in-pet-ambassador-photo-2": ("PLUG-IN PET", 2, 0),
    "2026-12-13-plug-in-pet-ambassador-video": ("PLUG-IN PET", 2, 2),
    "2026-12-13-serova-ambassador-photo-1": ("SEROVA", 7, 0),
    "2026-12-13-serova-ambassador-video": ("SEROVA", 4, 4),
    "2026-12-13-sisley-paris-ambassador-video": ("Sisley Paris", 2, 2),
    "2026-12-13-snackpaper-ambassador-photo-1": ("SnackPaper", 15, 0),
    "2026-12-13-snackpaper-ambassador-photo-2": ("SnackPaper", 15, 0),
    "2026-12-13-snackpaper-ambassador-photo-3": ("SnackPaper", 15, 0),
    "2026-12-13-snackpaper-ambassador-photo-4": ("SnackPaper", 13, 0),
}
AMB_MERGED = {e["id"]: e for e in AMB if e.get("merged")}
check("앰배서더에 나눈 박스 %d개 — Bio-E 4·MLB Korea 2·MLB China 3·OKSY·바세린 3·KIMTRUE 4·INTO YOU 5·DPDP 4" % len(AMB_WANT),
      set(AMB_WANT) <= set(AMB_MERGED), sorted(set(AMB_WANT) - set(AMB_MERGED)))
_SPLIT = {k: v for k, v in AMB_WANT.items() if "-photo-" in k or "-video" in k}
check("사진 박스는 모두 15장 이하 · 영상 카드 없음 / 영상 박스는 영상 카드만",
      all((len(tl(AMB_MERGED[k])) <= 15 and sum(1 for i in range(len(tl(AMB_MERGED[k])))
                                               if video_of_thumb(AMB_MERGED[k], i)) == 0)
          if v == 0 else
          (sum(1 for i in range(len(tl(AMB_MERGED[k]))) if video_of_thumb(AMB_MERGED[k], i)) == len(tl(AMB_MERGED[k])))
          for k, (b, c, v) in _SPLIT.items()),
      {k: (len(tl(AMB_MERGED[k])), sum(1 for i in range(len(tl(AMB_MERGED[k]))) if video_of_thumb(AMB_MERGED[k], i)))
       for k in AMB_WANT if k in AMB_MERGED})
BRAND_WANT = {"Bio-E": (50, 12), "MLB Korea": (9, 1), "MLB China": (23, 3), "OKSY": (11, 3), "DPDP": (49, 8),
              "INTO YOU": (33, 5), "바세린": (33, 9), "KIMTRUE且初": (41, 7), "SnackPaper": (58, 0),
              "Ongredients": (40, 5), "PLUG-IN PET": (18, 2), "SEROVA": (12, 5), "Sisley Paris": (2, 2)}
_got = {}
for e in AMB:
    g = _got.setdefault(e["brand"], [0, 0])
    g[0] += len(tl(e))
    g[1] += len(e.get("videos") or [])
check("브랜드별 카드·영상 합 = 원본 게시물 합 (Bio-E 50·12, MLB Korea/China 9·1 + 23·3, 바세린 33·9, 킴트루 42·7, INTO YOU 33·5, DPDP 49·8 · SEROVA 12·5)",
      {k: tuple(v) for k, v in _got.items()} == BRAND_WANT, _got)
SEROVA_LIVE = [e for e in AMB if e["id"] == "2026-10-08-live-0pLLSKZxGHM"]
ST19 = [st for st in RST if st["n"] == 19][0]
check("10-08 SEROVA 라이브(0pLLSKZxGHM)는 ✨ 앰배서더 SEROVA 박스로 — 🔴 라이브 탭엔 없음 · 타임라인 19번(SEROVA 2.0 안경 광고)에 붙음",
      len(SEROVA_LIVE) == 1 and
      SEROVA_LIVE[0].get("brand") == "SEROVA" and SEROVA_LIVE[0].get("stations") == [19] and
      SEROVA_LIVE[0].get("tags") == ["SEROVA", "앰배서더"] and
      SEROVA_LIVE[0]["title"] == "SEROVA 라이브 방송 — 10/8 김윤식·박시우 (30분 37초)" and
      not any(e["id"] == "2026-10-08-live-0pLLSKZxGHM" for e in LIVE) and
      "2026-10-08-live-0pLLSKZxGHM" in {x["id"] for x in route_rows(ST19)},
      [e["id"] for e in LIVE][:2])
check("박스마다 브랜드·카드·영상 수", 
      {k: (AMB_MERGED[k].get("brand"), len(tl(AMB_MERGED[k])), len(AMB_MERGED[k].get("videos") or []))
       for k in AMB_WANT} == {k: (b, c, v) for k, (b, c, v) in AMB_WANT.items()},
      {k: (AMB_MERGED[k].get("brand"), len(tl(AMB_MERGED[k])), len(AMB_MERGED[k].get("videos") or [])) for k in AMB_WANT})
for e in AMB_MERGED.values():
    th, tag = tl(e), e["id"]
    ok_len = (len(e.get("thumbMedia") or []) == len(th) == len(e.get("thumbTitles") or [])
              == len(e.get("thumbDates") or []) == len(e.get("thumbTimes") or [])
              == len(e.get("thumbNotes") or []) == len(e.get("shotLinks") or []))
    ok_file = all(asset_ok(t) for t in th)
    ok_links = all(len(g) and all(l.get("label") and str(l.get("url") or "").startswith("http") for l in g)
                   for g in e.get("shotLinks") or [])
    ok_vid = all(vd.get("thumb") in th for vd in e.get("videos") or [])
    ok_date = bool(e.get("dateFrom")) and all(
        re.match(r"^\d{4}-\d{2}-\d{2}$", d) and e["dateFrom"] <= d <= e["date"] for d in e.get("thumbDates") or [])
    ok_note = all(len(n) > 20 for n in e.get("thumbNotes") or [])
    check("%s — 카드 %d장: 작성일·제목·매체·설명·원문 링크가 카드마다 있고 썸네일 파일도 있음" % (tag, len(th)),
          ok_len and ok_file and ok_links and ok_vid and ok_date and ok_note,
          (ok_len, ok_file, ok_links, ok_vid, ok_date, ok_note))
SRC_RE = re.compile(r"rednote\.com/discovery/item|instagram\.com/(?:reel|p)/")
for brand in ("Bio-E", "MLB Korea", "MLB China", "바세린", "KIMTRUE且初", "INTO YOU", "DPDP",
              "Ongredients", "PLUG-IN PET", "SEROVA", "Sisley Paris", "SnackPaper"):
    boxes = [e for e in AMB if e.get("brand") == brand]
    got = {l["url"].split("?")[0] for e in boxes for g in e.get("shotLinks") or [] for l in g if SRC_RE.search(l["url"])}
    check("%s — 카드마다 원문 주소가 남아 있음 (연결된 원문 %d개)" % (brand, len(got)),
          len(got) >= 2 and len(got) >= min(5, len(boxes)), len(got))
check("카드마다 작성 시각도 남아 있음 (Bio-E 사진 박스 1번째 카드 = 12-09 11:00 게시물)",
      AMB_MERGED["2026-12-09-bioe-ambassador-photo-1"]["thumbTimes"][0] == "11:00" and
      AMB_MERGED["2026-12-09-bioe-ambassador-photo-1"]["thumbDates"][0] == "2026-12-09",
      (AMB_MERGED["2026-12-09-bioe-ambassador-photo-1"]["thumbTimes"][:3],
       AMB_MERGED["2026-12-09-bioe-ambassador-photo-1"]["thumbDates"][:3]))
check("Bio-E 사진 박스 1번째 카드 크게 보기 — 머리 날짜·시각이 그 카드의 12.09 11:00 으로",
      "11:00" in result.get("bioeLbCap", "") and "12.09" in result.get("bioeLbCap", "") and
      "轻养" in result.get("bioeLbSum", ""), (result.get("bioeLbCap"), result.get("bioeLbSum", "")[:40]))
check("Bio-E 사진 박스 2번째 카드 = 12.08 12:00 게시물 — 그 카드의 날짜로 바뀜",
      "12:00" in result.get("bioeLbCap2", "") and "12.08" in result.get("bioeLbCap2", "") and
      "11:00" not in result.get("bioeLbCap2", ""), (result.get("bioeLbCap2"), result.get("bioeLbSum2", "")[:40]))
check("Bio-E 사진 박스 게시물 상세 — 카드를 넘기면 날짜·원문 링크도 그 카드 것 (6b17c7e4 → 6b16555b)",
      result["bioePostOpen"] is True and "11:00" in result["bioePostDate1"] and
      "12:00" in result["bioePostDate2"] and
      "6b17c7e4" in result["bioePostLinks1"] and "6b16555b" in result["bioePostLinks2"] and
      "6b16555b" not in result["bioePostLinks1"] and "6b17c7e4" not in result["bioePostLinks2"],
      (result["bioePostDate1"], result["bioePostDate2"],
       result["bioePostLinks1"][-160:], result["bioePostLinks2"][-160:]))
check("Bio-E 이름표 기간 = 2026.10.22 ~ 2026.12.09 (박스 4개를 합친 기간)",
      "2026.10.22 ~ 2026.12.09" in result["ambHtml"], result["ambHtml"][:0])
check("타임라인 정거장 연결 유지 — Bio-E 4박스는 25·36, MLB Korea/China 5박스는 23·30·33, OKSY는 38",
      all(AMB_MERGED[k].get("stations") == [25, 36] for k in AMB_WANT if k.startswith("2026-12-09-bioe")) and
      all(AMB_MERGED[k].get("stations") == [23, 30, 33] for k in AMB_WANT if k.startswith("2026-12-08-mlb")) and
      AMB_MERGED["2026-12-12-oksy-ambassador-all"].get("stations") == [38] and
      all("2026-12-09-bioe-ambassador-photo-1" in {x["id"] for x in route_rows(st)} for st in RST if st["n"] in (25, 36)) and
      all("2026-12-08-mlb-china-ambassador-photo-1" in {x["id"] for x in route_rows(st)} for st in RST if st["n"] in (23, 30, 33)),
      sorted({k: AMB_MERGED[k].get("stations") for k in AMB_WANT}.items())[:3])
def _box_pos(sub):
    return next((i for i, t in enumerate(result["ambTitles"]) if sub in t), -1)


check("INTO YOU·DPDP 박스도 타임라인 정거장에 붙음 — INTO YOU는 11·24, DPDP는 16",
      all(AMB_MERGED[k].get("stations") == [11, 24] for k in AMB_WANT if k.startswith("2026-11-17-intoyou")) and
      all(AMB_MERGED[k].get("stations") == [16] for k in AMB_WANT if k.startswith("2026-11-19-dpdp")) and
      all({x["id"] for x in route_rows(st)} & set(AMB_WANT) for st in RST if st["n"] in (11, 16, 24)),
      [st["n"] for st in RST if st["n"] in (11, 16, 24) and not ({x["id"] for x in route_rows(st)} & set(AMB_WANT))])
check("박스 순서 = 사진 (1/3) → (2/3) → (3/3) → 영상 (boxSeq · 번호가 끊기지 않음)",
      -1 < _box_pos("Bio-E 아오바이이 — 공식 화보·사진 (1/3)") < _box_pos("Bio-E 아오바이이 — 공식 화보·사진 (2/3)")
      < _box_pos("Bio-E 아오바이이 — 공식 화보·사진 (3/3)") < _box_pos("Bio-E 아오바이이 — 공식 영상 모음") and
      -1 < _box_pos("KIMTRUE且初 — 공식 화보·사진 (1/3)") < _box_pos("KIMTRUE且初 — 공식 화보·사진 (2/3)")
      < _box_pos("KIMTRUE且初 — 공식 화보·사진 (3/3)") < _box_pos("KIMTRUE且初 — 공식 영상 모음") and
      -1 < _box_pos("바세린 — 공식 화보·사진 (1/2)") < _box_pos("바세린 — 공식 화보·사진 (2/2)")
      < _box_pos("바세린 — 공식 영상 모음") and
      -1 < _box_pos("[MLB Korea] 명동 스토어 윈터 컬렉션 — 공식 사진") < _box_pos("[MLB Korea] 명동 스토어 예고 릴스 — 공식 영상") and
      -1 < _box_pos("INTO YOU — 공식 화보·사진 (1/2)") < _box_pos("INTO YOU — 공식 화보·사진 (2/2)") < _box_pos("INTO YOU — 공식 영상 모음") and
      -1 < _box_pos("DPDP — 공식 화보·사진 (1/3)") < _box_pos("DPDP — 공식 화보·사진 (3/3)") < _box_pos("DPDP — 공식 영상 모음"),
      [result["ambTitles"].index(t) if t in result["ambTitles"] else -1 for t in []])
check("Bio-E 사진 박스 첫 카드를 열면 그 카드의 날짜·제목·설명·원문 링크가 나온다",
      result["bioeLbOpen"] is True and "12.09" in result["bioeLbCap"] and
      "轻养" in result["bioeLbTitle"] and "轻养" in result["bioeLbSum"] and
      ("샤오홍슈 원문" in result["bioeLbLinks"]),
      (result["bioeLbOpen"], result["bioeLbCap"], result["bioeLbTitle"][:40], result["bioeLbSum"][:40]))

print("[24] 🏮 웨이디안 공식 탭 + 카드 썸네일 날짜 배지 (2026-12-12)")
WEI = [e for e in POSTS if e["platform"] == "weidian"]
WEI_BOX = [e for e in WEI if e["id"] == "2026-12-12-weidian-ambassador-all"]
NEW_WEI = [e for e in WEI if e["id"] != "2026-12-12-weidian-ambassador-all"]
check("웨이디안 탭 = 시우 게시물 27건 + 콜라보 박스 1개(카드 5장) = 28건 (앰배서더에서 빠짐)",
      len(WEI) == 28 and len(WEI_BOX) == 1 and len(tl(WEI_BOX[0])) == 5 and
      len(NEW_WEI) == 27 and
      not any(e.get("brand") == "웨이디안" for e in AMB), [e["id"] for e in WEI])
check("웨이디안 27건 = 사진 21 · 영상 6 · 2026-08-08 ~ 2026-12-26 · '空降' 답글 8개 글 43개",
      sum(1 for e in NEW_WEI if e["kind"] == "video") == 6 and
      sum(1 for e in NEW_WEI if e["kind"] == "photo") == 21 and
      min(e["date"] for e in NEW_WEI) == "2026-08-08" and
      max(e["date"] for e in NEW_WEI) == "2026-12-26" and
      sum(1 for e in NEW_WEI if "‘空降’ 답글" in (e.get("summary") or "")) == 8 and
      sum((e.get("summary") or "").count(" → 시우: ") for e in NEW_WEI) == 43,
      (len(NEW_WEI), sum((e.get("summary") or "").count(" → 시우: ") for e in NEW_WEI)))
check("platforms 순서 = 앰배서더 다음·라이브 앞에 웨이디안(🏮)",
      [p["id"] for p in DATA["platforms"]][8:11] == ["ambassador", "weidian", "live"] and
      PLABEL.get("weidian") == "웨이디안" and
      [p for p in DATA["platforms"] if p["id"] == "weidian"][0].get("emoji") == "🏮",
      [p["id"] for p in DATA["platforms"]][:10])
check("웨이디안 탭 내용 = 수첩·다이어리 기프트박스(11.14) + 더플코트 셀카(12.12)",
      sorted(WEI_BOX[0]["thumbDates"]) == ["2026-11-14"] * 4 + ["2026-12-12"], WEI_BOX[0]["thumbDates"])
check("카드 썸네일 날짜 배지 — .rmdate 스타일 + 카드마다 MM.DD",
      ".rmcard .rmdate{" in HTML and "function thumbDateBadge(" in HTML and
      "thumbDateBadge(e, i)" in HTML and "thumbDateBadge(e, s.i)" in HTML,
      ".rmdate" in HTML)
check("앰배서더 카드 수 = 날짜 배지 수 (모든 통합 박스 카드에 날짜가 붙음)",
      result["ambDateBadges"] == result["ambTiles"] == sum(len(tl(e)) for e in AMB),
      (result["ambDateBadges"], result["ambTiles"], sum(len(tl(e)) for e in AMB)))

print("[22] 🗑️ 숨기기 — 내 폰에서만 즉시 감추고 목록 복사·되돌리기 (2026-12-12)")
_s1 = json.loads(result["hideStore1"] or "[]")
check("숨기기 전 팬캠 탭에 그 사진이 보임", result["hideStartHasAsset"] is True)
check("상세에서 숨기면 상세가 닫히고 그 사진이 목록에서 즉시 사라짐",
      result["hidePostOpen"] is True and result["hidePostClosed"] is True and
      result["hideAssetGone"] is True and
      result["hideAssetCountAfter"] == result["hideStartShots"] - 1,
      (result["hidePostOpen"], result["hidePostClosed"], result["hideAssetGone"],
       result["hideAssetCountAfter"], result["hideStartShots"]))
check("‘숨긴 1건’ 배지 + localStorage 에 entryId·asset·title·date 로 저장",
      result["hideBarShown"] is True and result["hideCount1"] == "숨긴 1건" and
      len(_s1) == 1 and _s1[0].get("entryId") == HIDE["id"] and
      _s1[0].get("asset") == HIDE_ASSET and _s1[0].get("date") == HIDE["date"] and
      _s1[0].get("title"), (_s1, result["hideCount1"]))
check("목록 복사 = ‘%s’ 머리 + [날짜] entryId / 사진경로" % HIDE_HEAD.rstrip(":"),
      result["hideCopyBox"] is True and
      result["hideCopyText"].startswith(HIDE_HEAD) and
      ("- [%s] %s / %s" % (HIDE["date"], HIDE["id"], HIDE_ASSET)) in result["hideCopyText"],
      result["hideCopyText"][:120])
check("되돌리기 = 저장소를 비우고 사진·배지를 원래대로",
      result["hideBarHiddenAgain"] is True and result["hideStoreEmpty"] == "[]" and
      result["hideRestored"] is True and
      result["hideRestoredCount"] == result["hideStartShots"],
      (result["hideStoreEmpty"], result["hideRestoredCount"], result["hideStartShots"]))
_s2 = json.loads(result["hideStoreAll"] or "[]")
check("사진을 다 숨기면 게시물 카드도 사라짐 (숨긴 %d건 · 마지막은 게시물 전체)" % HIDE_COUNT,
      result["hideCardGone"] is True and result["hideCountAll"] == ("숨긴 %d건" % HIDE_COUNT) and
      len(_s2) == HIDE_COUNT and _s2[-1].get("asset") == "*" and
      sum(1 for it in _s2 if it.get("asset") == "*") == 1,
      (result["hideCountAll"], len(_s2), _s2[-1:] if _s2 else None))
check("되돌리면 카드도 배지도 원래대로",
      result["hideCardBack"] is True and result["hideBadgeOff"] is True)


print()
print("[27] 🍑 말랑콩떡시우 탭 — 칸 자체가 도는 격자 (2026-12-14)")
BOL = plat_list(ALL, "bolppalmuk")
check("말랑콩떡시우 = 짧은 영상 %d편 (X 2 + 샤오홍슈 1)" % len(BOL), len(BOL) == 3, [e["id"] for e in BOL])
check("platforms: bolppalmuk=말랑콩떡시우(🍑), 전체보기 바로 다음(인스타 앞)",
      PLABEL.get("bolppalmuk") == "말랑콩떡시우" and
      [p["id"] for p in DATA["platforms"]][:2] == ["bolppalmuk", "instagram"] and
      [p["id"] for p in DATA["platforms"]][15:17] == ["fan", "press"],
      [p["id"] for p in DATA["platforms"]][:16])
check("말랑콩떡시우 기록은 전체보기에 섞이지 않음 (feed:false)",
      all(e.get("feed") is False for e in BOL) and
      all(e["platform"] != "bolppalmuk" for e in FEED),
      [(e["id"], e.get("feed")) for e in BOL])
check("칸마다 <video autoplay loop muted playsinline> — 정지 썸네일이 아님",
      result["bolVideos"] == len(BOL) and result["bolTiles"] == len(BOL), (result["bolVideos"], result["bolTiles"]))
check("칸이 물고 있는 파일 = GitHub Pages 에 올린 경량 mp4 (assets/)",
      result["bolLoop"] == len(BOL), result["bolLoop"])
check("포스터 그림을 깔아 두어 로딩 중에도 빈칸이 아님", result["bolPoster"] == len(BOL), result["bolPoster"])
check("누르기 전 ‘▶ 재생’ 버튼이 없음 (자동재생 격자)", result["bolNoPlayBtn"] is True)
check("칸을 누르면 크게 보기에서 그 칸의 mp4 를 재생 (Drive iframe 아님)",
      result["bolLbTag"] == "VIDEO" and str(result["bolLbSrc"]).startswith("assets/") and
      str(result["bolLbSrc"]).endswith(".mp4") and result["bolLbControls"] is True,
      (result["bolLbTag"], result["bolLbSrc"], result["bolLbControls"]))
check("크게 보기에 원문(X)·Drive 원본 링크가 붙음",
      "x.com/" in result["bolLbLinks"] and "drive.google.com" in result["bolLbLinks"], result["bolLbLinks"][:200])
check("말랑콩떡시우 탭에서는 달력 숨김", result["bolCalHidden"] is True or result["bolCalHidden"] == "true",
      result["bolCalHidden"])
check("말랑콩떡시우 탭 정보줄 = 3건", "<b>3</b>건" in result["bolInfo"], result["bolInfo"])
check("말랑콩떡시우 화면에 undefined/NaN 없음", result["bolBadHtml"] is False)
check("말랑콩떡시우 칸 = data-shot (크게 보기로 이어짐)", 'data-shot="' in result["bolHtml"] and "boltile" in result["bolHtml"])
check("칸 아래에 제목 글자를 두지 않음 — 목록은 영상만 (2026-12-14 사용자: “제목은 안보였으면 좋겠는데.. 볼빨묵”)",
      "bname" not in result["bolHtml"] and bool(result["bolLbTitle"]),
      ("bname 남음" if "bname" in result["bolHtml"] else "ok", result["bolLbTitle"]))
check("경량 mp4·포스터가 저장소 assets 에 있음",
      all(asset_ok(p) for e in BOL for p in ([e["thumb"]] + [v.get("loopSrc") for v in (e.get("videos") or [])])))
check("말랑콩떡시우 기록마다 Drive 원본 링크 + 올린 곳 원문(X·샤오홍슈)",
      all(any("drive.google.com/file/d/" in l["url"] for l in e["links"]) and
          any("x.com/" in l["url"] or "rednote.com/" in l["url"] or "xhslink.com/" in l["url"] for l in e["links"])
          for e in BOL))

print()
if fails:
    print("실패 %d건: %s" % (len(fails), fails))
    sys.exit(1)
print("QuickJS 로직 검증 전부 통과 — 기록 %d건 · 전체보기 %d개 묶음(사진 %d장) · OFFICE CRUSH %d건 · 잡지 %d건 · 팬미팅 %d건 · 팬캠 %d건 · 기사 %d건 · 전신샷 %d착장"
      % (len(ALL), len(FEED), sum(len(tl(e)) for e in FEED), len(OC), len(MAG), len(FM), len(FAN), len(PRESS), len(LOOKS)))
