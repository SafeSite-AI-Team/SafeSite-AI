# SafeSite AI — Phase 8.2.9B Security Verification

**Date:** 2026-12-24 *(Finalized Phase 8.2.9E Step 5 — `2026-12-24T08:18:28Z`; prior timestamps preserved)*  
**Status:** **`PASS` (with noted `PENDING` non-programmatic checks)** — Signatures, OneDrive isolation, container sizes, `NTFS` mounts, dummy-file write/read/SHA-256, remount persistence, final safe dismount, and Search crawl-scope checks **`PASS`**; GUI `AES`/`HMAC-SHA-512` properties, distinct-password attestation, and host `C:` Device Encryption remain **`PENDING`/`UNVERIFIED`**.

---

## 1. Security Verification Matrix

| Control | Required Standard | Actual Verified Result | Status |
|---|---|---|:---:|
| **Official binary & provenance** | Official IDRIX release only (no mirrors) | `winget` manifest `IDRIX.VeraCrypt 1.26.31`; MSI SHA-256 `6b0dbcc1d6910ec9f045689dd29172b4ae825b5fdcdae1a2d5f1e5b692782265`. **All 4 installed files verified `Valid` (Phase 8.2.9C):** `VeraCrypt.exe` (`8,262,944` B), `VeraCrypt Format.exe` (`8,234,272` B), `VeraCryptExpander.exe` (`7,587,104` B) signed **`CN=IDRIX SARL, Paris, FR`**; `veracrypt.sys` (`669,368` B) signed **`Microsoft Windows Hardware Compatibility Publisher`** (WHQL). Service `veracrypt` = **`Running`**. | **`PASS`** |
| **Duplicate temp installer cleanup** | No stray installer clutter | Temporary `VeraCrypt_Setup_x64_1.26.31.msi` copy removed (`TEMP_MSI_REMOVED=True`). | **`PASS`** |
| **Storage directory outside OneDrive** | `C:\SafeSite_Local_Data\` outside every OneDrive root | Verified **`STORAGE_DIR=True`**, **`DIR_ATTRS=Directory`** (no `ReparsePoint`), **`OUTSIDE_ONEDRIVE=True`**, **`CHILD_COUNT=0`**. | **`PASS`** |
| **Windows CLI secure password check (Phase 8.2.9C)** | Verify whether safe non-arg password prompt exists | **Verified NO safe CLI `/create` prompt exists on Windows:** `VeraCrypt Format.exe` lacks Linux/macOS `--stdin`/`--text` support; `/create` without `/password` exited `1`, and `/p` exposes plaintext in process lists. Therefore automated creation is **refused**. | **`PASS`** *(safe refusal)* |
| **Zero password exposure** | No passwords in CLI args, scripts, env vars, logs, repo, or chat | Verified: CLI `/create` omitted `/password` (exited `1`); zero passwords generated, read, captured, logged, or requested in chat. | **`PASS`** |
| **No unattended/auto-mount config** | No stored passwords or scheduled mounts | Verified: none created. | **`PASS`** |
| **No destructive header actions** | Do not wipe headers / crypto-erase | Verified: none performed. | **`PASS`** |
| **Host Device Encryption / BitLocker claim** | Do not claim full-disk encryption | Explicitly noted: **Device Encryption / BitLocker status for `C:` remains UNVERIFIED.** | **`PASS`** *(accurate reporting)* |
| **`pilot_vault.vc` exists & size = `15 GB`** | `15 GiB` (`16,106,127,360` bytes) | **`EXISTS=True`**, **`16,106,127,360` bytes** (`15.0000 GiB` / `15,360 MiB`), `OUTSIDE_ONEDRIVE=True`. | **`PASS`** |
| **`consents_vault.vc` exists & size = `500 MB`** | `500 MiB` (`524,288,000` bytes) | **`EXISTS=True`**, **`524,288,000` bytes** (`0.4883 GiB` / `500.00 MiB`), `OUTSIDE_ONEDRIVE=True`. | **`PASS`** |
| **NTFS filesystems & initial mounts (`V:`, `W:`)** | Both ready `NTFS` volumes | `V:\` **`NTFS`** (`15,359.75 MiB` total / `15,312.05 MiB` free); `W:\` **`NTFS`** (`499.75 MiB` total / `483.53 MiB` free); `0` pre-existing user items. | **`PASS`** |
| **AES + SHA-512 GUI confirmation** | `AES` + `HMAC-SHA-512` in VeraCrypt *Volume Properties* | Not programmatically readable from unmounted container header or NTFS metadata; user to confirm visually on remount. | **`PENDING`** |
| **Dummy-file write / read-back / SHA-256 & first dismount** | Hash match + clean disappearance of `V:` / `W:` | `V:` `114` B (`0099A6F8...4021EDD`) `HASH_MATCH=True`; `W:` `117` B (`D707FD96...885495`) `HASH_MATCH=True`; graceful dismount exit `0`, `V_AFTER_DISMOUNT=False`, `W_AFTER_DISMOUNT=False`. | **`PASS`** |
| **Remount persistence check & final safe dismount (`V:`, `W:`)** | Dummy files & SHA-256 survive remount; clean final dismount | Verified **`2026-12-24T08:18:23Z`**: `V_FILE_EXISTS=True`, `V_CONTENT_MATCH=True`, `V_HASH_MATCH=True` (`0099A6F8...4021EDD`); `W_FILE_EXISTS=True`, `W_CONTENT_MATCH=True`, `W_HASH_MATCH=True` (`D707FD96...885495`); dummy files **retained**. Final dismount **`08:18:28Z`**: exit `0`/`0`, `V_AFTER_FINAL_DISMOUNT=False`, `W_AFTER_FINAL_DISMOUNT=False`, only `C:\` mounted. | **`PASS`** |
| **Windows Search exclusion (`V:`, `W:`)** | Exclude mounted letters where feasible | Read-only check of `WorkingSetRules` (`52` rules): **`VW_MATCHES=0`** (neither `V:` nor `W:` indexed). | **`PASS`** |

---

## 2. Operational Reminder Once Created
- Windows **Fast Startup** was verified enabled (`HiberbootEnabled=1`, Phase 8.2.9A) — always **explicitly dismount `V:` and `W:`** inside VeraCrypt before sleep/shutdown/restart.
- Never place real consented footage inside the vaults until Device Encryption is checked and Phase 8.2.5 `G1`/`G2` legal/consent/safety approvals are signed.
