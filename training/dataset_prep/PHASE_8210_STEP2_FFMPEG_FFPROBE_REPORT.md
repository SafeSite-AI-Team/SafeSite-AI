# SafeSite AI — Phase 8.2.10 Step 2: FFmpeg / FFprobe Environment Verification Report

**Date:** `2026-12-24` (`CHECK_TS_UTC=2026-12-24T08:21:12Z`)  
**Mode:** Strictly read-only environment & dependency audit (**zero software installed/upgraded/uninstalled, zero PATH or environment-variable edits, zero edits to source code, `.env`, MongoDB, datasets, `best.pt`, or VeraCrypt containers; zero real footage processed**).  
**Correction note:** Verified on disk that only **one** Phase 8.2.9E report exists: [PHASE_829E_VERIFICATION_REPORT.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_829E_VERIFICATION_REPORT.md) (`7,787` bytes). The duplicate listing in the prior chat reply was a link typo only (no duplicate file was created).

---

## Executive Verdict: **`NOT INSTALLED — PENDING APPROVAL`** *(Core OpenCV Runtime Available; Standalone CLI Missing)*

- **Standalone `ffmpeg.exe` & `ffprobe.exe`:** **NOT installed** (`PATH`, common install folders, and `winget list` all confirmed absent).
- **Existing SafeSite AI backend video pipeline:** **Unaffected / compatible today** — it uses **`opencv-python-headless 4.14.0.94`** with OpenCV's bundled prebuilt FFmpeg library (`opencv_videoio_ffmpeg4140_64.dll`, `avcodec 61.19.100`, `avformat 61.7.100`), not standalone CLI binaries.
- **Privacy-preserving pilot ingest (Phase 8.2.5 / 8.2.6):** **`PENDING`** standalone `ffmpeg` + `ffprobe` for lossless audio/metadata stripping (`-an -map_metadata -1 -c:v copy`), stream/tag verification, and H.264 remuxing.

---

## 1. Standalone Binary, Path & Version Checks (Read-Only)

