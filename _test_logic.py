#!/usr/bin/env python3
"""index.html 의 앱 스크립트를 QuickJS로 실제 실행해 로직을 검증한다.

DOM은 최소 스텁으로 대신하고, 렌더 결과 HTML을 세어 확인한다.
(브라우저 렌더는 배포 후 /siwoo/ 라이브 페이지에서 따로 확인)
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
ENTRIES = DATA["entries"]
MEDIA = [e for e in ENTRIES if e.get("media")]

m = re.search(r"<script>\s*(\(function\(\)\{.*?\}\)\(\);)\s*</script>", HTML, re.S)
if not m:
    sys.exit("앱 스크립트를 찾지 못했습니다")
APP = m.group(1)
if "</script" in APP.lower():
    sys.exit("스크립트에 </script 문자열이 있습니다")

fallback = json.dumps(DATA, ensure_ascii=False, separators=(",", ":"))

_igday_pre = {}
for _e in ENTRIES:
    if _e["platform"] == "instagram":
        _igday_pre.setdefault(_e["date"], []).append(_e)
_newest_bundle_pre = max((k for k, v in _igday_pre.items() if len(v) > 1), default="")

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
  return count(html, '<article class="card"') + count(html, 'class="card igbundle');
}
function count(html, needle){
  var n = 0, i = 0;
  while ((i = html.indexOf(needle, i)) !== -1) { n++; i += needle.length; }
  return n;
}
function tab(v){ for (var i=0;i<__tabs.length;i++) if (__tabs[i].attrs["data-view"]===v) return __tabs[i]; }

var out = {};
""".replace("FALLBACK", repr(fallback)) + APP + r"""

var view = __registry["view"];

/* 1. 타임라인 */
out.cards = countCards(view.innerHTML);
out.days = count(view.innerHTML, '<section class="tlrow');
out.images = count(view.innerHTML, '<img src="assets/');
out.strips = count(view.innerHTML, '<div class="strip"');
out.badges = count(view.innerHTML, '<span class="morebadge"');
out.calCells = count(__registry["cal"].innerHTML, 'class="calcell');
out.calTrip = count(__registry["cal"].innerHTML, 'calcell trip');
out.calLabels = count(__registry["cal"].innerHTML, 'class="ev"');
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
out.firstDate = (view.innerHTML.match(/<span class="d">([^<]*)</) || ["",""])[1].trim();
out.vchip = count(__registry["chips"].innerHTML, 'data-videos=');
out.vbadges = count(view.innerHTML, 'class="vbadge"');
out.playBtns = count(view.innerHTML, 'data-play=');
out.bundleCards = count(view.innerHTML, 'class="card igbundle');
out.subCards = count(view.innerHTML, 'class="card sub"');
out.bundleToggles = count(view.innerHTML, 'data-bundle=');
out.bundleOpen = count(view.innerHTML, 'class="card igbundle open"');
out.bundleClosed = count(view.innerHTML, 'bundle-body" hidden');
out.bundleBody = count(view.innerHTML, 'class="bundle-body"');
out.bundleBall = count(view.innerHTML, 'class="ball"');
out.shotAttrs = count(view.innerHTML, '<div class="simg" data-shot=');
out.shotTotal = count(view.innerHTML, '<div class="simg"');

/* 2. 플랫폼 필터 */
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "instagram"; } }; } } });
out.igCards = countCards(view.innerHTML);
out.igBadges = count(view.innerHTML, '인스타');
var m = view.innerHTML.match(/" style="[^"]*">[^<]*<\/(span)>/);
out.igOnly = view.innerHTML.indexOf(">공식·X<") === -1 && view.innerHTML.indexOf(">기사·행사<") === -1;
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "all"; } }; } } });
out.allCards = countCards(view.innerHTML);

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
out.calLabels = count(__registry["cal"].innerHTML, 'class="ev"');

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
out.ascFirstTitle = (view.innerHTML.match(/<h3>([^<]*)<\/h3>/) || ["",""])[1];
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
count_imgs = count(view.innerHTML, '<img src="assets/');
out.gimages = count_imgs;
out.tabSel = __tabs.map(function(b){ return b.attrs["data-view"] + ":" + b.attrs["aria-selected"]; }).join(",");
__registry["chips"]._h["click"]({ target: { closest: function(){ return { getAttribute: function(){ return "xiaohongshu"; } }; } } });
out.xhsGcards = count(view.innerHTML, 'class="gcard"');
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
out.profileHtmlLen = view.innerHTML.length;

/* 7. 타임라인 복귀 */
__registry["go-timeline"]._h["click"]();
out.backCards = countCards(view.innerHTML);
out.backTab = __tabs[0].attrs["aria-selected"];

/* 8. 타임라인 카드 사진 클릭 → 라이트박스 */
function __closestShot(sel){
  if (sel === "[data-shot]") return { getAttribute: function(){ return "0"; } };
  return null;
}
__registry["view"]._h["click"]({ target: { closest: __closestShot } });
out.lbOpen = __registry["lb"].hidden === false;
out.lbCap = String(__registry["lbcap"].textContent || "");
out.lbFrameHidden = __registry["lbvid"].hidden === true;
out.lbImgSrc = String(__registry["lbimg"].src || "");
__registry["lbclose"]._h["click"]({ stopPropagation: function(){} });
out.lbClosed = __registry["lb"].hidden === true;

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
out.memoCountAfterClear = String(__registry["memocount"].textContent || "");
__registry["memocopy"]._h["click"]({});
out.memoCopyAfterClear = __registry["copybox"].hidden === true;

/* 9. 최신 묶음 카드가 기본으로 펼쳐진채 렌더되는지 */
(function(){
  var nb = __NB__;
  out.newestBundle = nb;
  if (!nb) { out.newestBundleOpen = false; out.newestBundleSubs = 0; return; }
  var tag = 'data-bundlecard="' + nb + '"';
  var i = view.innerHTML.indexOf(tag);
  var j = view.innerHTML.indexOf('data-bundlecard="', i + tag.length);
  var seg = i === -1 ? "" : view.innerHTML.slice(i, j === -1 ? undefined : j);
  out.newestBundleOpen = count(seg, 'class="card igbundle open"') === 1 && seg.indexOf('bundle-body" hidden') === -1;
  out.newestBundleSubs = count(seg, 'class="card sub"');
})();

/* 10. 묶음 카드 제목(bundleTitle) */
out.bundleNames = (function(){
  var parts = view.innerHTML.split('data-bundlecard="');
  var map = {};
  for (var i = 1; i < parts.length; i++) {
    var part = parts[i];
    var key = part.slice(0, part.indexOf('"'));
    var h3 = part.match(/<h3>([^<]*)<\/h3>/);
    map[key] = h3 ? h3[1] : "";
  }
  return map;
})();

JSON.stringify(out);
""".replace("__NB__", json.dumps(_newest_bundle_pre))

