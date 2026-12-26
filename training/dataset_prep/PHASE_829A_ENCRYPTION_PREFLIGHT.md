# SafeSite AI — Phase 8.2.9A Encryption Pre-Installation Check

**Date:** 2026-12-24  
**Context:** Normal Windows host context (non-sandboxed, unelevated `IS_ELEVATED_ADMIN=False`).  
**Mode:** Strictly read-only (**zero installs, zero directories or containers created, zero Windows setting changes; `.env`, secrets, datasets, MongoDB, application code, and `best.pt` were NOT accessed or modified**).  
**Companion deliverable:** [PHASE_829A_BLOCKER_REGISTER.md](file:///c:/Users/vamsi/OneDrive/Documents/Desktop/SafeSite_AI/training/dataset_prep/PHASE_829A_BLOCKER_REGISTER.md)

---

## Final Recommendation: **`GO` (CONDITIONAL — Approved to Proceed With `VeraCrypt` Vault Setup Only)**

All technical prerequisites to install **VeraCrypt** and create encrypted containers at **`C:\SafeSite_Local_Data\`** are satisfied (`327.05 GB` free on healthy NVMe SSD, path verified outside `OneDrive`, valid `C:\` ACLs, UAC admin account available). **No real consented footage** may be placed into the vaults until Device Encryption state is manually verified, mounted-drive indexing/dismount rules are applied, and legal/consent/safety gates (`G1`, `G2`) are signed.

---

## 1. Check-by-Check Results

| # | Pre-Installation Check | Status | Exact Verified Result |
|---:|---|:---:|---|
| 1 | Windows Device Encryption status | **UNVERIFIED (non-elevated)** | `HKLM\...\BitLocker\Status` = **`ABSENT`**; `PreventDeviceEncryption` = `NOT_SET` (Phase 8.2.8); `Get-Tpm` returned empty fields unelevated. Verify manually in Windows *Settings → Privacy & security → Device encryption*. |
| 2 | BitLocker status for `C:` (non-elevated checks) | **UNKNOWN (`0`)** | Shell API `System.Volume.BitLockerProtection` on `"C:\"` returned **`0`** (*Unknown / cannot be determined*); `Win32_EncryptableVolume` returned **`Access denied`**; `manage-bde -status C:` requires admin (Phase 8.2.8). |
| 3 | `C:\SafeSite_Local_Data` outside OneDrive | **`PASS`** | `TARGET_EXISTS=False`; **`TARGET_UNDER_ONEDRIVE=False`** (`ONEDRIVE_USERFOLDER_SET=True`, `ONEDRIVE_RUNNING=True`); root sibling of `C:\Users\vamsi\OneDrive`. `C:\` ACL allows `Authenticated Users` `AppendData` (`CreateDirectories`) + inherited `Modify` (minus `DeleteSubdirectoriesAndFiles`) on created subfolders. |
| 4 | Available disk space | **`PASS`** | **`C:\` = `327.05 GB` free** of **`475.27 GB` total** (`Fixed`, **`NTFS`**). Only ready fixed drive on the system (no separate `D:\` / `E:\` partition). Physical disk: **`NVMe SSD`, `476.94 GB`, `Healthy`**. |
| 5 | VeraCrypt installation admin requirement | **`YES — UAC/ADMIN REQUIRED`** | `VERACRYPT_PRESENT=False`; `IS_ELEVATED_ADMIN=False`. Installing `IDRIX.VeraCrypt` registers the kernel-mode driver **`veracrypt.sys`** (`%windir%\System32\drivers\veracrypt.sys`), which **always requires Administrator / UAC elevation** (`winget install --id IDRIX.VeraCrypt -e`). Post-install, standard non-admin users can mount/use file containers. |
| 6 | Risks of VeraCrypt containers on current NTFS/NVMe volume | **ASSESSED (manageable w/ controls)** | Detailed in §2 below (`Fast Startup` active, `WSearch` & `WinDefend` running, `NVMe SSD` wear-leveling, single-drive failure risk, `VSS` stopped, CVAT/Docker plaintext exposure). |

---

## 2. NTFS + NVMe SSD Risk Assessment for VeraCrypt Containers

| Risk | Verified Host Evidence | Impact | Mitigation Before Storing Real Footage |
|---|---|---|---|
| **Windows Fast Startup enabled** | **`FAST_STARTUP_HIBERBOOT_ENABLED = 1`** (`HIBERFIL_EXISTS=False` currently) | Unclean hybrid shutdown while a `.vc` container is mounted can cause **NTFS container corruption** or leave kernel cache state on disk. | Always **explicitly dismount** `V:\` / `W:\` before sleep/shutdown/restart (never rely on OS shutdown to flush a mounted container). |
| **Plaintext leakage to OS outside container** | `WIN_SEARCH_SVC = Running`, `DEFENDER_SVC = Running`, NVMe SSD (`TRIM`/wear-leveling) | If Windows Search indexes or Explorer generates thumbnails for mounted `V:\`, metadata/thumbnails land on `C:\` outside the vault and **cannot be securely wiped on NVMe SSD**. Similarly, copying videos into unencrypted WSL2/Docker `ext4.vhdx` volumes exposes plaintext outside VeraCrypt. | Exclude mounted vault drive letters (`V:\`, `W:\`) from Search indexing; disable thumbnail caching for removable/vault drives if needed; confirm OS **Device Encryption** state before running CVAT on real footage (or bind CVAT media dir inside the mounted vault). |
| **Single fixed drive (no secondary data/backup disk)** | Only `C:\` (`476.94 GB` NVMe SSD, `Healthy`) exists | Power loss, container-header corruption, or SSD failure destroys the sole copy of `.vc` containers (and consent records if stored inside the same container). | Keep **`pilot_vault.vc` (`15 GB`)** and **`consents_vault.vc` (`500 MB`)** as **separate** containers; maintain encrypted VeraCrypt header backups offline (and encrypted backup only if permitted by consent forms). |
| **Volume Shadow Copy (`VSS`) / System Restore** | `VSS_SVC = Stopped` *(currently stopped)* | If System Restore / VSS snapshots fire later while containers change or after deletion, stale/old `.vc` container versions can persist on `C:\` and consume tens of GB. | Confirm `C:` System Restore / shadow copy behavior periodically; use **cryptographic erasure** (destroy container header/key) for final retention deletion. |
| **Lost passphrase / header corruption** | User-managed secret | **Permanent, unrecoverable data loss** — VeraCrypt has no backdoor or cloud recovery. | Store strong passphrase and VeraCrypt volume-header backup strictly offline (password manager / sealed record — never in `.env`, Git, or chat). |
| **Unintended cloud sync / Git commit** | `ONEDRIVE_RUNNING=True` on `C:\Users\vamsi\OneDrive\...` | Only a risk if containers are accidentally placed under `OneDrive\` or inside the repo. | Keep containers strictly at **`C:\SafeSite_Local_Data\`** (verified outside `OneDrive\`). |
| **Defender / NTFS container I/O lock** | `DEFENDER_SVC = Running` | Real-time scanning of a large `15 GB` `.vc` file on writes can slow mounting/copying or hold file handles briefly during dismount. | Wait for dismount confirmation before shutting down; do not force-kill VeraCrypt during writes. |

---

## 3. Clear Recommendation: **`GO` (Conditional)**

**Proceed with `Step 1` (Encrypted Storage Setup Only):**
1. User approves installing **`IDRIX.VeraCrypt`** via `winget install --id IDRIX.VeraCrypt -e` (accepting the manual UAC prompt) — or installing the signed official MSI manually.
2. Create **`C:\SafeSite_Local_Data\`** (outside `OneDrive\`).
3. Create two **fixed-size AES-256** containers (NTFS or exFAT inside container; NTFS preferred for ACL support):
   - **`C:\SafeSite_Local_Data\pilot_vault.vc` (`15 GB`)** — media, stripped MP4s, keyframes, XML/YOLO annotations, private error crops.
   - **`C:\SafeSite_Local_Data\consents_vault.vc` (`500 MB`)** — signed consent & authorization PDFs, withdrawal log, safety checklists.
4. Immediately test mount/write/hash/dismount using **a harmless dummy text file only** (zero real footage!).

**Mandatory before placing real consented footage inside the vaults:**
- Manually confirm Windows *Settings → Privacy & security → Device encryption* (or run elevated `manage-bde -status C:`).
- Exclude mounted drive letters (`V:\`, `W:\`) from Search indexing and adopt strict explicit-dismount discipline (`Fast Startup = 1`).
- Complete Phase 8.2.5 legal/consent/safety approvals (`G1`, `G2`, `G6`, `G7`).

**STOP GATE:** Zero changes were made. Awaiting your explicit approval to install VeraCrypt and create `C:\SafeSite_Local_Data\` + encrypted vaults.
