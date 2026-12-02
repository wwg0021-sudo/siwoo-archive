# 박시우 ARCHIVE

박시우(`@parksiwooo_`) 공식 활동을 날짜 타임라인·갤러리·프로필/일정으로 모은 독립 페이지.
이 저장소(`wwg0021-sudo/siwoo-archive`)는 **GitHub Pages** 로 배포되어
**`https://wwg0021-sudo.github.io/siwoo-archive/`** 로 열린다. (2026-12-02 `Heesw` 저장소의
`siwoo/` 폴더에서 분리 — 대시보드·Netlify 크레딧과 무관하게 따로 배포된다.)

```
/
  index.html    화면 (CSS·JS 포함, 외부 라이브러리 없음)
  archive.json  기록 데이터 — 새 소식은 여기에만 추가
  build.py      archive.json → index.html 오프라인 사본 심기 + 검증
  assets/       실제 사진 (원문에서 내려받아 800px JPEG 로 저장) + profile.jpg
```

## 화면 구성

- 상단: 동그란 프로필 사진(`assets/profile.jpg`) + 이름·인증 배지 + 한 줄 소개
- 그 아래 가로 스크롤 플랫폼 탭 — 전체 / 인스타 / 샤오홍슈 / 공식·X / 유튜브·기사
- 타임라인: 왼쪽 날짜 컬럼(연도·MM.DD·요일) + 세로 선·보라 점, 오른쪽 카드
- 카드: 플랫폼 칩 + 종류/시간 + 제목·요약 + 사진 썸네일(가로 슬라이드, 2장 이상은 +N)
- 같은 날 올라온 기록(사진첩 제외)이 2건 이상이면 **하루 1장의 통합 카드**(`.daybundle`)로 모인다.
  머리줄에 포함된 플랫폼 칩(중복 제거)·건수(`5건`)·시간대 요약(`16:02~17:13`), 제목은 항목의
  `bundleTitle`이 있으면 그 이름(예: 전시장·행사), 없으면 그날 첫 기록의 제목을 쓴다. 본문에는 그날 모든
  기록의 썸네일이 **가로 슬라이드**(`overflow-x:auto`)로 나열되고, 썸네일 왼쪽 위에 플랫폼 아이콘 배지
  (인스타·샤오홍슈·X·유튜브·기사·사진첩)가 붙는다. 사진이 없는 기록은 플랫폼 색 타일로 자리를 지킨다.
  사진첩(`fan`) 기록은 소장 묶음이라 묶지 않고 단독 카드로 남는다(예: '소장 영상 18편').
- 썸네일을 누르면 **상세 모달**: 큰 사진 + 플랫폼 배지 · 날짜·시각 · 제목 · 요약 · 태그(수정 가능) ·
  `▶ 영상 보기`/`↗ 원문` 링크 · 사진 메모. `‹ ›`(좌우 스와이프·방향키)는 그날 카드 안에서만 넘어가고,
  넘길 때 상세정보도 함께 바뀐다.
- 갤러리: 2열 그리드, 좌상단 플랫폼 태그 · 하단 날짜 · 종류 아이콘 · 제목
- 미니 캘린더: 날짜를 누르면 달력 바로 아래에 그날의 일정(시간·장소/메모)·여행 구간·기록 건수가 펼쳐진다.
  같은 날짜를 다시 누르면 닫히고, `타임라인에서 보기 ↓`로 그날 기록으로 이동한다. 아직 기록이 없는
  미래 일정(12/18 훠궈, 2027-01 투어 등)도 일정내용이 그대로 보인다.
- 수정 메모: 큰 사진(라이트박스) 안에서 그 사진에, 카드의 `💬 메모` 버튼으로 기록 단위로 메모를 남긴다.
  메모가 있는 사진엔 💬 배지, 카드엔 `💬 메모 N` 표시가 붙고, 하단 플로팅 바의 `📋 수정 메모 N건`
  → `복사`로 `- [기록ID | 날짜 | 사진파일명] 메모` 형식 텍스트를 클립보드로 내보낸다(안 되면 텍스트 박스).
  메모는 `localStorage`(`siwoo:memos`)에만 저장되고, `비우기`는 두 번 눌러 확인한다.

## 새 기록 추가 (매일)

`archive.json`의 `entries` 배열에 항목을 하나 넣고 `python3 build.py`를 한 번 돌린다.