ctx = quickjs.Context()
result = json.loads(ctx.eval(harness))

fails = []


def check(name, cond, extra=""):
    print(("  ✓ " if cond else "  ✗ ") + name + ((" — " + str(extra)) if extra and not cond else ""))
    if not cond:
        fails.append(name)


exp_newest = max(e["date"] for e in ENTRIES)
exp_oldest = min(e["date"] for e in ENTRIES)
newest_first = [e for e in ENTRIES if e["date"] == exp_newest][0]["title"]
oldest_first = [e for e in ENTRIES if e["date"] == exp_oldest][-1]["title"]
ig = [e for e in ENTRIES if e["platform"] == "instagram"]
q_hits = [e for e in ENTRIES if "마카오" in json.dumps(e, ensure_ascii=False)]
xhs_media = [e for e in MEDIA if e["platform"] == "xiaohongshu"]


def d(iso):
    return iso[5:7] + "." + iso[8:10]


print("[1] 타임라인 렌더")


def units_of(rows):
    """화면처럼 같은 날 인스타는 한 묶음으로 세는 카드 수"""
    by = {}
    for e in rows:
        by.setdefault(e["date"], []).append(e)
    n = 0
    bundles = 0
    for d, items in by.items():
        ig = [e for e in items if e["platform"] == "instagram"]
        if len(ig) > 1:
            n += len(items) - len(ig) + 1
            bundles += 1
        else:
            n += len(items)
    return n, bundles


