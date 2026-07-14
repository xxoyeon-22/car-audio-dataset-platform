"""구간 라벨링 페이지 - 라벨(브러시)을 먼저 정하고, 그 라벨을 구간에 "칠"합니다.

구간은 세 가지 방식으로 만들 수 있습니다: 파형 위 드래그, N초 간격 그리드 분할, 무음 구간 자동 감지(VAD).
새로 만들어지는 구간에는 그 시점에 선택된 "현재 라벨(브러시)"이 자동으로 적용됩니다.
"""

from __future__ import annotations

import csv
import io
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

import soundfile as sf
import streamlit as st

from src.app_state import (
    apply_forced_regions,
    get_label_presets,
    get_region_label,
    has_segment_workspace,
    init_segment_workspace,
    paint_region_labels,
    prune_region_labels,
    push_region_history,
)
from src.auth import require_password
from src.converter import ensure_wav
from src.segment_store import (
    SegmentLabel,
    build_csv_headers,
    codes_for_filename,
    count_metadata_rows,
    save_segment,
    truncate_metadata,
)
from src.segmentation import generate_grid_regions, region_signature
from src.streamlit_components import audio_bytes_to_data_url, waveform_regions
from src.ui_theme import apply_theme
from src.user_state import get_session_username
from src.vad import detect_active_regions

DIRECT_INPUT_OPTION = "✏️ 직접 입력"

st.set_page_config(page_title="구간 라벨링", page_icon="🎧", layout="wide")
apply_theme()
require_password()

st.title("구간 라벨링")
st.caption(
    "파일을 올리면 바로 파형이 보입니다. 드래그로 구간을 직접 만들거나, 아래 '구간 자동 생성'에서 "
    "N초 그리드 분할 / 무음 구간 자동 감지(VAD)로 한 번에 만들 수 있습니다. "
    "새 구간에는 '라벨 칠하기'에서 고른 현재 라벨이 자동으로 적용됩니다."
)

presets = get_label_presets()
DATASET_DIR = Path(presets.get("dataset_dir", "dataset"))
username = get_session_username(DATASET_DIR)
if username:
    st.caption(f"현재 사용자: **{username}** — 저장하는 세그먼트에 '사용자' 값으로 함께 기록됩니다(저장 위치와는 무관, 히스토리 페이지에서 확인 가능).")


def _brush_field(category: dict, key_prefix: str):
    """카테고리 정의에 따라 프리셋 드롭다운(+직접 입력) 또는 상시 직접 입력 필드를 렌더링합니다."""
    key = f"{key_prefix}_{category['key']}"
    if category["open_ended"]:
        if category["numeric"]:
            return st.number_input(category["label"], value=0.0, step=0.1, key=f"{key}_open")
        return st.text_input(category["label"], key=f"{key}_open")

    options = [item["value"] for item in category["items"]]
    choice = st.selectbox(category["label"], [*options, DIRECT_INPUT_OPTION], key=f"{key}_select")
    if choice != DIRECT_INPUT_OPTION:
        return choice
    if category["numeric"]:
        return st.number_input(f"{category['label']} 직접 입력", min_value=0.0, step=0.1, key=f"{key}_custom")
    return st.text_input(f"{category['label']} 직접 입력", key=f"{key}_custom")


def _is_label_complete(presets: dict, label: SegmentLabel) -> bool:
    """직접 입력으로 텍스트 값을 비워둔 경우를 걸러내기 위한 완결성 검사 (숫자는 0도 유효한 값으로 인정)."""
    for cat in presets["categories"]:
        if cat["numeric"]:
            continue
        if not str(label.values.get(cat["key"], "")).strip():
            return False
    return True


def _label_text(presets: dict, label: SegmentLabel | None) -> str:
    """구간 목록에 표시할 라벨 요약 문자열을 만듭니다."""
    if label is None:
        return "⚠️ 라벨 없음 (다시 칠하기를 눌러주세요)"
    return " / ".join(f"{cat['label']}={label.values.get(cat['key'])}" for cat in presets["categories"])


