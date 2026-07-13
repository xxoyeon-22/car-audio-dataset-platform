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
    refresh_label_presets,
)
from src.converter import ensure_wav
from src.label_config import resolve_code, set_dataset_dir
from src.segment_store import CSV_HEADERS, SegmentLabel, save_segment, count_metadata_rows, truncate_metadata
from src.segmentation import generate_grid_regions, region_signature
from src.streamlit_components import audio_bytes_to_data_url, waveform_regions
from src.ui_theme import apply_theme
from src.vad import detect_active_regions

DIRECT_INPUT_OPTION = "✏️ 직접 입력"

st.set_page_config(page_title="구간 라벨링", page_icon="🎧", layout="wide")
apply_theme()

st.title("구간 라벨링")
st.caption(
    "먼저 라벨(브러시)을 정한 뒤, 그 라벨을 구간에 칠하듯 적용합니다. "
    "구간은 드래그로 직접 만들거나, N초 그리드 분할 또는 무음 구간 자동 감지(VAD)로 한 번에 만들 수 있습니다."
)

presets = get_label_presets()


def _brush_field(label_text: str, options: list, key_prefix: str, numeric: bool = False):
    """프리셋 드롭다운 + '직접 입력' 옵션을 함께 제공하는 브러시 입력 필드."""
    choice = st.selectbox(label_text, [*options, DIRECT_INPUT_OPTION], key=f"{key_prefix}_select")
    if choice != DIRECT_INPUT_OPTION:
        return choice
    if numeric:
        return st.number_input(f"{label_text} 직접 입력", min_value=0.0, step=0.1, key=f"{key_prefix}_custom")
    return st.text_input(f"{label_text} 직접 입력", key=f"{key_prefix}_custom")


def _is_label_complete(label: SegmentLabel) -> bool:
    """직접 입력으로 값을 비워둔 경우를 걸러내기 위한 완결성 검사."""
    return bool(str(label.direction).strip()) and label.distance_m > 0 and \
        bool(str(label.car_type).strip()) and bool(str(label.place).strip())


# ---- 1. 입력 파일 (새 파일이면 작업 상태 초기화) ----
st.subheader("1. 입력 파일")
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
        source_name=uploaded_file.name,
        samples=samples,
        samplerate=samplerate,
        channels=samples.shape[1],
        audio_url=audio_bytes_to_data_url(wav_bytes),
    )

if not has_segment_workspace():
    st.info("먼저 WAV 또는 MP3 파일을 업로드해주세요.")
    st.stop()

duration_sec = len(st.session_state.seg_samples) / st.session_state.seg_samplerate

# ---- 2. 현재 라벨 (브러시) ----
st.subheader("2. 현재 라벨 (브러시)")
st.caption(
    "여기서 고른 라벨이 새로 만드는 구간에 자동으로 적용됩니다. 이미 만든 구간도 '다시 칠하기'로 바꿀 수 있습니다. "
    "프리셋에 없는 값은 '직접 입력'을 선택해 그 자리에서 입력할 수 있습니다."
)

b1, b2 = st.columns(2)
with b1:
    brush_direction = _brush_field("방향", [p["value"] for p in presets["directions"]], "brush_direction")
    brush_distance = _brush_field("거리(m)", [p["value"] for p in presets["distances"]], "brush_distance", numeric=True)
with b2:
    brush_car_type = _brush_field("차종", [p["value"] for p in presets["car_types"]], "brush_car_type")
    brush_place = _brush_field("장소", [p["value"] for p in presets["places"]], "brush_place")

current_brush_label = SegmentLabel(brush_direction, float(brush_distance), brush_car_type, brush_place)
brush_ready = _is_label_complete(current_brush_label)
if not brush_ready:
    st.warning("⚠️ 직접 입력 필드를 모두 채워야 이 라벨을 구간에 사용할 수 있습니다.")

# ---- 3. 구간 자동 생성 ----
st.subheader("3. 구간 자동 생성 (선택)")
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

# ---- 4. 파형 / 스펙트로그램 ----
st.subheader("4. 파형 / 스펙트로그램")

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
    key="seg_waveform",
)
returned_regions = result.get("regions", [])
returned_sig = region_signature(returned_regions)
wanted_sig = region_signature(st.session_state.seg_regions)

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
    unlabeled = [r for r in returned_regions if get_region_label(r) is None]
    if unlabeled and brush_ready:
        paint_region_labels(unlabeled, current_brush_label)
