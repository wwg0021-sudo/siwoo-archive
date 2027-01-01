#!/usr/bin/env python3
"""박시우 아카이브 — archive.json 을 index.html 의 오프라인 사본 블록에 심고 검사한다.

    python3 build.py           # index.html 갱신 + 검증
    python3 build.py --check   # 검증만

새 기록은 archive.json 의 entries 맨 위(또는 아무 곳)에 항목을 추가한 뒤
이 스크립트를 한 번 돌리면 된다. 서버(Netlify)에서는 index.html 이
archive.json 을 직접 불러오고, 파일을 그냥 열었을 때는 심어 둔 사본을 쓴다.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
INDEX = ROOT / "index.html"
DATA = ROOT / "archive.json"
BLOCK = re.compile(
    r'(<script type="application/json" id="boot-fallback">)(.*?)(</script>)', re.S
)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL = re.compile(r"^https?://")
YT_ID = re.compile(r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/|live/|v/)|youtu\.be/)([\w-]{6,})", re.I)
# 게시글 하나에 유튜브 영상은 본체 한 편만 — 다른 날·다른 상황 영상(쇼츠)을 연관으로 붙이지 않는다.
# 그 게시글 자체가 여러 편짜리 시리즈인 기록만 예외로 적어 둔다 (MTN STAR 출국길 1·2편).
# 2026-12-12: 행사 탭에서 주제별로 한 박스에 합친 기록은 그 박스가 곧 여러 편짜리 시리즈다.
# 2026-12-14: 파리 패션위크 출국 박스 — 방송 3사(디스패치·티브이데일리·MTN) 영상을 한 박스로 합쳤다.
SERIES_OK = {"2026-11-20-mtn-airport", "2026-12-02-rebirth-exhibit-media-day",
             "2026-12-05-mtn-star-jikcam-shorts", "2026-09-30-paris-departure-videos",
             "2026-12-23-apan-redcarpet-videos"}


def fail(msg):
    sys.exit("✗ " + msg)


# 🧩 정거장 고정 박스("boxes") 검사 — 2026-12-18 사용자 지시
#   정거장 안을 ① 개인 인스타 사진 ② 공식 계정·소속사 사진 ③ 영상 세 칸으로 고정한다.
#   2026-12-24: 에이판 정거장을 네 칸(시우 인스타·이너프 인스타·기사·팬캠)으로 나누면서 4칸까지 허용.
#   박스는 4칸을 넘기지 않고, 정거장에 붙은 기록은 반드시 어느 한 박스에 들어가야 한다
#   (들어가지 않은 기록이 있으면 화면 맨 끝에 '그 밖의 기록' 칸이 하나 더 생긴다).
#   박스에 pressSingleCard: true 를 적으면 그 박스의 기사(press) 묶음은 사진을 다 펼치지 않고
#   대표 사진 1장만 두고, 누르면 기사 목록 페이지(openArticlePage)가 열린다 (2026-12-24).
KIND_VALUES = ("photo", "video")
# 2026-12-26: 정거장 46 홍콩 팬미팅 박스를 1부·2부·춤·현장 사진·공항 영상·출국 사진·투어 안내 7칸으로 나누면서
#   박스 7칸까지 허용, 박스 규칙에 ids(기록 id 목록) 추가 (사용자 지시: 같은 장면끼리 묶어 나열).
# 2026-12-27: 정거장 46 맨 위에 '풀버전' 박스(87분 10초 통파일)를 더해 8칸까지 허용.
# 2026-12-29: 정거장 47(홍콩 팬미팅) '현장 사진' 아래에 '비하인드' 박스(이너프컴퍼니 릴스
#   'HONG KONG, You Made Our Day' Dhes7hYyNka)를 더해 9칸까지 허용.
#   박스에 wide:true 를 적으면 카드 1장이어도 반칸(solo)으로 줄이지 않고 전폭 16:9 카드로 둔다.
# 2026-12-28: 박스 규칙에 pick:[사진 번호...] — 그 규칙에 걸린 기록(thumbs) 가운데 그 박스에 볼 사진만
#   골라 순서대로 보여 준다 (팬미팅 정거장 '착장샷' 박스가 20장 착장샷 기록에서 그 회차 사진만 고를 때).
#   정거장에 restMedia:true 를 적으면 어느 박스에도 들어가지 않은 기록은 '그 밖의 기록' 한 칸 대신
#   기존처럼 매체(올린 곳)별 묶음으로 그 아래에 그대로 이어 보여 준다 (팬미팅 정거장 '착장샷' 박스 아래).
RULE_KEYS = ("dates", "from", "to", "tags", "kw", "kinds", "notKinds", "platforms", "excl", "ids")
# 2026-12-29 타임라인 상단 카테고리 필터 칩 — 정거장 cat 값
ROUTE_CATS = ("팬미팅", "앰배서더", "잡지", "패션·행사", "시상식", "드라마", "팬캠")


def _bx_norm(s):
    return str("" if s is None else s).lower()


def _bx_hay(e, plat_label=""):
    tags = [str(t) for t in (e.get("tags") or [])]
    parts = [e.get("title"), e.get("summary"), e.get("caption"), e.get("captionKo"), e.get("date"),
             " ".join(tags), plat_label, e.get("author"), e.get("handle"), e.get("bundleTitle")]
    return _bx_norm(" ".join(str(x) for x in parts if x))


def _bx_hit(r, e, labels):
    if not isinstance(r, dict) or not e:
        return False
    if r.get("platforms") and e.get("platform") not in r["platforms"]:
        return False
    if r.get("ids") and e.get("id") not in r["ids"]:
        return False
    kind = e.get("kind") or "photo"
    if r.get("kinds") and kind not in r["kinds"]:
        return False
    if r.get("notKinds") and kind in r["notKinds"]:
        return False
    day = str(e.get("date") or "")
    if r.get("from") and day < r["from"]:
        return False
    if r.get("to") and day > r["to"]:
        return False
    if r.get("dates") and day not in r["dates"]:
        return False
    if r.get("tags"):
        tg = [str(t) for t in (e.get("tags") or [])]
        if not any(t in tg for t in r["tags"]):
            return False
    hay = _bx_hay(e, labels.get(e.get("platform"), ""))
    if r.get("kw"):
        hit = False
        for k in r["kw"]:
            try:
                if re.search(k, hay, re.I):
                    hit = True
                    break
            except re.error:
                pass
        if not hit:
            return False
    for x in r.get("excl") or []:
        try:
            if re.search(x, hay, re.I):
                return False
        except re.error:
            pass
    return True


def _route_station_rows(st, data, labels):
    """정거장에 붙는 기록 — index.html 의 routeRows 와 같은 규칙.
    2026-12-31 팬캠 분리: 팬캠(platform fan)은 일반 정거장(규칙·핀)에 붙이지 않고
    팬캠 모음 정거장(fanVault)에만 모은다. keepFan(APAN) 정거장은 예전 그대로 팬캠도 포함한다."""
    entries = data.get("entries") or []
    if st.get("fanVault"):
        keep_sts = [s for per in (data.get("route") or {}).get("periods", [])
                    for s in per.get("stations", []) if s.get("keepFan")]
        out = []
        for e in entries:
            if e.get("platform") != "fan":
                continue
            kept = False
            for ks in keep_sts:
                if ks.get("n") in (e.get("stations") or []) or any(
                        _bx_hit(r, e, labels) for r in ks.get("rules") or []):
                    kept = True
                    break
            if not kept:
                out.append(e)
        return out
    out = []
    for e in entries:
        if e.get("platform") == "fan" and not st.get("keepFan"):
            continue
        if st.get("n") in (e.get("stations") or []) or any(
                _bx_hit(r, e, labels) for r in st.get("rules") or []):
            out.append(e)
    return out


def check_station_boxes(data, fail):
    labels = {p.get("id"): p.get("label", "") for p in data.get("platforms") or []}
    for per in (data.get("route") or {}).get("periods", []):
        for st in per.get("stations", []):
            for flag in ("fanVault", "keepFan"):
                if flag in st and not isinstance(st.get(flag), bool):
                    fail("정거장 %s(%s)의 %s 는 true/false 만: %r"
                         % (st.get("n"), st.get("name"), flag, st.get(flag)))
            if "restMedia" in st and not isinstance(st.get("restMedia"), bool):
                fail("정거장 %s(%s)의 restMedia 는 true/false 만: %r"
                     % (st.get("n"), st.get("name"), st.get("restMedia")))
            boxes = st.get("boxes")
            if boxes is None:
                continue
            if not isinstance(boxes, list) or not boxes:
                fail("정거장 %s(%s)의 boxes 는 비어 있지 않은 배열이어야 합니다" % (st.get("n"), st.get("name")))
            if len(boxes) > 9:
                fail("정거장 %s(%s)의 박스가 %d칸입니다 — 9칸까지만 둡니다"
                     % (st.get("n"), st.get("name"), len(boxes)))
            titles = []
            for b in boxes:
                if not isinstance(b, dict):
                    fail("정거장 %s(%s)의 boxes 항목은 객체여야 합니다" % (st.get("n"), st.get("name")))
                title = b.get("title")
                if not isinstance(title, str) or not title.strip():
                    fail("정거장 %s(%s)의 박스에 title 이 없습니다" % (st.get("n"), st.get("name")))
                if title in titles:
                    fail("정거장 %s(%s)의 박스 이름이 겹칩니다: %r" % (st.get("n"), st.get("name"), title))
                titles.append(title)
                rules = b.get("rules")
                if not isinstance(rules, list) or not rules:
                    fail("정거장 %s(%s)의 박스 %r 에 rules 가 없습니다" % (st.get("n"), st.get("name"), title))
                if "pressSingleCard" in b and not isinstance(b.get("pressSingleCard"), bool):
                    fail("정거장 %s(%s)의 박스 %r pressSingleCard 는 true/false 만: %r"
                         % (st.get("n"), st.get("name"), title, b.get("pressSingleCard")))
                # grid:true = 그 박스만 가로 슬라이드 대신 격자로 한 번에 펼침 (2026-12-26 홍콩 '무대 순서')
                # order:[기록 id...] = 박스 안 카드 순서 고정 (2026-12-26)
                if "grid" in b and not isinstance(b.get("grid"), bool):
                    fail("정거장 %s(%s)의 박스 %r grid 는 true/false 만: %r"
                         % (st.get("n"), st.get("name"), title, b.get("grid")))
                # wide:true = 카드가 1장이어도 solo(반칸)로 줄이지 않고 전폭 카드로 둔다 (2026-12-27 홍콩 '풀버전')
                if "wide" in b and not isinstance(b.get("wide"), bool):
                    fail("정거장 %s(%s)의 박스 %r wide 는 true/false 만: %r"
                         % (st.get("n"), st.get("name"), title, b.get("wide")))
                if "order" in b:
                    od = b.get("order")
                    if (not isinstance(od, list) or not od
                            or not all(isinstance(x, str) and x.strip() for x in od)):
                        fail("정거장 %s(%s)의 박스 %r order 는 기록 id 문자열 배열이어야 합니다: %r"
                             % (st.get("n"), st.get("name"), title, od))
                    if len(set(od)) != len(od):
                        fail("정거장 %s(%s)의 박스 %r order 에 같은 id 가 겹칩니다: %r"
                             % (st.get("n"), st.get("name"), title, od))
                for r in rules:
                    if not isinstance(r, dict) or not any(k in r for k in RULE_KEYS):
                        fail("정거장 %s(%s)의 박스 %r rule 이 비었습니다" % (st.get("n"), st.get("name"), title))
                    for k in ("kinds", "notKinds"):
                        for v in r.get(k) or []:
                            if v not in KIND_VALUES:
                                fail("정거장 %s(%s)의 %s 값은 photo·video 만: %r"
                                     % (st.get("n"), st.get("name"), k, v))
                    # pick — 그 규칙에 걸린 기록의 thumbs 가운데 이 박스에 볼 사진만 골라 순서대로
                    if "pick" in r:
                        pk = r.get("pick")
                        if (not isinstance(pk, list) or not pk
                                or not all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in pk)):
                            fail("정거장 %s(%s)의 박스 %r pick 은 0 이상 정수 배열이어야 합니다: %r"
                                 % (st.get("n"), st.get("name"), title, pk))
                        if len(set(pk)) != len(pk):
                            fail("정거장 %s(%s)의 박스 %r pick 에 같은 번호가 겹칩니다: %r"
                                 % (st.get("n"), st.get("name"), title, pk))
            rows = _route_station_rows(st, data, labels)
            for b in boxes:
                for r in b.get("rules") or []:
                    if not r.get("pick"):
                        continue
                    hit_es = [e for e in rows if _bx_hit(r, e, labels)]
                    if not hit_es:
                        fail("정거장 %s(%s)의 박스 %r pick 규칙에 걸리는 기록이 없습니다"
                             % (st.get("n"), st.get("name"), b.get("title")))
                    for e in hit_es:
                        th = e.get("thumbs") or ([e["thumb"]] if e.get("thumb") else [])
                        if max(r["pick"]) >= len(th):
                            fail("정거장 %s(%s)의 박스 %r pick 번호 %d 가 기록 %s 사진 수 %d 를 넘습니다"
                                 % (st.get("n"), st.get("name"), b.get("title"), max(r["pick"]), e.get("id"), len(th)))
            loose = [e.get("id") for e in rows
                     if not any(_bx_hit(r, e, labels) for b in boxes for r in b.get("rules") or [])]
            if loose and not st.get("restMedia"):
                fail("정거장 %s(%s)에서 어느 박스에도 들어가지 않은 기록 %d건: %r — 박스 규칙을 넓히거나 기록을 빼세요"
                     % (st.get("n"), st.get("name"), len(loose), loose[:6]))
            if not rows:
                fail("정거장 %s(%s)에 붙는 기록이 없습니다" % (st.get("n"), st.get("name")))
            print("  정거장 %s(%s) — 박스 %d칸 · 기록 %d건%s"
                  % (st.get("n"), st.get("name"), len(boxes), len(rows),
                     (" (박스 밖 %d건은 매체 묶음으로 아래에)" % len(loose)) if loose else ""))


def load():
    if not DATA.exists():
        fail("archive.json 이 없습니다")
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail("archive.json 문법 오류: %s (줄 %d)" % (exc.msg, exc.lineno))

    for key in ("meta", "platforms", "profile", "official", "schedule", "entries"):
        if key not in data:
            fail("archive.json 에 %s 키가 없습니다" % key)

    pids = [p.get("id") for p in data["platforms"]]
    if len(pids) != len(set(pids)):
        fail("platforms id 중복: %r" % pids)
    for need in ("instagram", "xiaohongshu", "weibo", "douyin", "inuff", "ambassador", "live", "youtube", "magazine", "fanmeeting", "poca", "fan", "bolppalmuk", "press", "voice"):
        if need not in pids:
            fail("platforms 에 %s 가 없습니다: %r" % (need, pids))
    if "official" in pids:
        fail("platforms 에 official 이 남아 있습니다 — 공식·X 탭은 라이브(live) 탭으로 바뀌었습니다")

    for p in data["platforms"]:
        for k in ("id", "label", "emoji"):
            if not p.get(k):
                fail("platforms 항목에 %s 없음: %r" % (k, p))
    # 2026-12-25 14:08 사용자 지시: 공식 계정 박스 8개는 그대로 두 줄(1줄 인스타·inuffcompany·OFFICE CRUSH·유튜브 /
    # 2줄 샤오홍슈·웨이보·도우인·웨이디안) → 그 아래 영상 앞쪽(말랑콩떡시우·라이브·팬캠) → 앰배서더·팬미팅·포카 →
    # 기사·잡지 나란히(기사·잡지; 인터뷰는 플랫폼이 아니라 interviews 배열 탭이라 index.html CATS 에서 잡지 뒤에 붙는다).
    # 2026-12-25: 행사(promo) 탭을 없앴다 — 남은 24건을 인스타·유튜브 → 매체, 팬캠, 앰배서더로 옮기고 중복 2건 삭제.
    if [p["id"] for p in data["platforms"][:9]] != ["instagram", "inuff", "officecrush", "youtube", "xiaohongshu", "weibo", "douyin", "weidian", "bolppalmuk"]:
        fail("platforms 순서: 공식계정 박스(인스타·inuffcompany·OFFICE CRUSH·유튜브·샤오홍슈·웨이보·도우인·웨이디안) 다음 말랑콩떡시우 순서로 두세요")
    # 2026-12-28: 🎙️ 음성녹음(voice) 탭을 맨 끝에 추가(인터뷰 탭은 interviews 배열이라 platforms 에 없음).
    ORDER = ["instagram", "inuff", "officecrush", "youtube", "xiaohongshu", "weibo", "douyin", "weidian", "bolppalmuk",
             "live", "fan", "ambassador", "fanmeeting", "poca", "press", "magazine", "voice"]
    if pids != ORDER:
        fail("platforms 순서: %r — 공식 8탭 다음 말랑콩떡시우·라이브·팬캠·앰배서더·팬미팅·포카·스캔본·기사·잡지 순서로 두세요" % (pids,))

    ids = [e.get("id") for e in data["entries"]]
    if len(ids) != len(set(ids)):
        dup = sorted({i for i in ids if ids.count(i) > 1})
        fail("entries id 중복: %r" % dup)

    for e in data["entries"]:
        for k in ("id", "date", "platform", "title"):
            if not e.get(k):
                fail("entries 항목에 %s 없음: %r" % (k, e.get("id")))
        # 2026-12-29: 음성녹음(voice) 카드는 대본·오디오만 보여 주고 회색 설명(summary)을 두지 않는다
        if e["platform"] != "voice" and not e.get("summary"):
            fail("entries 항목에 summary 없음: %r" % (e.get("id"),))
        if not DATE.match(e["date"]):
            fail("날짜 형식 오류(%s): %r" % (e["id"], e["date"]))
        if "bundleTitle" in e and (not isinstance(e["bundleTitle"], str) or not e["bundleTitle"].strip()):
            fail("bundleTitle 이 비었습니다: %s" % e["id"])
        if "noCal" in e and not isinstance(e["noCal"], bool):
            fail("noCal 은 true/false 만: %s" % e["id"])
        # section: 탭 맨 위에 한 박스로 묶을 묶음 이름 (지금은 팬미팅 탭의 풀버전 9편)
        if "section" in e:
            if not isinstance(e["section"], str) or not e["section"].strip():
                fail("section 은 묶음 이름 문자열이어야 합니다(없으면 키를 빼세요): %s" % e["id"])
            if not (e.get("thumbs") or e.get("thumb")):
                fail("section 으로 묶는 기록에는 썸네일이 있어야 합니다: %s" % e["id"])
        if "feed" in e and not isinstance(e["feed"], bool):
            fail("feed 는 true/false 만(전체보기에 넣지 않을 기록만 false): %s" % e["id"])
        if "caption" in e:
            if not isinstance(e["caption"], str) or not e["caption"].strip():
                fail("caption 은 원문 글 문자열이어야 합니다(없으면 키를 빼세요): %s" % e["id"])
        if "captionKo" in e:
            if not isinstance(e["captionKo"], str) or not e["captionKo"].strip():
                fail("captionKo 는 한국어 번역 문자열이어야 합니다(없으면 키를 빼세요): %s" % e["id"])
            if "caption" not in e:
                fail("captionKo 는 원문 caption 과 함께 있어야 합니다: %s" % e["id"])
            if e["captionKo"].strip() == e["caption"].strip():
                fail("captionKo 가 원문과 같습니다: %s" % e["id"])
        if e["platform"] == "weibo" and not (e.get("captionKo") or "").strip():
            fail("웨이보 기록에는 captionKo(한국어 번역)가 있어야 합니다: %s" % e["id"])
        if e["platform"] not in pids:
            fail("알 수 없는 platform(%s): %s" % (e["id"], e["platform"]))
        # alsoPlatforms: 같은 게시물을 다른 플랫폼 탭에도 함께 보이게 하는 표시 (2026-12-26)
        #   기록은 하나(전체보기 1건 그대로)이고, counts()·filtered() 가 이 배열의 탭에도 세고 보여 준다.
        if "alsoPlatforms" in e:
            ap = e["alsoPlatforms"]
            if not isinstance(ap, list) or not ap or not all(isinstance(x, str) and x for x in ap):
                fail("alsoPlatforms 는 비어 있지 않은 문자열 배열이어야 합니다: %s" % e["id"])
            if len(set(ap)) != len(ap):
                fail("alsoPlatforms 에 같은 값이 겹칩니다: %s" % e["id"])
            for x in ap:
                if x == e["platform"] or x not in pids:
                    fail("alsoPlatforms 값이 잘못됐습니다(%s): %r" % (e["id"], x))
        for k in ("author", "handle"):
            if k in e and (not isinstance(e[k], str) or not e[k].strip()):
                fail("%s 는 계정 이름 문자열이어야 합니다: %s" % (k, e["id"]))
        if e["platform"] in ("inuff", "promo", "ambassador") and not e.get("author"):
            fail("inuffcompany·행사·앰배서더 기록에는 author(계정 이름)가 필요합니다: %s" % e["id"])
        if e["platform"] == "ambassador":
            if not isinstance(e.get("brand"), str) or not e["brand"].strip():
                fail("앰배서더 기록에는 brand(브랜드명)가 있어야 합니다: %s" % e["id"])
        if e["platform"] == "magazine" and not isinstance(e.get("magazine"), str):
            fail("잡지 기록에는 magazine(잡지명, 못 정하면 빈 문자열) 키가 있어야 합니다: %s" % e["id"])
        # mediaTab:true = 남의 계정(사진작가·매체)이 올린 인스타 게시물을 '인스타 → 매체' 하위 탭에만, 또는 매체 유튜브 영상을 '유튜브 → 매체' 하위 탭에만 넣는 기록 (2026-12-23 천영상·APAN 매체 유튜브)
        if "mediaTab" in e and not isinstance(e["mediaTab"], bool):
            fail("mediaTab 은 true/false 여야 합니다: %s" % e["id"])
        if e.get("mediaTab") and e["platform"] not in ("instagram", "youtube"):
            fail("mediaTab 기록은 platform 이 instagram 또는 youtube 여야 합니다: %s" % e["id"])
        # guest:true = 시우 본인 계정이 아닌 사진작가·스튜디오가 찍어 시우 인스타 탭에 둔 게스트 화보 (2026-12-25 천영상 스튜디오 화보)
        if "guest" in e and not isinstance(e["guest"], bool):
            fail("guest 는 true/false 여야 합니다: %s" % e["id"])
        if e["platform"] in ("instagram", "xiaohongshu", "weibo") and e.get("author") and not e.get("mediaTab") and not e.get("guest"):
            fail("인스타·샤오홍슈·웨이보는 시우 본인 계정만 — author 를 두지 않습니다(매체 인스타 게시물은 mediaTab:true, 게스트 화보는 guest:true 로 표시): %s" % e["id"])
        if "behind" in e and not isinstance(e["behind"], bool):
            fail("behind 는 true/false 여야 합니다: %s" % e["id"])
        # hideInYt: 유튜브 탭 목록에서만 감춘다 — 데이터·타임라인 정거장 연결은 그대로 둔다 (2026-12-29 사용자 지시 #34022: SnackPaper 8편)
        if "hideInYt" in e:
            if not isinstance(e["hideInYt"], bool):
                fail("hideInYt 는 true/false 여야 합니다: %s" % e["id"])
            if e.get("hideInYt") and e["platform"] != "youtube":
                fail("hideInYt 는 youtube 기록에만 씁니다: %s" % e["id"])
        if "merged" in e and not isinstance(e["merged"], bool):
            fail("merged 는 true/false 여야 합니다: %s" % e["id"])
        if "grid" in e and not isinstance(e["grid"], bool):
            fail("grid 는 true/false 여야 합니다: %s" % e["id"])
        # panorama: inuffcompany 피드 맨 위 3분할 파노라마 배너 (2026-12-28) — thumbs 안의 사진 3장을 좌→우 순서로 적는다.
        #   2026-10-14-inuffcompany 는 파일 번호 역순(3→2→1)으로 이어질 때 한 그림이 된다.
        if "panorama" in e:
            pn = e["panorama"]
            th0 = e.get("thumbs") or []
            if (not isinstance(pn, list) or len(pn) != 3
                    or not all(isinstance(x, str) and x.strip() for x in pn)
                    or len(set(pn)) != 3
                    or any(x not in th0 for x in pn)):
                fail("panorama 는 thumbs 안의 서로 다른 사진 3장(좌→우 순서)이어야 합니다: %s" % e["id"])
        # 여러 게시물을 한 박스로 합친 기록 — 카드마다 매체(thumbMedia)와 그 원문 링크(shotLinks)를 적어 둔다
        if "thumbMedia" in e or "shotLinks" in e:
            th = e.get("thumbs") or ([e["thumb"]] if e.get("thumb") else [])
            for key in ("thumbMedia", "thumbTitles", "shotLinks"):
                if key not in e:
                    fail("합친 기록에는 %s 가 있어야 합니다: %s" % (key, e["id"]))
                if not isinstance(e[key], list) or len(e[key]) != len(th):
                    fail("%s 길이가 카드 수(%d)와 다릅니다: %s" % (key, len(th), e["id"]))
            for name in e["thumbMedia"]:
                if not isinstance(name, str) or not name.strip():
                    fail("thumbMedia 항목이 비었습니다: %s" % e["id"])
            for t in e["thumbTitles"]:
                if not isinstance(t, str) or not t.strip():
                    fail("thumbTitles 항목이 비었습니다: %s" % e["id"])
            for group in e["shotLinks"]:
                if not isinstance(group, list) or not group:
                    fail("shotLinks 의 카드마다 원문 링크가 있어야 합니다: %s" % e["id"])
                for l in group:
                    if not l.get("label") or not URL.match(str(l.get("url", ""))):
                        fail("shotLinks 링크 오류(%s): %r" % (e["id"], l))
        # 여러 게시물을 한 박스로 합친 기록 — 카드마다 작성일(thumbDates)·시각(thumbTimes)·그 게시물 설명(thumbNotes)을 함께 둔다
        if "thumbDates" in e or "thumbTimes" in e or "thumbNotes" in e:
            th2 = e.get("thumbs") or ([e["thumb"]] if e.get("thumb") else [])
            for key in ("thumbDates", "thumbTimes", "thumbNotes"):
                if key not in e:
                    fail("합친 기록에는 %s 도 있어야 합니다: %s" % (key, e["id"]))
                if not isinstance(e[key], list) or len(e[key]) != len(th2):
                    fail("%s 길이가 카드 수(%d)와 다릅니다: %s" % (key, len(th2), e["id"]))
                for v in e[key]:
                    if not isinstance(v, str):
                        fail("%s 항목은 문자열이어야 합니다: %s" % (key, e["id"]))
                    if key != "thumbTimes" and not v.strip():
                        fail("%s 항목이 비었습니다: %s" % (key, e["id"]))
            for d in e["thumbDates"]:
                if not DATE.match(d):
                    fail("thumbDates 날짜 형식 오류(%s): %r" % (e["id"], d))
            for t in e["thumbTimes"]:
                if t and not re.match(r"^\d{2}:\d{2}$", t):
                    fail("thumbTimes 시각 형식 오류(%s): %r" % (e["id"], t))
            if "thumbTitles" not in e:
                fail("thumbDates 가 있으면 thumbTitles 도 있어야 합니다: %s" % e["id"])
        # 여러 게시물을 한 박스로 합친 기록 — 카드(슬라이드)마다 그 게시물의 원문 캡션(thumbCaptions) (2026-12-29)
        if "thumbCaptions" in e:
            th3 = e.get("thumbs") or ([e["thumb"]] if e.get("thumb") else [])
            if not isinstance(e["thumbCaptions"], list) or len(e["thumbCaptions"]) != len(th3):
                fail("thumbCaptions 길이가 카드 수(%d)와 다릅니다: %s" % (len(th3), e["id"]))
            for v in e["thumbCaptions"]:
                if not isinstance(v, str):
                    fail("thumbCaptions 항목은 문자열이어야 합니다: %s" % e["id"])
        # profileTab:true = 📸 프로필 탭에 모아 보여 줄 기록 (2026-12-29) — tags 에 '프로필' 이 있어야 한다
        if "profileTab" in e and not isinstance(e["profileTab"], bool):
            fail("profileTab 은 true/false 여야 합니다: %s" % e["id"])
        if e.get("profileTab") and not any(str(t).lstrip("#").strip() == "프로필" for t in (e.get("tags") or [])):
            fail("profileTab 기록에는 '프로필' 태그가 있어야 합니다: %s" % e["id"])
        # 기간이 여러 날인 합친 기록 — 박스 머리 기간(dateFrom)·타임라인 정거장 핀(stations)
        if "dateFrom" in e:
            if not isinstance(e["dateFrom"], str) or not DATE.match(e["dateFrom"]) or e["dateFrom"] > e["date"]:
                fail("dateFrom 은 date 이전 날짜여야 합니다: %s" % e["id"])
        if "dateTo" in e:
            if not isinstance(e["dateTo"], str) or not DATE.match(e["dateTo"]) or e["dateTo"] < e["date"]:
                fail("dateTo 는 date 이후 날짜여야 합니다: %s" % e["id"])
        if "boxSeq" in e:
            if (not isinstance(e["boxSeq"], int) or isinstance(e["boxSeq"], bool) or e["boxSeq"] < 1):
                fail("boxSeq 는 1 이상 정수여야 합니다(사진 1/3·2/3… 순서, 영상 박스는 맨 뒤): %s" % e["id"])
        if "stations" in e:
            if (not isinstance(e["stations"], list) or not e["stations"]
                    or not all(isinstance(n, int) and not isinstance(n, bool) for n in e["stations"])):
                fail("stations 는 정거장 번호 정수 배열이어야 합니다: %s" % e["id"])
            if len(set(e["stations"])) != len(e["stations"]):
                fail("stations 정거장 번호가 중복입니다: %s" % e["id"])
        if e.get("time") and not re.match(r"^\d{2}:\d{2}$", e["time"]):
            fail("time 형식 오류(%s): %r" % (e["id"], e["time"]))
        links = e.get("links")
        if not isinstance(links, list) or not links:
            fail("links 가 비었습니다: %s" % e["id"])
        yt = []
        for l in links:
            m = YT_ID.search(str(l.get("url") or ""))
            if m and m.group(1) not in yt:
                yt.append(m.group(1))
        if len(yt) > 1 and e["id"] not in SERIES_OK:
            fail("게시글에 유튜브 영상이 %d편 달렸습니다(연관 영상 금지 — 본체 한 편만): %s → %r"
                 % (len(yt), e["id"], yt))
        for l in links:
            if not l.get("label"):
                fail("링크 label 없음(%s)" % e["id"])
            if not URL.match(str(l.get("url", ""))):
                fail("링크 주소 오류(%s): %r" % (e["id"], l.get("url")))

    # 전신샷(착장 비교) 목록 — shots 은 entries 의 thumbs 안에 있어야 한다
    if "looks" in data:
        looks = data["looks"]
        if not isinstance(looks, list):
            fail("looks 는 배열이어야 합니다")
        by_id = {e["id"]: e for e in data["entries"]}
        seen_shots = []
        for it in looks:
            for k in ("shot", "id", "date"):
                if not it.get(k):
                    fail("looks 항목에 %s 가 없습니다: %r" % (k, it))
            e = by_id.get(it["id"])
            if not e:
                fail("looks 의 id 를 찾을 수 없습니다: %s" % it["id"])
            if it["shot"] not in (e.get("thumbs") or []):
                fail("looks shot 이 기록 %s 의 사진이 아닙니다: %s" % (it["id"], it["shot"]))
            if it["date"] != e["date"]:
                fail("looks 날짜가 기록과 다릅니다(%s): %s vs %s" % (it["id"], it["date"], e["date"]))
            if not DATE.match(it["date"]):
                fail("looks 날짜 형식 오류: %r" % it["date"])
            # 2027-01-01 전신샷 확대(원거리 컷 살리기) — 타일 안에서만 쓰는 배율 z 와 초점 ox·oy(%)
            if "z" in it:
                if isinstance(it["z"], bool) or not isinstance(it["z"], (int, float)) or not (1 < it["z"] <= 3):
                    fail("looks z(확대 배율)는 1 초과 3 이하 숫자여야 합니다: %r" % it)
            for fk in ("ox", "oy"):
                if fk in it and (isinstance(it[fk], bool) or not isinstance(it[fk], (int, float))):
                    fail("looks %s(초점 %%)는 숫자여야 합니다: %r" % (fk, it))
            seen_shots.append(it["shot"])
        dup = sorted({s for s in seen_shots if seen_shots.count(s) > 1})
        if dup:
            fail("looks 에 같은 사진이 여러 번 들어 있습니다: %r" % dup[:3])

    # 🚇 타임라인 — 정거장 번호(n)는 1부터 빈 번호 없이 이어져야 한다(화면에는 숫자를 쓰지 않는다)
    if "route" in data:
        route = data["route"]
        if not isinstance(route, dict):
            fail("route 는 객체여야 합니다")
        periods = route.get("periods")
        if not isinstance(periods, list) or not periods:
            fail("route.periods 가 비었습니다")
        ns = []
        for p in periods:
            for k in ("id", "label", "from", "to"):
                if not p.get(k):
                    fail("route.periods 에 %s 가 없습니다: %r" % (k, p.get("id")))
            if not DATE.match(p["from"]) or not DATE.match(p["to"]):
                fail("route.periods 날짜 형식 오류: %r" % (p.get("id")))
            stations = p.get("stations") or []
            if not stations:
                fail("route.periods %s 에 정거장이 없습니다" % p["id"])
            for st in stations:
                for k in ("n", "name", "date", "type"):
                    if st.get(k) in (None, ""):
                        fail("노선도 정거장에 %s 가 없습니다: %r" % (k, st.get("n")))
                if not DATE.match(st["date"]):
                    fail("타임라인 정거장 날짜 형식 오류(%s): %r" % (st["n"], st["date"]))
                if st.get("endDate"):
                    if not DATE.match(st["endDate"]):
                        fail("타임라인 정거장 endDate 형식 오류(%s): %r" % (st["n"], st["endDate"]))
                    if st["endDate"] < st["date"]:
                        fail("타임라인 정거장 기간이 거꾸로입니다(%s): %s~%s" % (st["n"], st["date"], st["endDate"]))
                if not isinstance(st.get("item"), str) or not st["item"].strip():
                    fail("타임라인 정거장 %s 에 item(한 줄 요약·품목)이 없습니다" % st["n"])
                # 2026-12-29 타임라인 상단 카테고리 필터 칩 — 정거장마다 cat(팬미팅·앰배서더·잡지·패션·행사·시상식·드라마)
                if "cat" in st and st["cat"] not in ROUTE_CATS:
                    fail("타임라인 정거장 %s 의 cat 은 %s 가운데 하나여야 합니다: %r"
                         % (st["n"], "·".join(ROUTE_CATS), st["cat"]))
                if "thumb" not in st or not isinstance(st.get("thumb"), str):
                    fail("타임라인 정거장 %s 에 thumb(사진 경로, 비어 있으면 빈 자리)가 없습니다" % st["n"])
                thumb = (st.get("thumb") or "").strip()
                if thumb and not URL.match(thumb) and not (ROOT / thumb).is_file():
                    fail("타임라인 정거장 %s 의 thumb 파일이 없습니다: %r" % (st["n"], thumb))
                rules = st.get("rules")
                if not isinstance(rules, list) or not rules:
                    fail("노선도 정거장 %s 에 rules 가 없습니다" % st["n"])
                for r in rules:
                    if not any(k in r for k in ("dates", "from", "to", "tags", "kw")):
                        fail("노선도 정거장 %s 의 rule 이 비었습니다" % st["n"])
                    if r.get("from") and not DATE.match(r["from"]):
                        fail("노선도 rule from 형식 오류(%s): %r" % (st["n"], r["from"]))
                    if r.get("to") and not DATE.match(r["to"]):
                        fail("노선도 rule to 형식 오류(%s): %r" % (st["n"], r["to"]))
                    if r.get("from") and r.get("to") and r["from"] > r["to"]:
                        fail("노선도 rule 기간이 거꿔지지 않았습니다(%s): %s~%s" % (st["n"], r["from"], r["to"]))
                    for d in r.get("dates") or []:
                        if not DATE.match(d):
                            fail("노선도 rule 날짜 형식 오류(%s): %r" % (st["n"], d))
                ns.append(st["n"])
        # 2026-12-29 새 정거장 48~50을 기존 1~47 번호를 밀지 않고 기간에 맞는 자리(10월·11~12월)에 넣느라
        #   기간 순서와 번호 순서가 달라질 수 있다 — 번호는 1부터 빈 번호 없이 한 번씩만 쓰이면 통과.
        if sorted(ns) != list(range(1, len(ns) + 1)):
            fail("타임라인 정거장 번호가 1부터 빈 번호 없이 이어지지 않습니다: %r" % (sorted(ns)[:5],))
        # 합친 기록의 stations 핀이 실제 정거장 번호를 가리키는지
        for e in data["entries"]:
            for pin in e.get("stations") or []:
                if pin not in ns:
                    fail("기록 %s 의 stations 정거장 번호가 없습니다: %s" % (e["id"], pin))

    # 🎙 인터뷰 — 게시판 목록(날짜·매체) + 질문/답변 본문 + 원문 링크
    if "interviews" in data:
        ivs = data["interviews"]
        if not isinstance(ivs, list):
            fail("interviews 는 배열이어야 합니다")
        entry_ids = {e["id"] for e in data["entries"]}
        seen_iv = []
        for it in ivs:
            for k in ("id", "date", "outlet", "headline", "links"):
                if not it.get(k):
                    fail("인터뷰 항목에 %s 가 없습니다: %r" % (k, it.get("id")))
            if it["id"] in seen_iv:
                fail("인터뷰 id 중복: %s" % it["id"])
            seen_iv.append(it["id"])
            if not DATE.match(it["date"]):
                fail("인터뷰 날짜 형식 오류(%s): %r" % (it["id"], it["date"]))
            # 영상 인터뷰(kind: "video")는 글로 옮긴 Q&A가 아직 없을 수 있다 — 서면 인터뷰(kind: "text", 기본)는 Q&A 필수
            kind = it.get("kind") or "text"
            if kind not in ("video", "text"):
                fail("인터뷰 kind 는 video / text 만: %s" % it["id"])
            if "qa" in it and not isinstance(it["qa"], list):
                fail("인터뷰 qa 는 배열이어야 합니다: %s" % it["id"])
            if kind == "text" and (not isinstance(it.get("qa"), list) or not it["qa"]):
                fail("서면 인터뷰 Q&A 가 비었습니다: %s" % it["id"])
            for qa in it.get("qa") or []:
                if not isinstance(qa, dict) or not str(qa.get("q", "")).strip() or not str(qa.get("a", "")).strip():
                    fail("인터뷰 Q&A 의 질문·답변이 비었습니다: %s" % it["id"])
            for k in ("embed", "videoUrl", "dur"):
                if k in it and (not isinstance(it[k], str) or not it[k].strip()):
                    fail("인터뷰 %s 는 빈 문자열일 수 없습니다: %s" % (k, it["id"]))
            for k in ("embed", "videoUrl"):
                if k in it and not URL.match(it[k]):
                    fail("인터뷰 %s 주소 오류: %s" % (k, it["id"]))
            for k in ("issue", "headline", "deck", "byline", "photoNote", "lang"):
                if k in it and (not isinstance(it[k], str) or not it[k].strip()):
                    fail("인터뷰 %s 는 빈 문자열일 수 없습니다: %s" % (k, it["id"]))
            for ph in it.get("photos") or []:
                if not isinstance(ph, str) or not (URL.match(ph) or
                        (ph.startswith("assets/") and ph.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))):
                    fail("인터뷰 사진 경로 오류(%s): %r" % (it["id"], ph))
            for l in it["links"]:
                if not l.get("label") or not URL.match(str(l.get("url", ""))):
                    fail("인터뷰 링크 오류(%s): %r" % (it["id"], l))
            if it.get("entryId") and it["entryId"] not in entry_ids:
                fail("인터뷰가 가리키는 기록이 없습니다(%s): %s" % (it["id"], it["entryId"]))
            # 2026-12-29 인터뷰 본문 슬라이드의 첫 칸이 되는 영상 인터뷰(video 객체) — 썸네일·재생 주소·연결 기록
            vid = it.get("video")
            if vid is not None:
                if not isinstance(vid, dict):
                    fail("인터뷰 video 는 객체여야 합니다(%s)" % it["id"])
                for k in ("videoUrl", "embed", "sourceUrl"):
                    if k in vid and (not isinstance(vid[k], str) or not URL.match(vid[k])):
                        fail("인터뷰 video %s 주소 오류(%s): %r" % (k, it["id"], vid.get(k)))
                vt = vid.get("thumb")
                if vt and not (isinstance(vt, str) and (URL.match(vt) or
                        (vt.startswith("assets/") and vt.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))))):
                    fail("인터뷰 video 썸네일 경로 오류(%s): %r" % (it["id"], vt))
                if vid.get("entryId") and vid["entryId"] not in entry_ids:
                    fail("인터뷰 video 가 가리키는 기록이 없습니다(%s): %s" % (it["id"], vid["entryId"]))
                if "dur" in vid and (not isinstance(vid["dur"], (int, float)) or isinstance(vid["dur"], bool)):
                    fail("인터뷰 video dur 는 숫자여야 합니다(%s): %r" % (it["id"], vid["dur"]))
            # 2026-12-29 인터뷰 → 타임라인 정거장 연결 (정거장 상세에 '인터뷰 보기' 카드로 Q&A 전문을 연다)
            if "station" in it:
                if not isinstance(it["station"], int) or isinstance(it["station"], bool):
                    fail("인터뷰 station 은 정거장 번호 정수여야 합니다(%s): %r" % (it["id"], it["station"]))
                if "route" in data:
                    rns = [st["n"] for p in data["route"]["periods"] for st in p["stations"]]
                    if it["station"] not in rns:
                        fail("인터뷰 station 정거장 번호가 없습니다(%s): %s" % (it["id"], it["station"]))

    for s in data["schedule"]:
        for k in ("date", "title"):
            if not s.get(k):
                fail("schedule 항목에 %s 없음: %r" % (k, s))
        if not DATE.match(s["date"]):
            fail("schedule 날짜 형식 오류: %r" % s["date"])
        if s.get("endDate") and not DATE.match(s["endDate"]):
            fail("schedule endDate 형식 오류: %r" % s["endDate"])
        if "calLabel" in s:
            if not isinstance(s["calLabel"], str) or not s["calLabel"].strip():
                fail("schedule calLabel 이 비었습니다: %r" % s.get("date"))
            if len(s["calLabel"]) > 6:
                fail("schedule calLabel 은 6자 이내(%s): %r" % (s["date"], s["calLabel"]))


    # 🧩 정거장 고정 박스 — 4칸 규칙과 '빠진 기록 없음' 검사
    check_station_boxes(data, fail)
    return data


def inject(data):
    html = INDEX.read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if "</script" in payload.lower():
        fail("archive.json 에 </script 문자열이 있어 그대로 심을 수 없습니다")
    new, n = BLOCK.subn(lambda m: m.group(1) + payload + m.group(3), html, count=1)
    if n != 1:
        fail("index.html 에서 오프라인 사본 블록을 찾지 못했습니다")
    if new != html:
        INDEX.write_text(new, encoding="utf-8")
        print("index.html 오프라인 사본 갱신 (%.1f KB)" % (len(payload) / 1024))
    else:
        print("index.html 오프라인 사본 최신 상태")


def main():
    data = load()
    if "--check" not in sys.argv:
        inject(data)
    links = sum(len(e.get("links", [])) for e in data["entries"])
    dates = [e["date"] for e in data["entries"]] + [e["dateTo"] for e in data["entries"] if e.get("dateTo")]
    nstations = len([st for p in (data.get("route") or {}).get("periods", []) for st in p.get("stations", [])])
    print(
        "archive.json OK — 기록 %d건 · 링크 %d개 · 일정 %d건 · 공식링크 %d개 · 전신샷 %d착장 · 타임라인 %d정거장 · 기간 %s ~ %s"
        % (len(data["entries"]), links, len(data["schedule"]), len(data["official"]),
           len(data.get("looks") or []), nstations, min(dates), max(dates))
    )


if __name__ == "__main__":
    main()
