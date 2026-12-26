# SafeSite AI — Phase 8.2.9E VeraCrypt Verification & Persistence Testing Report

**Date:** 2026-12-24 *(Finalized `2026-12-24T08:18:28Z`)*  
**Final Verdict:** **`PASS`** *(All Phase 8.2.9E mount, NTFS, dummy-file, SHA-256 persistence, and final safe dismount checks passed. Unperformed non-programmatic checks — GUI *Volume Properties* `AES`/`HMAC-SHA-512`, distinct-password confirmation, and host `C:` Device Encryption — remain honestly marked `PENDING` / `UNVERIFIED`.)*  
**Containers under test:**
- Pilot vault: `C:\SafeSite_Local_Data\pilot_vault.vc` → **`V:`**
- Consent vault: `C:\SafeSite_Local_Data\consents_vault.vc` → **`W:`**

> **Strict accuracy note:** Steps **1–5** (including manual remount confirmation, post-remount SHA-256 persistence verification, and final safe dismount) are verified **`PASS`** with exact command evidence below. Dummy files were **retained** (not deleted). Non-programmatic checks not explicitly observed (GUI *Volume Properties* `AES`/`HMAC-SHA-512`, distinct-password attestation, and host `C:` Device Encryption) remain marked **`PENDING`** / **`UNVERIFIED`**.

---

## 1. Read-Only Verification (`PASS` — `2026-12-24T08:00:53Z`)

