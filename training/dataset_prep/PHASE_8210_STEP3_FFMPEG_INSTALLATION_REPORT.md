# SafeSite AI — Phase 8.2.10 Step 3: Standalone FFmpeg / FFprobe Installation & Synthetic Dry-Run Report

**Date:** `2026-12-24`  
**Final Verdict:** **`PASS`**  
**Scope:** Install verified `Gyan.FFmpeg` outside `backend/.venv`, verify executables/versions/codecs, run a **harmless synthetic-only** audio/metadata-stripping & H.264 compatibility dry run inside conversation scratch storage, and confirm zero changes to `backend/.venv`, `best.pt`, datasets, `.env`, MongoDB, application code, or VeraCrypt containers.

---

## 1. WinGet Package Identity & Installation Verification (`PASS`)

| Field | Verified Value |
|---|---|
| Package ID | **`Gyan.FFmpeg`** (`--source winget`, exact match) |
| Version | **`9.1`** (Release Date: `2026-11-20`) |
| Publisher / Author | `Gyan` / `Gyan Doshi` (`https://www.gyan.dev/`) |
| License | **`GPL-3.0`** (`https://www.ffmpeg.org/legal.html`) |
| Installer Type | `portable (zip)` — no admin/kernel driver, installed outside `backend/.venv` |
| Installer URL | `https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-full_build.zip` |
| Manifest SHA-256 | `f9a83be8f97b8989a223a15e4af234accd0842bacf7c126af5a3aae759785e48` |
| WinGet Hash Verification | **`Successfully verified installer hash`** (`exit 0`, duration `3m 19s`) |
| Command-line aliases added | `ffmpeg`, `ffplay`, `ffprobe` (`Path` environment variable updated by WinGet; open a new shell to inherit automatically) |

### Installed Executable Paths & Versions
- **`ffmpeg.exe`:** `C:\Users\vamsi\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe` (`231,078,400` bytes)
  - Version: **`ffmpeg version 9.1-full_build-www.gyan.dev`** (`gcc 16.2.0`, MSYS2, `--enable-gpl --enable-version3 --enable-static --enable-libx264 --enable-libx265`)
- **`ffprobe.exe`:** `C:\Users\vamsi\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffprobe.exe` (`230,862,848` bytes)
  - Version: **`ffprobe version 9.1-full_build-www.gyan.dev`** (`gcc 16.2.0`, MSYS2)
- **Codec capability checks:** `HAS_LIBX264=True`, `HAS_H264_DECODER=True`.

---

## 2. Synthetic Dry-Run Commands & Verified Results (`PASS`)