# ---- 1. 입력 파일 (새 파일이면 작업 상태 초기화) ----
st.subheader("1. 입력 파일")
input_mode = st.radio(
    "입력 방식", ["파일 업로드", "서버 로컬 경로 직접 지정"], horizontal=True, key="input_mode",
    help="아주 큰 현장 녹음 파일은 업로드 대신 서버에 이미 있는 경로를 직접 지정하면 용량 제한 없이 불러올 수 있습니다.",
)

new_source_name = None
if input_mode == "파일 업로드":
    uploaded_file = st.file_uploader("WAV 또는 MP3 파일 업로드", type=["wav", "mp3"], key="seg_uploader")
    if uploaded_file is not None and uploaded_file.name != st.session_state.get("seg_source_name"):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir) / uploaded_file.name
            tmp_path.write_bytes(uploaded_file.getvalue())
            try:
                wav_path = ensure_wav(tmp_path)
            except (RuntimeError, ValueError) as e:
                st.error(str(e))
                st.stop()
            samples, samplerate = sf.read(str(wav_path), dtype="float32", always_2d=True)
            wav_bytes = wav_path.read_bytes()

        init_segment_workspace(
            source_name=uploaded_file.name, samples=samples, samplerate=samplerate,
            channels=samples.shape[1], audio_url=audio_bytes_to_data_url(wav_bytes),
        )
else:
    local_path_str = st.text_input(
        "서버의 파일 경로", key="local_path_input", placeholder="예: D:/recordings/sample.wav",
    )
    if st.button("이 경로에서 불러오기", disabled=not local_path_str.strip()):
        local_path = Path(local_path_str.strip())
        if not local_path.exists() or not local_path.is_file():
            st.error(f"❌ 파일을 찾을 수 없습니다. 경로를 확인해주세요: {local_path}")
        elif local_path.suffix.lower() not in {".wav", ".mp3"}:
            st.error("❌ WAV 또는 MP3 파일만 지원합니다.")
        else:
            try:
                wav_path = ensure_wav(local_path)
            except (RuntimeError, ValueError) as e:
                st.error(str(e))
                st.stop()
            samples, samplerate = sf.read(str(wav_path), dtype="float32", always_2d=True)
            wav_bytes = wav_path.read_bytes()
            init_segment_workspace(
                source_name=local_path.name, samples=samples, samplerate=samplerate,
                channels=samples.shape[1], audio_url=audio_bytes_to_data_url(wav_bytes),
            )
            st.rerun()

if not has_segment_workspace():
    st.info("먼저 WAV 또는 MP3 파일을 업로드하거나 경로를 지정해주세요.")
    st.stop()

duration_sec = len(st.session_state.seg_samples) / st.session_state.seg_samplerate

with st.expander("🎙️ 녹음 장비 정보 (선택 — SSL 학습에 중요한 배열 정보)"):
    st.caption(
        f"현재 파일: 채널 수 {st.session_state.seg_channels}개, 샘플레이트 {st.session_state.seg_samplerate}Hz "
        "(파일에서 자동으로 읽음). 마이크 배열 정보는 채널 간 시간차(TDOA) 기반 위치 추정에 필요합니다."
    )
    mic_geometry = st.text_input(
        "마이크 배열 형태/배치", key="mic_geometry", placeholder="예: 선형(Linear) 4채널, 등간격",
    )
    mic_spacing_cm = st.number_input("마이크 간격(cm)", min_value=0.0, step=0.5, key="mic_spacing_cm")
    recording_device = st.text_input("녹음 장비", key="recording_device", placeholder="예: ReSpeaker USB 4-Mic Array")

# ---- 2. 파형 / 스펙트로그램 (업로드 직후 바로 표시) ----
st.subheader("2. 파형 / 스펙트로그램")

undo_col, clear_col = st.columns(2)
with undo_col:
    if st.button(
        "↩️ 구간 편집 취소 (Undo)", use_container_width=True, disabled=not st.session_state.seg_edit_history
    ):
        st.session_state.seg_regions = st.session_state.seg_edit_history.pop()
        prune_region_labels(st.session_state.seg_regions)
        st.session_state.seg_sync_token += 1
        st.rerun()