exp_units, exp_bundles = units_of(ENTRIES)
check("카드 수 == 기록 수(인스타 날짜별 묶음)", result["cards"] == exp_units, "%s vs %s" % (result["cards"], exp_units))
check("묶음 카드 수", result["bundleCards"] == exp_bundles, "%s vs %s" % (result["bundleCards"], exp_bundles))
check("묶음 카드 기본 펼침(open)", result["bundleOpen"] == exp_bundles, "%s vs %s" % (result["bundleOpen"], exp_bundles))
check("처음 화면에 접힌 묶음 없음", result["bundleClosed"] == 0, result["bundleClosed"])
check("묶음 본문 전부 펼친 채 렌더", result["bundleBody"] == exp_bundles, "%s vs %s" % (result["bundleBody"], exp_bundles))
check("'모두 펼침·접기' 안내 문구", result["bundleBall"] == exp_bundles, "%s vs %s" % (result["bundleBall"], exp_bundles))
check("묶음 안 게시물 전부 렌더", result["subCards"] == sum(1 for d, items in {d: [e for e in ENTRIES if e["date"] == d] for d in {e["date"] for e in ENTRIES}}.items() if len([e for e in items if e["platform"] == "instagram"]) > 1 for e in [i for i in items if i["platform"] == "instagram"]), result["subCards"])
_seg_byday = {}
for _e in ENTRIES:
    if _e["platform"] == "instagram":
        _seg_byday.setdefault(_e["date"], []).append(_e)
_newest_bundle = max((k for k, v in _seg_byday.items() if len(v) > 1), default=None)
check("최신 묶음날 = %s" % _newest_bundle, result["newestBundle"] == _newest_bundle, result["newestBundle"])
check("최신 묶음(%s) 처음부터 펼침" % _newest_bundle, result["newestBundleOpen"] is True)
check("최신 묶음 게시물 %d건 모두 보임" % len(_seg_byday.get(_newest_bundle, [])),
      result["newestBundleSubs"] == len(_seg_byday.get(_newest_bundle, [])), result["newestBundleSubs"])
_exp_names = {}
for _d, _items in _seg_byday.items():
    if len(_items) < 2:
        continue
    _exp = _items[0]["title"]
    for _it in _items:
        if _it.get("bundleTitle"):
            _exp = _it["bundleTitle"]
            break
    _exp_names[_d] = html.unescape(_exp)
_got_names = {k: v for k, v in result["bundleNames"].items()}
check("묶음 제목 = bundleTitle 우선", _got_names == _exp_names,
      {k: (_got_names.get(k), _exp_names.get(k)) for k in _exp_names if _got_names.get(k) != _exp_names.get(k)})
_labelled = [d for d, it in _seg_byday.items() if len(it) > 1 and any(x.get("bundleTitle") for x in it)]
check("두두두 서울 묶음 제목 반영(%s)" % _newest_bundle,
      _got_names.get(_newest_bundle, "").startswith("두두두 서울"), _got_names.get(_newest_bundle))
check("bundleTitle 없는 날은 첫 기록 제목", all(
    _got_names.get(d) == _exp_names.get(d) for d in _exp_names if d not in _labelled), _labelled)
check("날짜 그룹 수", result["days"] == len({e["date"] for e in ENTRIES}), result["days"])
def _tl(e):
    t = list(e.get("thumbs") or [])
    if not t and e.get("thumb"):
        t = [e["thumb"]]
    return t


_byday = {}
for _e in ENTRIES:
    _byday.setdefault(_e["date"], []).append(_e)
_peek = 0
for _d, _items in _byday.items():
    _igs = [x for x in _items if x["platform"] == "instagram"]
    if len(_igs) > 1:
        _peek += min(3, len(_tl(_igs[0])))