All dry-run media were generated strictly inside conversation scratch storage (`C:\Users\vamsi\.gemini\antigravity\brain\3e09193d-a4ea-42ee-a59a-990b2c7d5e4c\scratch\ffmpeg_dryrun\`) — outside the repository, outside `OneDrive\`, and outside VeraCrypt vaults. Zero real footage or PII used.

### Commands Executed
1. **Generate synthetic source (video + sine audio + dummy GPS/comment/artist/title tags):**
   ```powershell
   ffmpeg -y -v error -f lavfi -i "testsrc=duration=3:size=640x360:rate=25" -f lavfi -i "sine=frequency=440:duration=3" -c:v libx264 -pix_fmt yuv420p -c:a aac -metadata title="SYNTHETIC_TEST" -metadata comment="DUMMY_TAG_TO_STRIP" -metadata location="+00.0000+00.0000/" -metadata artist="DUMMY_ENCODER" synthetic_raw.mp4
   ```
2. **Standard lossless strip (`-an -map_metadata -1 -c:v copy`):**
   ```powershell
   ffmpeg -y -v error -i synthetic_raw.mp4 -an -map_metadata -1 -c:v copy -movflags +faststart synthetic_clean_std.mp4
   ```
3. **Strict lossless strip *(recommended for future pilot ingest)*:**
   ```powershell
   ffmpeg -y -v error -i synthetic_raw.mp4 -an -map_metadata -1 -map_chapters -1 -c:v copy -fflags +bitexact -flags:v +bitexact -movflags +faststart synthetic_clean_strict.mp4
   ```
4. **H.264 compatibility transcode (`1280×720`, `yuv420p`, `libx264`):**
   ```powershell
   ffmpeg -y -v error -i synthetic_clean_strict.mp4 -vf "scale=1280:720" -c:v libx264 -preset fast -crf 23 -pix_fmt yuv420p -an -map_metadata -1 -fflags +bitexact -movflags +faststart synthetic_h264_compat.mp4
   ```
5. **Stream/metadata probe & lossless packet-hash check:**
   - `ffprobe -v error -print_format json -show_format -show_streams <file>`
   - `ffmpeg -v error -i <file> -map 0:v:0 -c copy -f md5 -`

### Measured Outputs Table

| Artifact | Exit | Size (B) | Streams (`ffprobe`) | Video Spec | Audio? | Dummy / Encoder Tags | Video Stream MD5 | OpenCV `cv2.VideoCapture` Check |
|---|---:|---:|---:|---|---:|---|---|---|
| `synthetic_raw.mp4` | `0` | `51,031` | **`2`** | `h264 High@L3.0`, `640×360`, `25 fps`, `75` f, `yuv420p` | **Yes** (`aac`, 44.1 kHz mono) | `title`, `artist`, `comment`, `location`, `location-eng`, `encoder=Lavf63.16.100` | `8391aed5a00ac85019ccd17db0356bc0` | `(True, 640, 360, 25.0, 75, True)` |
| `synthetic_clean_std.mp4` | `0` | `22,765` | **`1`** | `h264 High@L3.0`, `640×360`, `25 fps`, `75` f, `yuv420p` | **No** | Dummy tags **removed**; keeps `encoder=Lavf63.16.100` | **`8391aed5a00ac85019ccd17db0356bc0` (`MATCH=True`)** | `(True, 640, 360, 25.0, 75, True)` |
| `synthetic_clean_strict.mp4` | `0` | `22,728` | **`1`** | `h264 High@L3.0`, `640×360`, `25 fps`, `75` f, `yuv420p` | **No** | Dummy tags **removed** & **`encoder` tag omitted** *(brand tags only)* | **`8391aed5a00ac85019ccd17db0356bc0` (`MATCH=True`)** | `(True, 640, 360, 25.0, 75, True)` |
| `synthetic_h264_compat.mp4` | `0` | `62,801` | **`1`** | `h264 High@L3.1`, `1280×720`, `25 fps`, `75` f, `yuv420p` | **No** | Zero dummy tags *(stream tag `encoder=Lavc libx264`, no version)* | *(re-encoded, expected diff)* | `(True, 1280, 720, 25.0, 75, True)` |

**Key takeaway:** Use the **strict lossless strip** command (`-an -map_metadata -1 -map_chapters -1 -c:v copy -fflags +bitexact -flags:v +bitexact -movflags +faststart`) for future consented pilot ingest — verified bit-identical video stream (`MATCH=True`), zero audio stream, and zero dummy/GPS/encoder-version tags.

---

## 3. Non-Modification & Integrity Checks (`PASS`)

| Protected Item | Pre-Install | Post-Install | Status |
|---|---|---|:---:|
| `opencv-python-headless` | `4.14.0.94` | `4.14.0.94` | **`PASS`** |
| `torch` | `2.16.0` | `2.16.0` | **`PASS`** |
| `numpy` | `2.4.6` | `2.4.6` | **`PASS`** |
| `faiss-cpu` | `1.10.0` | `1.10.0` | **`PASS`** |
| `backend/storage/models/best.pt` SHA-256 | `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863` | `6EB301B36D1C9B5AD3DDA145EEDE4C8360220A812F2D84DED2D426F478B5E863` | **`PASS`** |
| VeraCrypt vaults (`V:\`, `W:\`) | Dismounted (`False`/`False`) | Dismounted (`False`/`False`) | **`PASS`** |
| `.env`, MongoDB, datasets, app source | Untouched | Untouched | **`PASS`** |

*(License note: `Gyan.FFmpeg` full build is `GPL-3.0`. Using it as a separate external CLI utility for local dataset preparation does not modify SafeSite AI's backend packages; review GPL obligations before bundling or redistributing the binary itself.)*

---

**STOP GATE:** Standalone `ffmpeg` / `ffprobe` (`9.1`) are installed and verified on synthetic media only. Awaiting explicit approval before any pilot-video processing or next setup step (`Step 3` `.wslconfig` / Docker Desktop / `Step 4` localhost-only CVAT).
