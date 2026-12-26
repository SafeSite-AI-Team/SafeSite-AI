# SafeSite AI — Phase 8.2 Dataset Inventory Report

**Date:** `2026-12-24`  
**Source Summary JSON (gitignored):** `training/dataset_work/manifests/audit_summary.json`

---

## 1. Split & Label Integrity Summary

| Dataset / Split | Images | Label Files | Missing / Orphan / Empty / Invalid | Total Boxes | Quality Pass / Flagged | Letterbox-Cropped | Primary Dimensions |
|---|---:|---:|---:|---:|---:|---:|---|
| **Ultralytics `train`** *(ref)* | `800` | `800` | `0 / 0 / 0 / 0` | `11,902` | `800 / 0` | `9` | `2048×1360` (294), `2048×1152` (113), `1360×2048` (113), `1152×2048` (113), `2048×2048` (112) |
| **Ultralytics `val`** *(ref)* | `200` | `200` | `0 / 0 / 0 / 0` | `2,961` | `200 / 0` | `6` | `2048×1360` (67), `2048×2048` (29), `2048×1152` (28), `1360×2048` (28), `1152×2048` (28) |
| **Ultralytics Total** *(ref)* | **`1,000`** | **`1,000`** | **`0 / 0 / 0 / 0`** | **`14,863`** | **`1,000 / 0`** | `15` | High-resolution |
| **`VincentGOURBIN` `valid`** | `164` | `164` | `0 / 0 / 0 / 0` | `1,065` | `163 / 1` (`OVEREXPOSED`) | **`145`** | `640×640` (164 — white-edge fit) |
| **`VincentGOURBIN` `test`** | `101` | `101` | `0 / 0 / 0 / 0` | `639` | `101 / 0` | **`88`** | `640×640` (101 — white-edge fit) |
| **`VincentGOURBIN` Total (eval)** | **`265`** | **`265`** | **`0 / 0 / 0 / 0`** | **`1,704`** | **`264 / 1`** | **`233` (87.9%)** | `640×640` letterboxed |

- **Only flagged image:** `valid/standing_8_11_23-39-_jpg.rf.e6dd608e91fdb3e0c9cdb1ec423ed67f.jpg` (`OVEREXPOSED`, `brightness_mean=236.95`, consistent with white-background studio cutout series).
- **Important note on `train` split of `VincentGOURBIN/ppe-detection`:** Intentionally **not** downloaded (contains `3,447` offline 3×-augmented images).

---

## 2. Reference Dataset Class Distribution (`Ultralytics Construction-PPE`, 12 Classes)

| ID | Class Name | `train` Boxes (`imgs`) | `val` Boxes (`imgs`) | Total Boxes | SafeSite AI Target? |
|---:|---|---:|---:|---:|:---:|
| `0` | `helmet` | `1,282` (`613`) | `294` (`146`) | `1,576` | **Yes** |
| `1` | `gloves` | `1,548` (`546`) | `381` (`136`) | `1,929` | No |
| `2` | `vest` | `1,476` (`644`) | `340` (`157`) | `1,816` | **Yes** |
| `3` | `boots` | `2,003` (`576`) | `481` (`155`) | `2,484` | No |
| `4` | `goggles` | `612` (`437`) | `139` (`102`) | `751` | No |
| `5` | `Person` | `1,962` (`791`) | `481` (`200`) | `2,443` | **Yes** |
| `6` | `no_helmet` | `634` (`337`) | `179` (`91`) | `813` | **Yes** |
| `7` | `no_goggle` | `265` (`227`) | `82` (`56`) | `347` | No |
| `8` | `no_gloves` | `839` (`340`) | `203` (`94`) | `1,042` | No |
| `9` | `no_boots` | `569` (`244`) | `178` (`71`) | `747` | No |
| `10` | `forklift` | `275` (`201`) | `73` (`46`) | `348` | No |
| `11` | `no_vest` | `437` (`300`) | `130` (`84`) | `567` | **Yes** |

---

## 3. External Candidate Class Distribution (`VincentGOURBIN/ppe-detection`, 5 Classes)

Exact verified `data.yaml` mapping (`names: ['helmet', 'no-helmet', 'no-vest', 'person', 'vest']`):

| Source ID | Source Name | Maps to `best.pt` ID / Name | `valid` Boxes (`imgs`) | `test` Boxes (`imgs`) | Total Boxes (`imgs`) |
|---:|---|---|---:|---:|---:|
| `0` | `helmet` | `0` / `helmet` | `317` (`129`) | `200` (`77`) | `517` (`206`) |
| `1` | `no-helmet` | `6` / `no_helmet` | `59` (`31`) | `38` (`25`) | **`97` (`56`)** |
| `2` | `no-vest` | `11` / `no_vest` | `139` (`69`) | `78` (`43`) | `217` (`112`) |
| `3` | `person` | `5` / `Person` | `388` (`162`) | `233` (`101`) | `621` (`263`) |
| `4` | `vest` | `2` / `vest` | `162` (`71`) | `90` (`41`) | `252` (`112`) |
| — | **Total** | — | **`1,065`** | **`639`** | **`1,704`** |

> **Sample-size observation:** `no-helmet` has only **`97` bounding boxes across `56` images** (`valid + test`), before removing internal duplicates or watermarked/non-construction images. Confidence intervals for `no_helmet` recall will be wide.

---

## 4. Filename Series Breakdown (`VincentGOURBIN/ppe-detection` `valid + test`)

| Prefix Series | Image Count | Notes |
|---|---:|---|
| `ppe_*` | `215` (81.1%) | Mix of real site photos (e.g., `2018/04/12` timestamped rooftop photo `ppe_0591`), press photos (`ppe_0709`), and **watermarked `dreamstime` studio stock (`ppe_0188`)**. |
| `standing_8_11_23-*` | `44` (16.6%) | Likely white-background studio cutout series; sample `standing_8_11_23-13-` carries an **`alamy` commercial watermark** (`WXHFN6`). |
| `12*` | `6` (2.3%) | Unclassified small batch; requires visual inspection. |

`258` unique base names (before `.rf.<hash>`) exist across `265` images (`6` duplicated base names: `standing_8_11_23-66-` ×3; `-18-`, `-20-`, `-44-`, `-65-`, `-7-` ×2 each).

---

## 5. Generated Hash Manifests (Gitignored)

All manifests saved read-only under `training/dataset_work/manifests/`:
- `download_summary.json` — archive/file provenance metadata
- `reference_train_hashes.csv` (`394,207` bytes; `1,000` rows — SHA-256, `dhash_raw`, `dhash_cropped`, `dhash_raw_flip`, `dhash_cropped_flip`, quality metrics, box counts)
- `external_candidate_hashes.csv` (`116,766` bytes; `265` rows — same schema)
- `audit_summary.json` (`11,230` bytes)
- `duplicate_lists.json` (`56,729` bytes)
- `duplicate_review_queue.csv` (`25,644` bytes)
