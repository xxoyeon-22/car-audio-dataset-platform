# claude-code-for-vs-code

이 저장소에는 서로 무관한 두 개의 하위 프로젝트가 있습니다.

## 1. 자동차 위치 오디오 데이터셋 구축 플랫폼 (`src/`, `main.ipynb`, `run.py`)

자동차 소리 기반 음원 위치 추정(Sound Source Localization) 모델 학습용 데이터셋을
구축하는 도구입니다. WAV(또는 MP3 — 자동으로 WAV 변환) 파일을 업로드해 "현재 라벨(브러시)"을
먼저 고르고, 그 라벨을 구간에 칠하듯 적용합니다(드래그 / N초 그리드 분할 / VAD 무음 자동 감지).
방향·거리·차종·장소는 모두 프리셋 드롭다운이며, 각 값에는 사용자가 정한 파일명 코드(예: 현대→H)가
붙어 있어 저장 시 `H_3.5m_F_D_001.wav` 같은 파일명 + `metadata.csv`로 기록됩니다.
자세한 사양은 [CLAUDE.md](CLAUDE.md)를 참고하세요.

MP3 입력을 사용하려면 [ffmpeg](https://ffmpeg.org/download.html)가 설치되어 PATH에 있어야 합니다.

### 설치

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 실행 — 웹 플랫폼 (Streamlit, 권장)

```bash
streamlit run streamlit_app.py
```

화이트 톤에 블루 포인트를 준 깔끔한 UI로, 왼쪽 사이드바에서 페이지를 전환합니다.

- **구간 라벨링** — 유일한 라벨링 작업 화면. 파일 업로드 → 방향·거리·차종·장소로 "현재 라벨"을
  지정(프리셋 드롭다운 또는 "✏️ 직접 입력"으로 그 자리에서 새 값 입력) → N초 그리드 분할 또는
  VAD(dBFS 임계값 / Min Silence Length / Keep Silence 조절 가능)로 구간을 한 번에 만들거나 파형
  위에서 직접 드래그 (새 구간에는 현재 라벨이 자동으로 칠해짐, 기존 구간은 "다시 칠하기"로 변경) →
  저장 위치(폴더 경로)를 직접 지정 → **"💾 파일로 저장"**(디스크에 기록)과 **"🗜️ zip으로 내보내기"**
  (다운로드만, 디스크 미기록) 중 필요한 것을 독립적으로 실행. 실행 취소(Undo)와 마지막 저장 취소를
  지원합니다.
- **라벨 설정** — 방향/거리/차종/장소 프리셋(표시값 + 파일명 코드)과 언더바 사용 여부를 한 화면에서
  통합 관리(추가·삭제)합니다. 라벨링 페이지의 모든 드롭다운은 여기 등록된 값만 보여줍니다(자유 텍스트
  입력 없음).
- **스펙트로그램 분석** — 저장된 세그먼트 하나를 골라 파형과 멜 스펙트로그램을 확인합니다.

(`.streamlit/config.toml`에서 테마 색상 조정 가능)

### 실행 — Jupyter 노트북 / 스크립트 (파일 전체를 초 단위로 균등 분할)

```bash
jupyter notebook main.ipynb
```

```bash
python run.py --input recording.wav --seconds 5 --direction 정면 --distance 3.5 --car-type 현대 --place 백화점
```

CLI/노트북은 파일 하나를 통째로 일정 초 단위로 잘라 동일 라벨을 붙이는 용도이며, 값은 역시
`label_config.json`에 등록된 프리셋 중에서만 선택할 수 있습니다.

## 2. FastAPI 웹 API 서버 (`app/`, `tests/`)

별도의 최소 FastAPI 보일러플레이트입니다.

### 설치

```bash
pip install -e ".[dev]"
```

### 실행

```bash
uvicorn app.main:app --reload
```

Health check: `GET /health`

### 테스트

```bash
pytest
```