exp_tl_imgs = sum(len(_tl(e)) for e in ENTRIES) + _peek
check("타임라인 실제 사진 수", result["images"] == exp_tl_imgs, "%s vs %s" % (result["images"], exp_tl_imgs))
check("가로 슬라이드 스트립", result["strips"] == len([e for e in ENTRIES if (e.get("thumbs") or [])]), result["strips"])
check("+N 배지", result["badges"] == len([e for e in ENTRIES if len(e.get("thumbs") or []) > 1]), result["badges"])
check("제목(h3) 수", result["h1"] == len(ENTRIES) + exp_bundles, result["h1"])
check("원문 링크 버튼 수", result["linkbtns"] >= len(ENTRIES), result["linkbtns"])
check("undefined/NaN 없음", not result["badHtml"])
check("헤더 총 건수", str(len(ENTRIES)) in result["countText"], result["countText"])
exp_links = sum(len(e.get("links") or []) for e in ENTRIES)
check("정보줄 총 건수·링크 수", ("링크 <b>%d</b>개" % exp_links) in result["infoText"], result["infoText"])
check("플랫폼 탭 6개", result["chips"] == 6, result["chips"])
_nd_ig = [e for e in ENTRIES if e["date"] == exp_newest and e["platform"] == "instagram"]
# 첫 카드 = 최신 날에서 시각이 가장 늦은 기록(같은 날 인스타가 2건 이상이면 그 자리는 묶음 카드)
_nd_all = [e for e in ENTRIES if e["date"] == exp_newest]
_top = max(_nd_all, key=lambda e: e.get("time") or "")
_exp_first = _top["title"]
if _top["platform"] == "instagram" and len(_nd_ig) > 1:                      # 최신 날이 묶음이면 첫 제목은 묶음 이름
    for _it in _nd_ig:
        if _it.get("bundleTitle"):
            _exp_first = _it["bundleTitle"]
            break
check("최신 기록이 첫 카드", html.unescape(result["firstTitle"]) == _exp_first,
      "%r vs %r" % (result["firstTitle"], _exp_first))
check("첫 날짜 = 최신일", result["firstDate"].startswith(d(exp_newest)), result["firstDate"])

print("[1b] 미니 캘린더")
check("캘린더 칸 렌더", result["calCells"] >= 28, result["calCells"])
check("출국~입국 음영", result["calTrip"] >= 10, result["calTrip"])
check("칸 안 일정 글자", result["calLabels"] >= 3, result["calLabels"])
check("월 이동 버튼", result["calNav"] == 2, result["calNav"])
check("캘린더 클릭 후 이동", result["afterCalClickCards"] == exp_units and result["afterCalClickDate"].startswith(d(exp_newest)), "%s / %s" % (result["afterCalClickCards"], result["afterCalClickDate"]))

print("[1c] 캘린더 날짜 상세")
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
check("일정 없는 날 → 안내 문구", "등록된 일정이 없어요" in result["detEmptyDay"])
check("여행 11/15 → 구간·기록 표시",
      "양저우DPDP" in result["detNov15"] and "출국" in result["detNov15"] and "기록 " in result["detNov15"] and 'data-calgoday="2026-11-15"' in result["detNov15"])
check("상세 열기만으로 타임라인은 그대로", result["detNov15Cards"] == exp_units, result["detNov15Cards"])
check("2027-01 일정 달로 이동해 클릭", "마카오" in result["detJan10"] and "팬미팅" in result["detJan10"])
check("타임라인에서 보기 → 목록 유지·상세 유지", result["detJumpCards"] == exp_units and result["detJumpDet"] == 1, "%s / %s" % (result["detJumpCards"], result["detJumpDet"]))
check("닫기 버튼으로 상세 닫힘", result["detCloseBtn"] == 0, result["detCloseBtn"])
check("상세에 undefined/NaN 없음",
      not any("undefined" in result[k] or "NaN" in result[k] for k in ("detDec2", "detDec18", "detDec3", "detNov15", "detJan10")))

