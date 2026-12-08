#!/usr/bin/env python3
"""archive.json 에 실제 사진 경로(thumb/thumbs)를 붙인다."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
DATA = ROOT / "archive.json"

MAP = {
    "2026-12-01-behind-macau": ["2026-12-01-behind-macau-1"],
    "2026-12-01-officecrush-schedule": ["2026-12-01-officecrush-schedule-1"],
    "2026-12-01-officecrush-press": ["2026-12-01-officecrush-press-2", "2026-12-01-officecrush-press-1"],
    "2026-11-30-officecrush-poster-ig": ["2026-11-30-officecrush-poster-ig-1"],
    "2026-11-30-officecrush-reels-intern": ["2026-11-30-officecrush-reels-1"],
    "2026-11-30-officecrush-reels-ceo": ["2026-11-30-officecrush-reels-2"],
    "2026-11-30-officecrush-comingsoon": ["2026-11-30-officecrush-comingsoon-1", "2026-11-30-officecrush-comingsoon-2"],
    "2026-11-30-showroom-open": ["2026-11-30-showroom-open-%d" % i for i in range(1, 7)],
    "2026-11-28-macau-finale": ["2026-11-28-macau-finale-1"],
    "2026-11-26-instagram": ["2026-11-26-instagram-1", "2026-11-26-instagram-2"],
    "2026-11-25-infilm": ["2026-11-25-infilm-1"],
    "2026-11-24-instagram": ["2026-11-24-instagram-1", "2026-11-24-instagram-2"],
    "2026-11-23-valentino-beijing": ["2026-11-23-valentino-beijing-1"],
    "2026-11-20-mtn-airport": ["2026-11-20-mtn-airport-1", "2026-11-20-mtn-airport-2"],
    "2026-11-19-dududo-promo": ["2026-11-19-dududo-promo-1"],
    "2026-11-14-instagram": ["2026-11-14-instagram-1", "2026-11-14-instagram-2"],
    "2026-11-14-mma": ["2026-11-14-mma-1"],
    "2026-11-11-ellemen-interview": [],
    "2026-11-10-ellemen-cover": ["2026-11-10-ellemen-cover-2", "2026-11-10-ellemen-cover-3"],
    "2026-11-09-photobook": ["2026-11-09-photobook-2"],
    "2026-11-09-photoexhibition-press": ["2026-11-09-photoexhibition-press-1"],
    "2026-11-06-ellemen-teaser": ["2026-11-06-ellemen-teaser-1"],
    "2026-10-31-bangkok": ["2026-10-31-bangkok-1"],
}


def main():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    data.setdefault("profile", {}).update({
        "role": "배우 · 1인 기획사 INUFF COMPANY 대표",
        "intro": "공식 계정·보도에 실제로 올라온 순간만 기록합니다",
        "photo": "assets/profile.jpg",
    })
    missing = []
    for e in data["entries"]:
        names = MAP.get(e["id"], [])
        paths = []
        for n in names:
            p = ASSETS / (n + ".jpg")
            if p.exists():
                paths.append("assets/" + p.name)
            else:
                missing.append(n)
        if paths:
            e["thumbs"] = paths
            e["thumb"] = paths[0]
        else:
            e.pop("thumbs", None)
            e.pop("thumb", None)
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    have = sum(1 for e in data["entries"] if e.get("thumbs"))
    pics = sum(len(e.get("thumbs", [])) for e in data["entries"])
    print("기록 %d건 중 사진 있는 기록 %d건 · 이미지 %d장" % (len(data["entries"]), have, pics))
    if missing:
        print("없는 파일:", missing)


if __name__ == "__main__":
    main()