with clear_col:
    if st.button("🧹 구간 전체 지우기", use_container_width=True, disabled=not st.session_state.seg_regions):
        apply_forced_regions([])
        st.rerun()

result = waveform_regions(
    audio_url=st.session_state.seg_audio_url,
    regions=st.session_state.seg_regions,
    sync_token=st.session_state.seg_sync_token,
    channels=st.session_state.seg_channels,
    key="seg_waveform",
)
returned_regions = result.get("regions", [])
returned_sig = region_signature(returned_regions)
wanted_sig = region_signature(st.session_state.seg_regions)

pending_unlabeled: list[dict] = []
if returned_sig == wanted_sig:
    # 프론트엔드가 우리가 원하는 상태와 이미 일치 -> 실제 컴포넌트 id로 확정
    st.session_state.seg_regions = returned_regions
    st.session_state.seg_confirmed_regions_sig = returned_sig
    prune_region_labels(returned_regions)
elif returned_sig != st.session_state.seg_confirmed_regions_sig:
    # 프론트엔드에서 우리가 모르는 변경(드래그로 구간 생성/이동/삭제)이 실제로 일어남
    push_region_history()
    st.session_state.seg_regions = returned_regions
    st.session_state.seg_confirmed_regions_sig = returned_sig
    prune_region_labels(returned_regions)
    pending_unlabeled = [r for r in returned_regions if get_region_label(r) is None]
# else: 방금 보낸 강제 동기화(그리드/VAD/undo 등)가 프론트엔드에 아직 반영되기 전의 지연 응답 -> 무시

# ---- 3. 라벨 칠하기 (브러시) ----
with st.expander("🖌 라벨 칠하기 (현재 라벨 설정)", expanded=True):
    st.caption(
        "여기서 고른 라벨이 새로 만드는 구간에 자동으로 적용됩니다. 이미 만든 구간도 '다시 칠하기'로 바꿀 수 있습니다. "
        "프리셋에 없는 값은 '직접 입력'을 선택해 그 자리에서 입력할 수 있습니다."
    )
    brush_values: dict = {}
    cols = st.columns(2)
    for i, cat in enumerate(presets["categories"]):
        with cols[i % 2]:
            brush_values[cat["key"]] = _brush_field(cat, "brush")

    current_brush_label = SegmentLabel(brush_values)
    brush_ready = _is_label_complete(presets, current_brush_label)
    if not brush_ready:
        st.warning("⚠️ 직접 입력 필드를 모두 채워야 이 라벨을 구간에 사용할 수 있습니다.")

if pending_unlabeled and brush_ready:
    paint_region_labels(pending_unlabeled, current_brush_label)

# ---- 4. 구간 자동 생성 ----
with st.expander("✂️ 구간 자동 생성 (분할 옵션)"):
    grid_tab, vad_tab = st.tabs(["N초 그리드 분할", "무음 구간 자동 감지 (VAD)"])

    with grid_tab:
        st.caption("전체 길이를 일정한 초 단위로 균등하게 나눠 구간을 만들고, 현재 라벨을 모두 칠합니다.")
        interval = st.number_input("분할 간격(초)", min_value=0.1, value=5.0, step=0.5, key="grid_interval")
        if st.button("그리드 분할 실행", use_container_width=True, disabled=not brush_ready):
            grid = generate_grid_regions(duration_sec, interval)
            new_regions = [{"id": f"grid-{i}", "start": s, "end": e} for i, (s, e) in enumerate(grid)]
            apply_forced_regions(new_regions)
            paint_region_labels(new_regions, current_brush_label)
            st.rerun()

    with vad_tab:
        st.caption("에너지가 임계값보다 큰(무음이 아닌) 구간을 자동으로 찾아 구간을 만들고, 현재 라벨을 모두 칠합니다.")
        threshold_db = st.slider(
            "감지 민감도 (dBFS 임계값)", -60, -10, -40,
            help="이 값보다 조용하면 무음으로 판단합니다. 값이 클수록(0에 가까울수록) 더 큰 소리만 구간으로 잡습니다.",
            key="vad_threshold",
        )
        col_a, col_b = st.columns(2)
        with col_a:
            min_silence_len = st.slider(
                "최소 무음 길이 (ms)", 50, 3000, 300, step=50,
                help="이 길이 이상 조용해야 무음 구간으로 인정합니다. 값이 클수록 짧은 정적은 무시하고 구간을 이어 붙입니다.",
                key="vad_min_silence",
            )
        with col_b:
            keep_silence = st.slider(
                "여백 Padding (ms)", 0, 1000, 100, step=50,
                help="감지된 구간 앞뒤로 남길 여백입니다. 소리가 잘리지 않도록 여유를 둡니다.",
                key="vad_keep_silence",
            )
        if st.button("VAD 자동 감지 실행", use_container_width=True, disabled=not brush_ready):
            detected = detect_active_regions(
                st.session_state.seg_samples, st.session_state.seg_samplerate,
                threshold_db=threshold_db, min_silence_len_ms=min_silence_len, keep_silence_ms=keep_silence,
            )
            new_regions = [{"id": f"vad-{i}", "start": s, "end": e} for i, (s, e) in enumerate(detected)]
            apply_forced_regions(new_regions)
            paint_region_labels(new_regions, current_brush_label)
            st.rerun()

