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


def fail(msg):
    sys.exit("✗ " + msg)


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
    for p in data["platforms"]:
        for k in ("id", "label", "emoji"):
            if not p.get(k):
                fail("platforms 항목에 %s 없음: %r" % (k, p))

    ids = [e.get("id") for e in data["entries"]]
    if len(ids) != len(set(ids)):
        dup = sorted({i for i in ids if ids.count(i) > 1})
        fail("entries id 중복: %r" % dup)

    for e in data["entries"]:
        for k in ("id", "date", "platform", "title", "summary"):
            if not e.get(k):
                fail("entries 항목에 %s 없음: %r" % (k, e.get("id")))
        if not DATE.match(e["date"]):
            fail("날짜 형식 오류(%s): %r" % (e["id"], e["date"]))
        if "bundleTitle" in e and (not isinstance(e["bundleTitle"], str) or not e["bundleTitle"].strip()):
            fail("bundleTitle 이 비었습니다: %s" % e["id"])
        if "noCal" in e and not isinstance(e["noCal"], bool):
            fail("noCal 은 true/false 만: %s" % e["id"])
        if "caption" in e:
            if not isinstance(e["caption"], str) or not e["caption"].strip():
                fail("caption 은 원문 글 문자열이어야 합니다(없으면 키를 빼세요): %s" % e["id"])
        if e["platform"] not in pids:
            fail("알 수 없는 platform(%s): %s" % (e["id"], e["platform"]))
        if e.get("time") and not re.match(r"^\d{2}:\d{2}$", e["time"]):
            fail("time 형식 오류(%s): %r" % (e["id"], e["time"]))
        links = e.get("links")
        if not isinstance(links, list) or not links:
            fail("links 가 비었습니다: %s" % e["id"])
        for l in links:
            if not l.get("label"):
                fail("링크 label 없음(%s)" % e["id"])
            if not URL.match(str(l.get("url", ""))):
                fail("링크 주소 오류(%s): %r" % (e["id"], l.get("url")))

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
    dates = [e["date"] for e in data["entries"]]
    print(
        "archive.json OK — 기록 %d건 · 링크 %d개 · 일정 %d건 · 공식링크 %d개 · 기간 %s ~ %s"
        % (len(data["entries"]), links, len(data["schedule"]), len(data["official"]),
           min(dates), max(dates))
    )


if __name__ == "__main__":
    main()
