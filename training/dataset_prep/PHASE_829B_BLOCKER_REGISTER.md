# SafeSite AI — Phase 8.2.9B Blocker Register

**Date:** 2026-12-24 *(Finalized Phase 8.2.9E Step 5 — `2026-12-24T08:18:28Z`)*  
**Phase Verdict:** **`PASS`** *(Phase 8.2.9B/8.2.9E vault setup, persistence & final safe dismount verified; non-programmatic GUI crypto/distinct-password checks & `C:` Device Encryption remain noted as `PENDING`/`OPEN`)*

---

| ID | Step | Severity | Issue / Root Cause | Status | Resolution Path |
|---|---|---|:---:|---|---|
| **VC-01** | Steps 3–4 | **INFO** | Containers created manually by the user via official VeraCrypt GUI (`pilot_vault.vc`: `16,106,127,360` B; `consents_vault.vc`: `524,288,000` B; both `NTFS`, outside OneDrive). | **RESOLVED (`PASS`)** | Confirm `AES` / `HMAC-SHA-512` in GUI *Volume Properties* during remount (`VC-03`). |
| **VC-02** | Steps 3–4 | **INFO** *(verified Phase 8.2.9C)* | Official Windows `VeraCrypt Format.exe` has **no `--stdin` or text-mode password prompt** (unlike Linux/macOS `--text`/`--stdin`; `veracrypt/VeraCrypt` `#1553`, `#1554`). `/create` without `/password` exited **`1`**, and `/p`/`/password` exposes passwords in process lists. | **CONFIRMED** | Do **not** automate container creation on Windows; use the official interactive GUI wizard exclusively. |
| **VC-03** | Step 5 | **INFO** | Initial mount (`V:`/`W:` `NTFS`), dummy-file write/read/SHA-256 (`08:00:53Z`), first dismount (`08:10:30Z`), manual remount persistence (`08:18:23Z`, **`V_HASH_MATCH=True`**, **`W_HASH_MATCH=True`**), dummy files retained, and final safe dismount (`08:18:28Z`, exit `0`, both disappeared) all **`PASS`**. Remaining visual check: confirm `AES`/`HMAC-SHA-512` in GUI *Volume Properties* and distinct passwords next time vaults are mounted. | **RESOLVED (`PASS`)** *(GUI properties `PENDING`)* | Optionally check *Volume Properties* (`AES`/`HMAC-SHA-512`) during next mount. |
| **VC-04** | Step 6 | **MEDIUM** | Windows Search crawl-scope read-only check **`PASS`** (`VW_MATCHES=0` of `52` rules). Host Device Encryption / BitLocker for `C:` remains **unverified** (Phase 8.2.9A/8.2.9F). | **`CONDITIONAL`** | Do not claim full-disk encryption; check *Settings → Privacy & security → Device encryption* before placing real data in unencrypted OS/Docker volumes. |
| **VC-05** | Carry-over | **BLOCKER** *(for real footage)* | Legal/consent/safety approvals (`G1`, `G2`, `G6`, `G7`) remain open. | **OPEN** | Complete before placing any real worker footage or consent PDFs into the vaults. |

---

## Completed / Cleared Items (`PASS`)
- **`IDRIX.VeraCrypt 1.26.31`** installed; all 4 binaries/driver verified **`Valid`** (`VeraCrypt.exe`, `VeraCrypt Format.exe`, `VeraCryptExpander.exe` signed `CN=IDRIX SARL`; `veracrypt.sys` WHQL-signed by Microsoft), service `Running`, temp MSI removed.
- **`C:\SafeSite_Local_Data\`** created (`DIR_ATTRS=Directory`, `CHILD_COUNT=0`), verified outside OneDrive (`ALL_DRIVES=C:\`, `V:`/`W:` free).
- **Note on duplicate `msiexec` during install:** `winget` completed the real install in the background after cancellation of its console wrapper; our second `msiexec` attempt saw `Error 1500` and exited cleanly without modifying anything.

**STOP GATE:** Phase 8.2.9B stops here awaiting user completion of `VC-01` and explicit approval before proceeding to Phase 8.2.10.