```json
{
  "id": "2026-12-02-something",        // 날짜-슬러그, 중복 금지
  "date": "2026-12-02",                // YYYY-MM-DD
  "time": "16:00",                     // 선택
  "platform": "instagram",             // instagram | official | youtube | xiaohongshu | press
  "kind": "photo",                     // photo | video | news | event
  "media": true,                       // 갤러리에도 보이게 하려면 true
  "title": "제목",
  "bundleTitle": "두두두 서울 · 〈RE:BIRTH THE ATTITUDE〉",  // 선택: 그날 통합 카드의 제목
  "summary": "두세 문장 설명.",
  "tags": ["태그", "태그"],
  "thumbs": ["assets/2026-12-02-something-1.jpg"],   // 실제 사진 (없으면 그라데이션 폴백)
  "links": [{ "label": "원문", "url": "https://..." }]
}
```

- `build.py`가 id 중복, 날짜/시간 형식, platform 값, 링크 주소(`http(s)`), `bundleTitle` 값(비면 오류)을 검사하고
  문제가 있으면 이유를 알려주며 멈춘다. 통과하면 index.html 안의 오프라인 사본도 같이 갱신된다.
- 서버에서는 `index.html`이 `archive.json`을 직접 fetch하고, 파일을 그냥 열었을 때(file://)는
  심어 둔 사본을 쓴다 → 인터넷 없이도 열린다.
- 사진은 외부 핫링크 대신 `assets/`에 직접 저장한다(깨진 이미지·핫링크 차단 방지).
  X는 `api.fxtwitter.com`의 미디어 URL, 유튜브는 `i.ytimg.com/vi/<id>/maxresdefault.jpg`,
  인스타는 게시물 페이지의 이미지 URL(로그인 없이 열리는 공개 게시물)에서 받아
  Pillow로 가로 800px JPEG로 줄여 저장한다. 파일명은 `<기록 id>-<순번>.jpg`.
- 사진이 없는 기록은 플랫폼 색 그라데이션 + 종류 아이콘으로 표시된다.
- 일정은 `schedule`, 공식 계정 링크는 `official`, 프로필 문구는 `profile`에서 고친다.


### 영상 기록 (2026-12-02 추가)

영상은 리포지토리에 mp4를 넣지 않는다(GitHub 100MB 제한·용량). 대신
`assets/`에 800px 썸네일(JPEG q86)만 두고, 원본 mp4는 구글 드라이브
`시우/영상`(`19BL6OG5JdRyA45FxTS4PeoXT8yE3rBCz`)에 올려 항목에 연결한다.

```json
{
  "kind": "video",
  "thumbs": ["assets/2026-11-16-inuff-reel-....jpg"],
  "sourceUrl": "https://www.instagram.com/reel/.../",   // 원본 게시물
  "videoUrl": "https://drive.google.com/file/d/<id>/view",
  "embed": "https://drive.google.com/file/d/<id>/preview",  // 라이트박스 iframe
  "videos": [{ "thumb": "...", "name": "...", "videoUrl": "...", "embed": "...", "sourceUrl": "...", "dur": 12.3 }]
}
```

- 카드·갤러리에 `▶ 영상` 배지가 붙고, 상단 칩 `영상`으로 영상 기록만 골라 볼 수 있다.
- 카드의 `▶ 영상 보기`(또는 갤러리 타일)를 누르면 라이트박스에 드라이브 preview iframe이 뜬다.
  드라이브 링크가 없는 옛 영상 기록은 `sourceUrl`/원문 링크로 새 창에서 연다.

## 검증

```bash
python3 build.py            # 데이터 검사 + 사본 갱신
python3 build.py --check    # 검사만
python3 _test_logic.py      # QuickJS로 앱 스크립트 실행 — 타임라인/필터/검색/정렬/갤러리/프로필/캘린더 상세
```

`_test_logic.py`는 DOM을 최소 스텁으로 대신해 실제 렌더 HTML을 세는 방식이라, 렌더 함수를
건드렸을 때 회귀를 바로 잡아낸다.

## 배포

`main` 브랜치 루트를 그대로 서빙한다(빌드 단계 없음). 기록·사진을 고친 뒤 커밋해 `main`에
올리면 1~2분 안에 `https://wwg0021-sudo.github.io/siwoo-archive/` 에 반영된다.