print("[1c] 인라인 태그")
exp_tags = len([e for e in ENTRIES if e.get("tags")])
check("태그 추가 버튼", result["tagAdds"] == len(ENTRIES), result["tagAdds"])
check("태그 삭제 버튼", result["tagDels"] == sum(min(len(e.get("tags") or []), 4) for e in ENTRIES), result["tagDels"])
check("태그바 기본 숨김", result["tagbarHidden"] is True, result["tagbarHidden"])

exp_videos = len([e for e in ENTRIES if e.get("kind") == "video" or e.get("videos")])
check("영상 필터 칩", result["vchip"] == 1, result["vchip"])
check("영상 배지 수", result["vbadges"] == exp_videos, "%s vs %s" % (result["vbadges"], exp_videos))
check("영상 보기 버튼", result["playBtns"] == len([e for e in ENTRIES if e.get("kind") == "video" or e.get("videos")]), result["playBtns"])

print("[2] 플랫폼 필터")
ig_units, ig_bundles = units_of(ig)
check("인스타 카드 수", result["igCards"] == ig_units, "%s vs %s" % (result["igCards"], ig_units))
check("다른 플랫폼 안 섞임", result["igOnly"])
check("전체 복귀", result["allCards"] == exp_units, result["allCards"])

print("[3] 검색")
q_units, _ = units_of(q_hits)
check("'마카오' 결과 수", result["searchCards"] == q_units, "%s vs %s" % (result["searchCards"], q_units))
check("검색 정보줄", "찾음" in result["searchInfo"], result["searchInfo"])
check("빈 결과 안내", result["emptyShown"])
check("초기화 버튼", result["emptyBtn"])
check("초기화 후 전체 복귀", result["afterReset"] == exp_units, result["afterReset"])

print("[4] 정렬")
check("과거순 첫 카드", result["ascFirstTitle"] == oldest_first, result["ascFirstTitle"])
check("과거순 첫 날짜", result["ascFirstDate"].startswith(d(exp_oldest)), result["ascFirstDate"])
check("정렬 토글 상태", result["ascPressed"] == "true/false", result["ascPressed"])
check("최신순 복귀", result["descFirstDate"].startswith(d(exp_newest)), result["descFirstDate"])

print("[5] 갤러리")

def thumb_list(e):
    t = list(e.get("thumbs") or [])
    if not t and e.get("thumb"):
        t = [e["thumb"]]
    return t

no_thumb = [e for e in MEDIA if not thumb_list(e)]
exp_tiles = sum(len(thumb_list(e)) for e in MEDIA) + len(no_thumb)
exp_gimg = sum(len(thumb_list(e)) for e in MEDIA)
check("갤러리 타일 수 = 모든 사진 + 사진 없는 기록", result["gtiles"] == exp_tiles, "%s vs %s" % (result["gtiles"], exp_tiles))
check("깨진 링크(#) 없음", not result["gbadHref"])
check("사진 없는 타일만 그라데이션", result["gradients"] == len(no_thumb), "%s vs %s" % (result["gradients"], len(no_thumb)))
check("갤러리 실제 사진 수 = 전체 썸네일 수", result["gimages"] == exp_gimg, "%s vs %s" % (result["gimages"], exp_gimg))
check("탭 선택 상태", result["tabSel"] == "timeline:false,gallery:true,profile:false", result["tabSel"])
exp_xhs = sum(len(thumb_list(e)) for e in xhs_media) + len([e for e in xhs_media if not thumb_list(e)])
check("갤러리+샤오홍슈 필터", result["xhsGtiles"] == exp_xhs, "%s vs %s" % (result["xhsGtiles"], exp_xhs))

print("[5b] 유튜브·기사 묶음 탭")
yp = [e for e in MEDIA if e["platform"] in ("youtube", "press")]
exp_yp = sum(len(thumb_list(e)) for e in yp) + len([e for e in yp if not thumb_list(e)])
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

