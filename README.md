# siwoo-archive

## 🕒 탁상시계(포토프레임) 모드

헤더 우측 `🕒 탁상시계` 버튼을 누르면 화면 전체가 사진 액자(StandBy)가 됩니다. (2026-12-10)

- **사진**: `archive.json` 의 `entries[].thumbs` 가운데 실제 이미지 파일만 모아 슬라이드합니다.
  영상·유튜브·Drive 전용처럼 사진이 없는 기록과 `goods`(구매품) 컷은 빠집니다.
  사진은 `object-fit: contain` 으로 잘리지 않게 가운데에 두고, 뒤에는 같은 사진을 `blur(28px)` 어둡게 깔아 채웁니다. 전환은 0.9초 페이드.
- **시계**: 좌하단에 `HH:MM` + `M월 D일 요일` 을 반투명 미니 카드로 작게, 우하단에 `배우 · 날짜 · 출처` 를 작게 표시합니다.
- **컨트롤 바**: 화면을 터치하면 위쪽에 떴다가 4초 뒤 스스로 사라집니다.
  `시우` / `윤식` / `같이` · `10초` / `20초` / `30초` / `1분` · `랜덤` / `최신순` · 전체화면 · 닫기(✕, Esc).
- **상대 배우 사진**: 두 사이트가 같은 호스트(`wwg0021-sudo.github.io`)에 있어, 상대 사이트의
  `.../<이름>-archive/archive.json` 을 fetch 해 오고 사진 상대 경로에는 그 사이트 base URL 을 붙입니다
  (GitHub Pages 가 `Access-Control-Allow-Origin: *` 를 주므로 CORS 문제 없음).
- **화면 꺼짐 방지**: `navigator.wakeLock.request('screen')` — 지원하지 않는 환경에서는 조용히 넘어갑니다.
- 선택(배우·간격·순서)은 `localStorage` 의 `archive-clock:<사이트>` 에 기억합니다. 여는 기본값은 자기 사이트 배우.
- 코드 위치: `index.html` 의 `CLOCK-CSS` / `CLOCK-UI` / `CLOCK-JS` 블록. `build.py` 는 `boot-fallback` 블록만 다시 쓰므로 이 블록들은 그대로 남습니다.
