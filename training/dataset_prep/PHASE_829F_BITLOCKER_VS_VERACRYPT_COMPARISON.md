# SafeSite AI — Phase 8.2.9F Windows-Native Encrypted Storage Investigation (BitLocker VHDX vs. VeraCrypt)

**Date:** 2026-12-24  
**Context:** Normal Windows host context (non-sandboxed, unelevated `IS_ELEVATED_ADMIN=False`).  
**Mode:** Strictly read-only investigation (**zero drives, VHDX files, containers, or settings created/mounted/encrypted/modified; zero recovery keys or passwords accessed/exposed; `.env`, MongoDB, `best.pt`, source code, and existing datasets untouched**).

---

## Executive Recommendation: **KEEP `VeraCrypt 1.26.31` (Do NOT Switch to BitLocker on This Host)**

BitLocker **cannot be claimed available or usable** for encrypting new VHDX data volumes on this host because it runs **`CoreSingleLanguage` (Windows 11 Home Single Language, `26H2`, build `26300.10253`)**, where full BitLocker management (`Enable-BitLocker` / `manage-bde -on` on arbitrary data/VHDX volumes) is **edition-restricted to Windows Pro, Enterprise, and Education**. Furthermore, **`VeraCrypt 1.26.31` is already installed and WHQL/EV-signature-verified** — completing two containers in the official VeraCrypt GUI takes ~2 minutes with zero OS upgrade cost, zero cloud key-escrow risk, and stronger privacy isolation than TPM auto-unlock.

---

## 1. Read-Only Host Capabilities Audit