print("[8] 사진 크게 보기")
newest_entry = [e for e in ENTRIES if e["date"] == exp_newest][0]
check("카드 썸네일이 모두 data-shot 가짐", result["shotAttrs"] == result["shotTotal"], "%s vs %s" % (result["shotAttrs"], result["shotTotal"]))
check("사진 클릭 → 라이트박스 열림", result["lbOpen"] is True, result["lbOpen"])
check("라이트박스 캡션", newest_entry["title"] in result["lbCap"], result["lbCap"])
check("라이트박스에 영상 iframe 숨김", result["lbFrameHidden"] is True, result["lbFrameHidden"])
check("라이트박스 이미지 소스", "assets/" in result["lbImgSrc"], result["lbImgSrc"])
check("닫기 동작", result["lbClosed"] is True, result["lbClosed"])

print("[9] 영상 임베드")
check("드라이브 영상 → preview iframe", result["vidSrc"].startswith("https://drive.google.com/file/d/") and result["vidSrc"].endswith("/preview"), result["vidSrc"])
check("영상 라이트박스 열림", result["vidLbOpen"] is True)
check("영상 라이트박스에 사진 숨김", result["vidImgHidden"] is True)
check("iframe 표시", result["vidFrameVisible"] is True)
check("영상 캡션에 '영상' 표기", "영상" in result["vidTitle"], result["vidTitle"])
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
check("카드 💬 메모 활성", result["memoBtnsOn"] >= 1, result["memoBtnsOn"])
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

tb = re.search(r"function toggleBundle\(btn\)\{.*?\n  \}", APP, re.S)
if not tb:
    check("toggleBundle 함수 추출", False)
else:
    tb_js = (
        "var state = { openBundles: {} };\n"
        + tb.group(0)
        + r"""
function mk(hidden){
  var body = { hidden: hidden };
  var card = { className: "card igbundle" + (hidden ? "" : " open"),
    querySelector: function(){ return body; } };
  var btn = { attrs: { "data-bundle": "2026-12-02" },
    getAttribute: function(k){ return this.attrs[k]; },
    setAttribute: function(k, v){ this.attrs[k] = String(v); },
    closest: function(){ return card; } };
  return { body: body, card: card, btn: btn };
}
var t = {};
var a = mk(false);                 /* 기본: 펼쳐진 상태 */
toggleBundle(a.btn);               /* 누르면 집힘 */
t.hiddenClosed = a.body.hidden;
t.stateClosed = state.openBundles["2026-12-02"];
t.ariaClosed = a.btn.attrs["aria-expanded"];
t.hasOpenClass = String(a.card.className).indexOf("open") !== -1;
toggleBundle(a.btn);               /* 다시 누르면 페짐 */
t.hiddenReopened = a.body.hidden;
t.stateReopened = state.openBundles["2026-12-02"];
t.ariaReopened = a.btn.attrs["aria-expanded"];
t.hasOpenClassAgain = String(a.card.className).indexOf("open") !== -1;
JSON.stringify(t);
"""
    )
    tb_res = json.loads(quickjs.Context().eval(tb_js))
    print("[9] 묶음 카드 펼치기/접기")
    check("펼친 상태에서 누르면 집힘", tb_res["hiddenClosed"] is True, tb_res["hiddenClosed"])
    check("집힘 상태 기억(false)", tb_res["stateClosed"] is False, tb_res["stateClosed"])
    check("집힐 때 aria-expanded=false", tb_res["ariaClosed"] == "false", tb_res["ariaClosed"])
    check("집힐 때 open 클래스 제거", tb_res["hasOpenClass"] is False, tb_res["hasOpenClass"])
    check("다시 누르면 페짐", tb_res["hiddenReopened"] is False, tb_res["hiddenReopened"])
    check("페짐 상태 기억(true)", tb_res["stateReopened"] is True, tb_res["stateReopened"])
    check("페질 때 aria-expanded=true", tb_res["ariaReopened"] == "true", tb_res["ariaReopened"])
    check("페질 때 open 클래스 복귀", tb_res["hasOpenClassAgain"] is True, tb_res["hasOpenClassAgain"])

print()
if fails:
    print("실패 %d건: %s" % (len(fails), fails))
    sys.exit(1)
print("QuickJS 로직 검증 전부 통과 — 기록 %d건 · 링크 %d개" %
      (len(ENTRIES), sum(len(e["links"]) for e in ENTRIES)))
