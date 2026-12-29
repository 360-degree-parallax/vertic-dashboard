# 운영 대시보드

30분마다 자료를 모아 비밀번호로 잠근 페이지를 만듭니다. 저장소가 공개이므로 실적, 원가, 키, 원본 보고서는 올리지 않습니다. 자료는 모두 `.enc`로 암호화합니다.

## 처음 설정

1. **Settings → Pages → Source**에서 `GitHub Actions`를 고릅니다.
2. **Settings → Secrets and variables → Actions**에 아래 값을 넣습니다.

| 이름 | 값 |
|---|---|
| `PAGE_PASSWORD` | 페이지를 열 비밀번호. 12자 이상 |
| `DATA_KEY` | 자료 잠금 키 |
| `COUPANG_VENDOR_ID` | 쿠팡 업체코드 |
| `COUPANG_ACCESS_KEY` | 쿠팡 Access Key |
| `COUPANG_SECRET_KEY` | 쿠팡 Secret Key |

3. **Actions → 대시보드 갱신 → Run workflow**를 누릅니다.

공개 저장소의 예약 실행은 60일 동안 활동이 없으면 멈출 수 있습니다. 멈추면 Actions 화면에서 다시 켭니다.