| Check | Observed Value | Status / Meaning |
|---|---|---|
| **Windows Edition** | `EDITION=CoreSingleLanguage`, `COMP_EDITION=Core`, `DISPLAY=26H2`, `BUILD=26300.10253` *(registry `ProductName`: `"Windows 10 Home Single Language"`, standard Win11 reporting)* | **VERIFIED — Home edition** (no full BitLocker management license) |
| **BitLocker OS Files** | `manage-bde.exe=True`, `fveapi.dll=True`, `BitLocker` PS module=`True`, `Enable-BitLocker`=`True` | **Present on disk**, **NOT proof of feature availability** — full BitLocker creation/management is restricted on `Core` editions by Microsoft licensing |
| **VHDX Creation Tools** | `diskpart.exe=True`, `Mount-DiskImage=True`, Hyper-V `New-VHD=False`, `Mount-VHD=False` | Unencrypted `.vhdx` creation via `diskpart` exists; Hyper-V PowerShell module absent |
| **TPM (`Win32_Tpm`)** | **`Access denied`** (unelevated) | **UNVERIFIED** — requires elevated shell or `tpm.msc` |
| **BitLocker / DE (`Win32_EncryptableVolume`)** | **`Access denied`** (unelevated); `PreventDeviceEncryption=NOT_SET` | **UNVERIFIED** — requires elevated `manage-bde -status C:` or Windows *Settings → Privacy & security → Device encryption* |
| **Disk Space** | **`326.84 GB` free** of `475.27 GB` (`C:\`, NTFS, NVMe SSD) | Sufficient for either architecture (`15.5 GB` containers) |
| **Storage Root** | `C:\SafeSite_Local_Data\` exists (`0` files), outside OneDrive | Ready |

> **Important:** Per Microsoft official documentation, Windows Home supports automatic **Device Encryption** on the OS/fixed drive (when TPM + Secure Boot + Modern Standby + Microsoft account conditions are met), and **can unlock/read** pre-encrypted BitLocker volumes created on Windows Pro — **but does NOT include full BitLocker Drive Encryption management to encrypt arbitrary VHDX containers on-host.**

---

## 2. Evaluation of BitLocker VHDX Architecture Requirements

### 2.1 Creating & Encrypting Two Separate VHDX Containers (`15 GB` Pilot, `500 MB` Consent)
- **Creating unencrypted VHDXs:** Possible via `diskpart` (`create vdisk file=... maximum=15360 type=fixed`), **not** via Hyper-V `New-VHD` (absent).
- **Encrypting those VHDXs with BitLocker on this host:** **UNSUPPORTED / BLOCKED on `CoreSingleLanguage` (Windows Home)** without either:
  1. Paying to **upgrade to Windows 11 Pro**, OR
  2. Creating & encrypting the VHDX containers on a **separate Windows Pro/Enterprise PC** and transferring them back (adds chain-of-custody risk and external-machine dependency!).

### 2.2 TPM-Backed Protection & Auto-Unlock Suitability
- **OS Drive (`C:`):** TPM-backed Device Encryption / BitLocker IS appropriate for full-disk protection against physical theft (protects Docker/WSL2 `ext4.vhdx`, temp caches, and OS files at rest).
- **Pilot & Consent Vaults (`pilot_vault`, `consents_vault`):** **TPM-only protection or BitLocker Auto-Unlock is *NOT* appropriate as the sole vault boundary!**
  - If a vault automatically unlocks whenever the Windows user logs in, any process running in the user session (or a compromised account) immediately reads `consents_vault` and `pilot_vault` — defeating separation between the two vaults and the host OS.
  - **Password-protected manual unlock (no auto-unlock)** preserves true vault isolation — meaning BitLocker VHDX **still requires private manual password entry**, offering zero automation advantage over VeraCrypt!

### 2.3 Offline Recovery Keys
- BitLocker requires saving a **48-digit recovery password** per encrypted volume.
- **Consent/privacy caution:** Windows Home Device Encryption typically backs up recovery keys to a **Microsoft account (cloud)** by default. For strict `"no cloud key/data escrow"` privacy commitments, recovery passwords for `pilot_vault` and `consents_vault` must be stored **strictly offline** (printed / offline password manager), never in cloud drives, Git, `.env`, or chat.
- **VeraCrypt contrast:** No built-in cloud escrow exists; offline passphrase + offline header backup give sole custody to the project owner (risk: permanent loss if forgotten).

---

## 3. Side-by-Side Security & Practical Comparison

| Criterion | **VeraCrypt `1.26.31` (`.vc`)** | **BitLocker on VHDX (`.vhdx`)** |
|---|---|---|
| **Supported natively on this host (`Win11 Home`)?** | **YES** *(already installed, WHQL + IDRIX EV signed)* | **NO** *(requires Win11 Pro upgrade or external Pro PC)* |
| **Container creation without manual password entry?** | No *(GUI required on Windows)* | No *(password-protected unlock still requires manual entry; auto-unlock weakens vault isolation!)* |
| **Cipher / integrity** | `AES-256` (XTS) + `HMAC-SHA-512` | `AES-128`/`AES-256` (XTS) *(Pro configurable)* |
| **Source code auditability** | Open-source, independently audited | Proprietary / closed-source (Microsoft) |
| **Cloud key-escrow risk** | None *(strictly offline)* | Moderate if backed up to Microsoft account *(must override to offline storage)* |
| **Cross-platform access (Linux/macOS)** | Native | Limited (third-party `dislocker` etc.) |
| **Plausible deniability / no filesystem leak when unmounted** | Header indistinguishable from random noise | Clear VHDX / BitLocker metadata header visible |
| **Password-loss recoverability** | None *(must back up passphrase + header offline)* | 48-digit recovery password *(if saved offline)* |
| **Fast Startup / corruption risk** | Explicit dismount required (`HiberbootEnabled=1`) | Explicit detach required (`HiberbootEnabled=1`) |
| **Cost & extra setup** | **`$0` — already installed** | Paid Win11 Pro upgrade **or** external Pro PC |
| **SafeSite AI backend compatibility** | **Full** (`V:\` / `W:\` NTFS letters) | **Full** (`V:\` / `W:\` NTFS letters) |

---

## 4. Compatibility With SafeSite AI Backend Storage Paths

- **Runtime parity:** Both solutions present ordinary **NTFS** drive letters (`V:\`, `W:\`) when mounted. Python, OpenCV, `ffmpeg`, local CVAT, and the Phase 6.7 isolated YOLO vision worker read them identically.
- **Architectural boundary preserved:** Regardless of container technology, consented pilot footage (`V:\`) and signed consent records (`W:\`) **must remain strictly outside `backend/storage/`, MongoDB, FAISS, Git, and `OneDrive\`**. Do **not** point `backend/storage/` or `VIDEO_UPLOAD_DIR` at consented evaluation footage.

---

## 5. Migration & Implementation Options

### Option A — **RECOMMENDED: Complete Existing `VeraCrypt 1.26.31` Setup**
1. Open Start Menu → **`VeraCrypt Format`** → create `C:\SafeSite_Local_Data\pilot_vault.vc` (`15 GB`, `AES`, `SHA-512`, `NTFS`) and `C:\SafeSite_Local_Data\consents_vault.vc` (`500 MB`, `AES`, `SHA-512`, `NTFS`) using two separate strong passwords saved offline (~2 min total).
2. Mount `V:` and `W:` privately inside `VeraCrypt` → run Phase 8.2.9E automated dummy-file / SHA-256 / dismount / remount persistence tests.
3. Also manually verify OS **Device Encryption** in Windows *Settings* so Docker/CVAT temp files on `C:` are understood separately.

### Option B — *Alternative Only If Org Policy Mandates Windows-Native BitLocker*
1. Purchase & apply **Windows 11 Pro** upgrade (separate approval + reboot + cost).
2. Verify TPM 2.0 (`Get-Tpm`) and `manage-bde -status C:` in elevated shell.
3. Create two fixed `.vhdx` files under `C:\SafeSite_Local_Data\` (`15 GB`, `500 MB`), format `NTFS`, enable **BitLocker with Password Protector only** (disable Auto-Unlock!), save both **48-digit recovery passwords strictly offline**, verify mount/dummy-file/detach/remount cycle.

### Option C — *External Windows Pro PC Pre-Creation (`Not Recommended`)*
Creating/encrypting `.vhdx` files on another PC exposes container setup to a second machine's custody/trust boundary and still requires manual unlock on Home.

---

## 6. Final Verdict & Safety Confirmation
- **Safest practical approach:** **Option A — `VeraCrypt 1.26.31`** (already installed, zero cost, open-source, no cloud key escrow, no Pro upgrade needed, full SafeSite AI compatibility).
- **BitLocker status:** **NOT verified available for VHDX creation on this `CoreSingleLanguage` host** — do **not** claim BitLocker is available until upgraded or verified via an elevated Pro host.
- **Zero modifications performed:** No drives, VHDXs, containers, or settings created/mounted/encrypted/modified; no recovery keys/passwords exposed; MongoDB, `.env`, `best.pt`, source code, and datasets untouched.

**STOP GATE:** Awaiting your decision (proceed with Option A manual VeraCrypt GUI creation vs. Option B Windows 11 Pro upgrade).