# ---- 5. 구간 목록 ----
st.subheader("5. 구간 목록")

sorted_regions = sorted(st.session_state.seg_regions, key=lambda r: r["start"])

if not sorted_regions:
    st.info("위에서 구간을 만들어주세요 (드래그 / 그리드 분할 / VAD).")

for idx, region in enumerate(sorted_regions):
    label = get_region_label(region)
    info_col, repaint_col, delete_col = st.columns([5, 1, 1])
    with info_col:
        duration = region["end"] - region["start"]
        st.markdown(
            f"**구간 {idx + 1}**: {region['start']:.2f}s - {region['end']:.2f}s "
            f"({duration:.2f}초) — {_label_text(presets, label)}"
        )
    with repaint_col:
        if st.button("🖌 다시 칠하기", key=f"repaint_{region['id']}", use_container_width=True, disabled=not brush_ready):
            paint_region_labels([region], current_brush_label)
            st.rerun()
    with delete_col:
        if st.button("🗑 삭제", key=f"del_{region['id']}", use_container_width=True):
            push_region_history()
            st.session_state.seg_regions = [r for r in st.session_state.seg_regions if r["id"] != region["id"]]
            prune_region_labels(st.session_state.seg_regions)
            st.session_state.seg_sync_token += 1
            st.rerun()

# ---- 6. 저장 ----
st.subheader("6. 저장")

st.caption(f"저장 위치: `{DATASET_DIR}` — 홈 화면의 '저장 위치'에서 바꿀 수 있습니다.")

st.caption(
    "**파일로 저장**은 위 폴더에 직접 기록합니다. **zip으로 내보내기**는 디스크에 쓰지 않고 바로 다운로드만 "
    "제공합니다 (서로 독립적입니다). 두 경우 모두 metadata.csv가 라벨의 단일 진실 소스이며, 파일명은 "
    "참고용 요약일 뿐입니다 — 학습 파이프라인은 파일명이 아니라 metadata.csv를 읽어야 합니다."
)

save_col, zip_col = st.columns(2)
with save_col:
    save_clicked = st.button(
        "💾 파일로 저장", type="primary", use_container_width=True, disabled=not sorted_regions
    )
with zip_col:
    zip_clicked = st.button(
        "🗜️ zip으로 내보내기", use_container_width=True, disabled=not sorted_regions
    )