| Check | `pilot_vault.vc` (`V:`) | `consents_vault.vc` (`W:`) | Status |
|---|---|---|:---:|
| Container file exists | **`True`** (`C:\SafeSite_Local_Data\pilot_vault.vc`) | **`True`** (`C:\SafeSite_Local_Data\consents_vault.vc`) | **`PASS`** |
| Container file size | **`16,106,127,360` bytes** (`15.0000 GiB` / `15,360 MiB`) | **`524,288,000` bytes** (`0.4883 GiB` / `500.00 MiB`) | **`PASS`** |
| Outside OneDrive? | **`True`** (`OUTSIDE_ONEDRIVE=True`) | **`True`** (`OUTSIDE_ONEDRIVE=True`) | **`PASS`** |
| Drive letter mounted & ready | **`V:\`** (`MOUNTED=True`, `READY=True`, `TYPE=Fixed`) | **`W:\`** (`MOUNTED=True`, `READY=True`, `TYPE=Fixed`) | **`PASS`** |
| Filesystem | **`NTFS`** | **`NTFS`** | **`PASS`** |
| Total mounted volume capacity | **`16,105,861,120` bytes** (`15,359.75 MiB`) | **`524,021,760` bytes** (`499.75 MiB`) | **`PASS`** |
| Available free space (before test) | **`16,055,848,960` bytes** (`15,312.05 MiB`) | **`507,015,168` bytes** (`483.53 MiB`) | **`PASS`** |
| Existing user items (before test) | **`0`** (clean volume) | **`0`** (clean volume) | **`PASS`** |
| Windows Search crawl-scope rules (read-only) | `SEARCH_RULE_COUNT=52`, **`VW_MATCHES=0`** (not indexed) | `SEARCH_RULE_COUNT=52`, **`VW_MATCHES=0`** (not indexed) | **`PASS`** |
| Encryption / PRF (`AES` / `HMAC-SHA-512`) | Confirm visually in VeraCrypt GUI *Volume Properties* (not readable from unmounted file header or NTFS metadata) | Confirm visually in VeraCrypt GUI *Volume Properties* | **`PENDING`** *(user GUI)* |
| Host Device Encryption / BitLocker (`C:`) | Still **UNVERIFIED** — full-disk encryption is **not** claimed | Still **UNVERIFIED** | **`CONDITIONAL`** |

---

## 2. Dummy-File Write, Read-Back & SHA-256 Verification (`PASS`)

Harmless non-PII, non-footage text files were written (UTF-8 without BOM), read back verbatim, and SHA-256 hashed against the expected byte digest:

| Field | `V:` (`pilot_vault.vc`) | `W:` (`consents_vault.vc`) |
|---|---|---|
| Test file path | `V:\_safesite_phase829e_pilot_test.txt` | `W:\_safesite_phase829e_consents_test.txt` |
| File size | **`114` bytes** | **`117` bytes** |
| Read-back content match | **`True`** | **`True`** |
| Original SHA-256 | **`0099A6F8260F390174E02F9C6A0F94959973D31DD1F6727401D4FB9A74021EDD`** | **`D707FD968D64F6FDA997CBFA2D4D1AB10DB59E14E13D28E8F3AE0FA886885495`** |
| Expected-bytes SHA-256 match | **`True`** | **`True`** |
| Status | **`PASS`** | **`PASS`** |

---

## 3. Safe Dismount (`PASS` — `2026-12-24T08:10:30Z`)

Dismounted cleanly via official `C:\Program Files\VeraCrypt\VeraCrypt.exe` without accessing or passing passwords:

| Command / Check | Result | Status |
|---|---|:---:|
| `VeraCrypt.exe /d v /q /s` (graceful, no `/f`) | Exit code **`0`** | **`PASS`** |
| `VeraCrypt.exe /d w /q /s` (graceful, no `/f`) | Exit code **`0`** | **`PASS`** |
| `Test-Path V:\` (after 2 s wait) | **`False`** (disappeared) | **`PASS`** |
| `Test-Path W:\` (after 2 s wait) | **`False`** (disappeared) | **`PASS`** |
| Remaining mounted drives | **`C:\`** only | **`PASS`** |
| Container files intact on disk | `pilot_vault.vc`: **`16,106,127,360` B** (`2026-12-24 13:21:05`*)<br>`consents_vault.vc`: **`524,288,000` B** (`2026-12-24 13:25:30`*) | **`PASS`** |

*\*Note: VeraCrypt's default option "Preserve modification timestamp of file containers" keeps the container file's `LastWriteTime` unchanged on write/dismount; actual encrypted block persistence will be confirmed in Step 5 after remount.*

---

## 4. Manual Remount Checkpoint (`PASS`)

User manually remounted both containers privately through the official VeraCrypt GUI (`pilot_vault.vc` → **`V:`**, `consents_vault.vc` → **`W:`**). No password entry was automated, captured, or requested. *(GUI *Volume Properties* check for `AES`/`HMAC-SHA-512` was not separately attested by the user and remains `PENDING` below.)*

---

## 5. Post-Remount Persistence Verification & Final Safe Dismount (`PASS` — `2026-12-24T08:18:23Z` → `08:18:28Z`)

| Check | `V:` (`pilot_vault.vc`) | `W:` (`consents_vault.vc`) | Status |
|---|---|---|:---:|
| Drive reappears after manual remount | **`True`** (`V_READY=True`) | **`True`** (`W_READY=True`) | **`PASS`** |
| Filesystem after remount | **`NTFS`** (`16,105,861,120` B total / `16,055,848,960` B free) | **`NTFS`** (`524,021,760` B total / `507,015,168` B free) | **`PASS`** |
| Dummy file still present | **`True`** (`V:\_safesite_phase829e_pilot_test.txt`, **`114`** B) | **`True`** (`W:\_safesite_phase829e_consents_test.txt`, **`117`** B) | **`PASS`** |
| Read-back content match | **`True`** (`V_CONTENT_MATCH=True`) | **`True`** (`W_CONTENT_MATCH=True`) | **`PASS`** |
| Remounted SHA-256 | **`0099A6F8260F390174E02F9C6A0F94959973D31DD1F6727401D4FB9A74021EDD`** | **`D707FD968D64F6FDA997CBFA2D4D1AB10DB59E14E13D28E8F3AE0FA886885495`** | **`PASS`** |
| Matches original Step 2 SHA-256? | **`True`** (`V_HASH_MATCH=True`) | **`True`** (`W_HASH_MATCH=True`) | **`PASS`** |
| Dummy files retained *(not deleted per rule)* | **Retained** (no deletion performed) | **Retained** (no deletion performed) | **`PASS`** |
| Final safe dismount (`VeraCrypt.exe /d <l> /q /s`) | Exit **`0`** | Exit **`0`** | **`PASS`** |
| Drive letter disappeared after 2 s | **`V_AFTER_FINAL_DISMOUNT=False`** | **`W_AFTER_FINAL_DISMOUNT=False`** | **`PASS`** |
| Remaining mounted drives | **`C:\`** only | **`C:\`** only | **`PASS`** |
| Container files intact on disk | `16,106,127,360` B (`2026-12-24 13:21:05`) | `524,288,000` B (`2026-12-24 13:25:30`) | **`PASS`** |
| GUI *Volume Properties* (`AES` / `HMAC-SHA-512`) | Not attested by user | Not attested by user | **`PENDING`** |
| Separate passwords confirmed | Not attested by user (never requested/logged) | Not attested by user (never requested/logged) | **`PENDING`** |

**Preserved timestamps (UTC):** Initial check & Step 2 write/hash: `2026-12-24T08:00:53Z` · First safe dismount: `2026-12-24T08:10:30Z` · Step 5 remount verification: `2026-12-24T08:18:23Z` · Final safe dismount: `2026-12-24T08:18:28Z`.

---

## 6. Restrictions & Non-Modification Confirmation
- Zero passwords or recovery keys accessed, logged, captured, requested, or automated.
- Zero `SendKeys` or blind UI automation used.
- Zero real footage, worker info, or consent records stored.
- Zero existing files (including dummy test files) deleted or overwritten.
- Zero modifications to MongoDB, `.env`, `best.pt`, application source code, or datasets.
- Host `C:` Device Encryption / BitLocker status remains **unverified** (full-disk encryption is **not** claimed).