| # | Check | Result | Exact Evidence | Status |
|---:|---|---|---|:---:|
| 1 | `ffmpeg` installed (PATH) | Not found | `Get-Command ffmpeg` → **`FFMPEG_FOUND=False`** | **`PENDING`** *(not installed)* |
| 2 | `ffprobe` installed (PATH) | Not found | `Get-Command ffprobe` → **`FFPROBE_FOUND=False`** | **`PENDING`** *(not installed)* |
| 3 | Common install locations (`8` checked) | None found | Absent: `C:\ffmpeg\bin`, `C:\Program Files\ffmpeg\bin`, `C:\Program Files (x86)\ffmpeg\bin`, `C:\ProgramData\chocolatey\bin`, `%LOCALAPPDATA%\Microsoft\WinGet\Links`, `%LOCALAPPDATA%\Microsoft\WinGet\Packages`, `%USERPROFILE%\scoop\shims`. Checked `Downloads`: no `ffmpeg.exe`/`ffprobe.exe`. | **`PASS`** *(confirmed absent)* |
| 4 | `winget list --name FFmpeg` | Not installed | `No installed package found matching input criteria.` | **`PASS`** *(confirmed absent)* |
| 5 | Basic `-version` commands | Not runnable | Binaries absent — cannot verify CLI versions or codec flags (`libx264`, etc.). | **`PENDING`** |
| 6 | User & System `PATH` audit *(read-only, unmodified)* | No FFmpeg entries | **`USER_PATH_HAS_FFMPEG=False`**, **`SYS_PATH_HAS_FFMPEG=False`**. Confirmed `winget` (`WindowsApps`) and `DockerDesktop\resources\bin` present in User PATH; `Git\cmd` and `WSL\` present in System PATH. *(Zero PATH changes made.)* | **`PASS`** |

---

## 2. Project Dependencies & Codebase References Audit

| Location | Inspected Findings | References Standalone `ffmpeg`/`ffprobe` CLI? |
|---|---|---:|
| `backend/requirements.txt` | Lists **`opencv-python-headless>=4.10.0,<5.0.0`** (installed: **`4.14.0.94`**) + `numpy` + `lap`. Zero references to `ffmpeg`, `ffprobe`, `imageio`, `moviepy`, or `av`/`pyav`. | **No** |
| `backend/.venv` installed packages | Matching packages: **`[('opencv-python-headless', '4.14.0.94')]`**. No Python `ffmpeg` / `ffprobe` / `imageio` / `moviepy` / `av` wrappers installed. | **No** |
| OpenCV bundled FFmpeg runtime | **`opencv_videoio_ffmpeg4140_64.dll`** · `Video I/O: FFMPEG: YES (prebuilt binaries)` · **`avcodec: 61.19.100`** · **`avformat: 61.7.100`**. | Bundled DLL only (no CLI executables) |
| `backend/app/core/config.py` | Configures `video_max_upload_mb = 200`, `video_allowed_extensions = [".mp4", ".avi", ".mov", ".mkv", ".webm"]`, `video_frame_interval = 5`, `ppe_temporal_window_frames = 3`, `incident_dedup_cooldown_seconds = 30.0`, `tracker_max_missing_frames = 15`. Zero `ffmpeg`/`ffprobe` settings. | **No** |
| `backend/app/vision/video_reader.py` | Defines `configure_ffmpeg_logging()` (sets **`OPENCV_FFMPEG_LOGLEVEL=-8`** via `os.environ` and Windows `msvcrt._putenv` to suppress C-level stderr handle corruption `0xC0000008` under pytest!). Uses `cv2.VideoCapture` for `probe_video_metadata()` and `iter_sampled_frames()`. | **No** (OpenCV DLL logging only) |
| `backend/app/services/video_service.py` | Uses `cv2.VideoCapture` (`cap.set(...)`) for frame/evidence capture. | **No** |
| `backend/app/workers/{protocol.py,vision_worker.py}` | Propagates `OPENCV_FFMPEG_LOGLEVEL=-8` to the isolated vision worker and invokes `configure_ffmpeg_logging()`. | **No** |
| `training/dataset_prep/video_extract.py` | Uses `cv2.VideoCapture` + `cv2.imencode(".jpg", ...)` to extract sampled frames with SHA-256 provenance. | **No** |
| `frontend/package.json` | Zero references to `ffmpeg` or `ffprobe`. | **No** |
| `training/dataset_prep/PHASE_825_*.md` & `PHASE_826_*.md` | Reference standalone `ffmpeg` / `ffprobe` **only** for future pilot-footage hygiene (`-an -map_metadata -1 -c:v copy`, stream/tag auditing, `1 fps` keyframe extraction). | Yes (planned workflow only) |

---

## 3. Compatibility Assessment With SafeSite AI Video-Analysis Workflow

| Workflow Capability | Works Today (OpenCV Bundled DLL)? | Requires Standalone `ffmpeg`/`ffprobe`? | Notes |
|---|:---:|:---:|---|
| Upload probing (width, height, FPS, frame count, duration) | **Yes** | No | Handled by `probe_video_metadata()` across `.mp4`, `.avi`, `.mov`, `.mkv`, `.webm` (subject to OpenCV codec support). |
| Streaming frame sampling (`frame_interval`) for isolated YOLO worker | **Yes** | No | Handled by `iter_sampled_frames()` with guaranteed `cap.release()`. |
| Dataset frame extraction (`1 fps` / interval JPEGs) | **Yes** | Optional | `training/dataset_prep/video_extract.py` works today, though `ffmpeg` offers faster/flexible scaling & format control. |
| **Lossless audio stripping (`-an`) & GPS/EXIF/container metadata removal (`-map_metadata -1 -c:v copy`)** | **No** | **Yes (`ffmpeg`)** | OpenCV `VideoWriter` re-encodes video only (lossy, codec-limited on Windows `mp4v`) and does not guarantee full metadata inspection/sanitization. |
| **Forensic stream/tag verification (confirm zero audio stream, zero GPS/serial/encoder tags)** | **No** | **Yes (`ffprobe`)** | OpenCV cannot enumerate container metadata tags, audio streams, or exact color/profile metadata. |
| **Browser/CVAT-friendly H.264 remux/transcode (`libx264`)** | **No** | **Yes (`ffmpeg`)** | Needed if site cameras produce H.265/HEVC, proprietary wrappers, or VFR files that fail smooth seeking in CVAT/browsers. |
| **Conflict risk with `backend/.venv`?** | — | **Low / None** | Standalone `ffmpeg.exe`/`ffprobe.exe` installs outside `backend/.venv` and does **not** touch `opencv-python-headless`, `torch`, `numpy`, or `faiss-cpu` DLLs! *(Keep `OPENCV_FFMPEG_LOGLEVEL=-8` unchanged.)* |

---

## 4. Recommended Next Step (Awaiting Explicit Approval)

If you want to complete **Step 2 installation** cleanly and reversibly without touching `backend/.venv`:
1. Approve installing the official static user-scope build via `winget` (e.g., `Gyan.FFmpeg` — typically installs under `%LOCALAPPDATA%\Microsoft\WinGet\` with **no** UAC/admin prompt and **no** change to `backend/.venv`).
2. Verify `ffmpeg -version`, `ffprobe -version`, SHA-256 / package publisher, and PATH visibility in a fresh shell.
3. Run a **harmless synthetic-only dry run** (zero real worker footage, zero VeraCrypt writes) confirming `-an -map_metadata -1 -c:v copy`, `ffprobe` zero-audio/zero-metadata audit, and `1 fps` keyframe extraction.

*(Optional: keep `Step 2` deferred if you only plan to read already-sanitized MP4s via OpenCV — though `ffmpeg`/`ffprobe` is strongly recommended before handling any real consented pilot video.)*

---

## 5. Non-Modification & Integrity Confirmation
- Zero software installed, upgraded, or uninstalled.
- Zero `PATH` or environment-variable modifications.
- Zero modifications to source code, `.env`, MongoDB, datasets, `best.pt`, or VeraCrypt containers (`pilot_vault.vc` / `consents_vault.vc` remain dismounted).
- Zero real worker footage processed.
- All prior Phase 8.2.9B / 8.2.9E reports and timestamps preserved untouched.

**STOP GATE:** Awaiting explicit approval before any `ffmpeg`/`ffprobe` installation or next phase.