if save_clicked:
    samples = st.session_state.seg_samples
    samplerate = st.session_state.seg_samplerate
    channels = st.session_state.seg_channels
    csv_rows_before = count_metadata_rows(DATASET_DIR)

    saved_paths: list[Path] = []
    skipped = 0
    try:
        for region in sorted_regions:
            label = get_region_label(region)
            if label is None or not _is_label_complete(presets, label):
                skipped += 1
                continue

            start_sample = max(0, round(region["start"] * samplerate))
            end_sample = min(len(samples), round(region["end"] * samplerate))
            if end_sample <= start_sample:
                continue

            segment = samples[start_sample:end_sample]
            out_path = save_segment(
                DATASET_DIR, segment, samplerate, channels, label, presets,
                st.session_state.seg_source_name, region["start"], region["end"],
                mic_geometry=mic_geometry, mic_spacing_cm=mic_spacing_cm, recording_device=recording_device,
                username=username,
            )
            saved_paths.append(out_path)
    except ValueError as e:
        st.error(str(e))
        saved_paths = []

    if saved_paths:
        st.session_state.seg_last_save = {"files": saved_paths, "csv_rows_before": csv_rows_before}
        st.success(f"✅ {len(saved_paths)}개 구간을 '{DATASET_DIR}'에 저장했습니다.")
    if skipped:
        st.warning(f"⚠️ 라벨이 없는 구간 {skipped}개는 건너뛰었습니다. '다시 칠하기'로 라벨을 채워주세요.")
    if not saved_paths and not skipped:
        st.warning("⚠️ 저장할 구간이 없습니다.")

if st.session_state.get("seg_last_save"):
    if st.button("↩️ 마지막 저장 취소", use_container_width=True):
        info = st.session_state.seg_last_save
        for p in info["files"]:
            if p.exists():
                p.unlink()
        truncate_metadata(DATASET_DIR, info["csv_rows_before"])
        st.session_state.seg_last_save = None
        st.success("마지막 저장을 취소했습니다.")
        st.rerun()

if zip_clicked:
    samples = st.session_state.seg_samples
    samplerate = st.session_state.seg_samplerate
    channels = st.session_state.seg_channels
    use_underscore = presets["use_underscore"]
    source_name = st.session_state.seg_source_name
    headers = build_csv_headers(presets)

    buffer = io.BytesIO()
    combo_seq: dict[str, int] = {}
    csv_rows = []
    skipped = 0

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for region in sorted_regions:
            label = get_region_label(region)
            if label is None or not _is_label_complete(presets, label):
                skipped += 1
                continue

            start_sample = max(0, round(region["start"] * samplerate))
            end_sample = min(len(samples), round(region["end"] * samplerate))
            if end_sample <= start_sample:
                continue

            codes = codes_for_filename(presets, label)
            sep = "_" if use_underscore else ""
            combo_key = sep.join(codes)
            combo_seq[combo_key] = combo_seq.get(combo_key, 0) + 1
            filename = f"{sep.join([*codes, f'{combo_seq[combo_key]:03d}'])}.wav"

            segment = samples[start_sample:end_sample]
            wav_buffer = io.BytesIO()
            sf.write(wav_buffer, segment, samplerate, format="WAV")
            zf.writestr(filename, wav_buffer.getvalue())

            duration = (end_sample - start_sample) / samplerate
            category_values = [label.values[cat["key"]] for cat in presets["categories"]]
            csv_rows.append([
                filename, source_name, f"{region['start']:.3f}", f"{region['end']:.3f}",
                *category_values,
                combo_key, f"{duration:.3f}", samplerate, channels,
                mic_geometry, mic_spacing_cm if mic_spacing_cm else "", recording_device, "대기",
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"), username,
            ])

        sub_buffer = io.StringIO()
        writer = csv.writer(sub_buffer)
        writer.writerow(headers)
        writer.writerows(csv_rows)
        zf.writestr("metadata.csv", sub_buffer.getvalue().encode("utf-8-sig"))

    if csv_rows:
        st.download_button(
            "⬇️ segment_export.zip 다운로드",
            data=buffer.getvalue(),
            file_name="segment_export.zip",
            mime="application/zip",
            type="primary",
            use_container_width=True,
        )
    if skipped:
        st.warning(f"⚠️ 라벨이 없는 구간 {skipped}개는 zip에서 제외했습니다.")
    if not csv_rows and not skipped:
        st.warning("⚠️ 내보낼 구간이 없습니다.")
