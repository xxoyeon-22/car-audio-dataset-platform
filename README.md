# claude-code-for-vs-code

이 저장소에는 서로 무관한 두 개의 하위 프로젝트가 있습니다.

## 1. 자동차 위치 오디오 데이터셋 구축 플랫폼 (`src/`, `main.ipynb`, `run.py`)

자동차 소리 기반 음원 위치 추정(Sound Source Localization) 모델 학습용 데이터셋을
구축하는 도구입니다. WAV(또는 MP3 — 자동으로 WAV 변환) 파일을 사용자가 지정한 초 단위로
분할하고 방향(자유 입력)/거리(미터)/차종/장소 라벨을 붙여 `dataset/`에 저장합니다.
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

화이트 톤에 블루 포인트를 준 깔끔한 UI로 파일 업로드, 라벨 설정, 데이터셋 현황을 한 화면에서 처리합니다
(`.streamlit/config.toml`에서 테마 색상 조정 가능).

### 실행 — Jupyter 노트북

```bash
jupyter notebook main.ipynb
```

### 실행 — 스크립트

```bash
python run.py --input recording.wav --seconds 5 --direction 정면 --distance 3.5 --car-type 현대 --place 백화점
```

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
