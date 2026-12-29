# 운영 대시보드

컴퓨터의 수집 프로그램(`pc/`)이 쿠팡 판매·재고를 잠가 보내면, 깃허브가 원가를 합쳐 비밀번호로 잠근 페이지를 만듭니다. 저장소가 공개이므로 실적, 원가, 키, 원본 보고서는 올리지 않습니다. 자료는 모두 `.enc`로 암호화합니다.

## 처음 설정

1. **Settings → Pages → Source**에서 `GitHub Actions`를 고릅니다.
2. **Settings → Secrets and variables → Actions**에 아래 값을 넣습니다.

| 이름 | 값 |
|---|---|
| `PAGE_PASSWORD` | 페이지를 열 비밀번호. 12자 이상 |
| `DATA_KEY` | 자료 잠금 키 |

3. **Actions → 대시보드 갱신 → Run workflow**를 누릅니다.

## 쿠팡 수집

쿠팡은 등록한 IP에서만 API를 허용하므로 컴퓨터에서 수집합니다. `pc/start_windows.bat` 또는 `pc/start_mac.command`를 실행합니다. 쿠팡 키는 그 컴퓨터에만 저장됩니다.

공개 저장소의 예약 실행은 60일 동안 활동이 없으면 멈출 수 있습니다. 멈추면 Actions 화면에서 다시 켭니다.