# else: 방금 보낸 강제 동기화(그리드/VAD/undo 등)가 프론트엔드에 아직 반영되기 전의 지연 응답 -> 무시

# ---- 5. 구간 목록 ----
st.subheader("5. 구간 목록")

sorted_regions = sorted(st.session_state.seg_regions, key=lambda r: r["start"])

if not sorted_regions:
    st.info("위에서 구간을 만들어주세요 (드래그 / 그리드 분할 / VAD).")

for idx, region in enumerate(sorted_regions):
    label = get_region_label(region)
    label_text = (
        f"{label.direction} / {label.distance_m}m / {label.car_type} / {label.place}"
        if label else "⚠️ 라벨 없음 (다시 칠하기를 눌러주세요)"
    )
    info_col, repaint_col, delete_col = st.columns([5, 1, 1])
    with info_col:
        duration = region["end"] - region["start"]
        st.markdown(
            f"**구간 {idx + 1}**: {region['start']:.2f}s - {region['end']:.2f}s "
            f"({duration:.2f}초) — {label_text}"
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

dataset_dir_input = st.text_input(
    "저장 위치 (폴더 경로)", value=presets.get("dataset_dir", "dataset"), key="dataset_dir_field",
    help="세그먼트 wav 파일과 metadata.csv가 저장될 폴더입니다. 상대/절대 경로 모두 가능합니다.",
)
if dataset_dir_input.strip() and dataset_dir_input != presets.get("dataset_dir", "dataset"):
    try:
        set_dataset_dir(dataset_dir_input)
        presets = refresh_label_presets()
    except ValueError as e:
        st.error(str(e))
DATASET_DIR = Path(presets.get("dataset_dir", "dataset"))

st.caption("**파일로 저장**은 위 폴더에 직접 기록합니다. **zip으로 내보내기**는 디스크에 쓰지 않고 바로 다운로드만 제공합니다 (서로 독립적입니다).")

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
    use_underscore = presets["use_underscore"]
    csv_rows_before = count_metadata_rows(DATASET_DIR)

    saved_paths: list[Path] = []
    skipped = 0
    for region in sorted_regions:
        label = get_region_label(region)
        if label is None or not _is_label_complete(label):
            skipped += 1
            continue

        start_sample = max(0, round(region["start"] * samplerate))
        end_sample = min(len(samples), round(region["end"] * samplerate))
        if end_sample <= start_sample:
            continue

        codes = [
            resolve_code(presets, "directions", label.direction),
            resolve_code(presets, "distances", label.distance_m),
            resolve_code(presets, "car_types", label.car_type),
            resolve_code(presets, "places", label.place),
        ]

        segment = samples[start_sample:end_sample]
        out_path = save_segment(
            DATASET_DIR, segment, samplerate, channels, label, codes, use_underscore,
            st.session_state.seg_source_name, region["start"], region["end"],
        )
        saved_paths.append(out_path)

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
    use_underscore = presets["use_underscore"]
    source_name = st.session_state.seg_source_name

    buffer = io.BytesIO()
    combo_seq: dict[str, int] = {}
    csv_rows = []
    skipped = 0

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for region in sorted_regions:
            label = get_region_label(region)
            if label is None or not _is_label_complete(label):
                skipped += 1
                continue

            start_sample = max(0, round(region["start"] * samplerate))
            end_sample = min(len(samples), round(region["end"] * samplerate))
            if end_sample <= start_sample:
                continue

            codes = [
                resolve_code(presets, "directions", label.direction),
                resolve_code(presets, "distances", label.distance_m),
                resolve_code(presets, "car_types", label.car_type),
                resolve_code(presets, "places", label.place),
            ]
            sep = "_" if use_underscore else ""
            combo_key = sep.join(codes)
            combo_seq[combo_key] = combo_seq.get(combo_key, 0) + 1
            filename = f"{sep.join([*codes, f'{combo_seq[combo_key]:03d}'])}.wav"

            segment = samples[start_sample:end_sample]
            wav_buffer = io.BytesIO()
            sf.write(wav_buffer, segment, samplerate, format="WAV")
            zf.writestr(filename, wav_buffer.getvalue())

            duration = (end_sample - start_sample) / samplerate
            csv_rows.append([
                filename, source_name, f"{region['start']:.3f}", f"{region['end']:.3f}",
                label.direction, label.distance_m, label.car_type, label.place,
                combo_key, f"{duration:.3f}", samplerate, st.session_state.seg_channels,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ])

        sub_buffer = io.StringIO()
        writer = csv.writer(sub_buffer)
        writer.writerow(CSV_HEADERS)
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
