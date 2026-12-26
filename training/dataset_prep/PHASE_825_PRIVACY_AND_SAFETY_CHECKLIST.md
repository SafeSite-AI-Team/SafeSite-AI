# SafeSite AI — Phase 8.2.5 Privacy Safeguards & Safety-Supervisor Checklist

> [!IMPORTANT]
> **Draft governance checklist — not legal or regulatory certification.** Confirm compliance with applicable local occupational-safety regulations and data-protection laws (e.g., GDPR, India DPDP Act 2023, CCPA/state laws, or institutional policy) before collecting any footage.

---

## 1. Safety-Supervisor Authorization Checklist *(Mandatory Before Any Recording)*

Complete **one signed checklist per site and per recording session** before any camera is powered on.

| # | Safety Control | Verified? | Supervisor Initials / Notes |
|---:|---|:---:|---|
| 1 | **Active-zone prohibition confirmed:** **No** worker will remove a hard hat, vest, or other mandatory PPE inside any active work zone, under overhead loads, near excavations/edges, or near moving machinery. | `☐` | |
| 2 | **Designated low-risk staging area inspected:** Area is inactive, flat, clear of falling-object/trip/electrical/chemical hazards, and physically barricaded from active operations. | `☐` | |
| 3 | **Exclusion radius for heavy machinery:** No cranes, forklifts, excavators, or dump trucks operating inside or slewing over the staging perimeter during recording. | `☐` | |
| 4 | **Immediate re-donning rule briefed:** Participants keep PPE immediately beside them and re-don hard hat/vest immediately upon exiting the staging boundary or upon hearing a stop signal. | `☐` | |
| 5 | **Emergency stop / spotter assigned:** Dedicated safety spotter watches perimeter continuously during filming and can halt recording instantly for any unsafe condition. | `☐` | |
| 6 | **Tripod / camera placement safe:** Camera mount is weighted/tethered out of walkways, egress routes, scaffolding, and overhead drop zones; no trailing cable trip hazards. | `☐` | |
| 7 | **Weather & environmental check:** No lightning, high wind (`> safe tripod rating`), extreme heat stress, or poor footing during staged sequences. | `☐` | |
| 8 | **Duration limit:** Total PPE-removed staging duration minimized (e.g., **≤ 15 minutes** per session with breaks as needed). | `☐` | |
| 9 | **All participants briefed & consented:** Site-owner authorization AND individual signed worker consent verified prior to entering staging zone. | `☐` | |

- **Site Safety Supervisor Name & Certification:** `__________________________`
- **Signature:** `______________________`  **Date / Time:** `__________________`
- **Session Stop-Work Authority:** Supervisor or **any** worker may halt recording immediately without retaliation.

---

## 2. Privacy Protection Specification

### 2.1 Minimize Collection of Identifiable Faces & Collateral PII
- **Framing choice:** Prefer elevated/oblique fixed-camera angles (`2.5–6 m` height, `medium`/`high` angle) reflecting real CCTV — naturally reducing close-up facial detail while preserving head/helmet and torso/vest visibility.
- **No unnecessary close-ups:** Do **not** film portrait close-ups of workers' faces, ID badges, company logos showing employee names, or vehicle license plates.
- **No audio capture:** Disable microphone recording (`-an` / mute on camera) — SafeSite AI uses video frames only; audio creates unnecessary privacy exposure.
- **Bystander exclusion:** Physically barricade/signpost the test zone; trim frames or mask any unconsented passerby before annotation.
- **Public-figure de-identification:** **Zero** unblurred identifiable faces (or `"VIOLATION"` overlays on identifiable workers) in reports, papers, slide decks, or demos. Apply irreversible Gaussian blur/pixelation to faces *after* internal metric evaluation if any figure is approved for publication.

### 2.2 Metadata Stripping & Storage Isolation
- Copy raw MP4 files off the camera SD card directly onto the encrypted local host drive — then verify and wipe the camera card per site rules.
- Strip container/EXIF/GPS/device-serial/audio metadata before placing files into the working pilot folder using the installed `Gyan.FFmpeg 9.1` binary:
  `ffmpeg -i raw.mp4 -an -map_metadata -1 -map_chapters -1 -c:v copy -fflags +bitexact -flags:v +bitexact -movflags +faststart V:\pilot_eval\videos\<clip_id>.mp4`
- **Strict workspace & cloud isolation (Phase 8.2.9E / 8.2.11 zero-Docker workflow):**
  - Store pilot media, extracted keyframes, YOLO `.txt` labels, sidecar `.json` metadata, and evaluation reports **only** inside mounted `V:\pilot_eval\` (`C:\SafeSite_Local_Data\pilot_vault.vc`, outside `OneDrive\`).
  - **Never** copy pilot footage into `training/dataset_work/`, `backend/storage/`, MongoDB, FAISS indexes, `OneDrive\`, or Git.
  - Store signed consent PDFs **separately** inside mounted `W:\` (`C:\SafeSite_Local_Data\consents_vault.vc`, outside `OneDrive\`), linked solely by opaque `consent_batch_id` — zero worker names or emails inside CSVs, filenames, or sidecar JSONs!

### 2.3 Access Control
- **Authorized access list:** Named project evaluators only (maintain a short written access log: `person, role, granted_date, revoked_date`).
- **No shared accounts:** Dedicated local OS user or password-protected encrypted volume; lock workstation when unattended (`Win+L`).
- **No cloud syncing:** Disable OneDrive/Google Drive/Dropbox sync on the encrypted folder!!
  > [!WARNING]
  > **CRITICAL WORKSPACE FINDING:** This SafeSite AI project currently resides inside **`C:\Users\vamsi\OneDrive\Documents\Desktop\SafeSite_AI\`**! **Any file written inside `OneDrive\` may automatically sync to Microsoft OneDrive cloud servers!** Before storing ANY real consented footage, **either** exclude `consented_pilot_private/` from sync **or — strongly preferred — store raw consented footage in an encrypted local folder *OUTSIDE* `OneDrive\`** (e.g., an encrypted VeraCrypt container or BitLocker-encrypted non-synced local/external drive!).

### 2.4 Encryption at Rest (Current Status Updated Phase 8.2.11)
| Layer | Required Control | Current Status |
|---|---|---|
| **Full-disk encryption** | Windows Device Encryption / BitLocker on `C:` (recovery key stored offline). | **`UNVERIFIED` (`VC-04`)** *(check Settings → Privacy & security → Device encryption or elevated `manage-bde -status C:`)* |
| **Dedicated encrypted vaults** | Separate **VeraCrypt 1.26.31** containers outside `OneDrive\`: `C:\SafeSite_Local_Data\pilot_vault.vc` (`15 GiB`, `V:`) and `consents_vault.vc` (`500 MiB`, `W:`). | **CREATED & PERSISTENCE `PASS`** *(Phase 8.2.9E; GUI `AES`/`HMAC-SHA-512` & distinct-password attestations `PENDING` as `VC-03`)* |
| **Backup media** | If keeping a single offline backup, encrypt identically (AES-256 / BitLocker To Go); **zero** unencrypted USB sticks or cloud backups. | **POLICY DEFINED** |

### 2.5 Strict Prohibition on Cloud Annotation & External AI Services
- **Prohibited destinations for consented footage, frames, crops, or annotations:**
  - Roboflow Cloud / Universe
  - Hugging Face Hub (even private repos)
  - Public/shared Google Drive, OneDrive, Dropbox, or GitHub
  - Groq Cloud API, OpenAI, Gemini, or any external VLM/auto-labeling API
  - Public CVAT SaaS (`app.cvat.ai`)!
- **Permitted annotation path (zero-Docker pilot adopted Phase 8.2.11):** Fully offline **`training/dataset_prep/local_annotator.py` + `annotator_ui.html`** bound strictly to `127.0.0.1` (zero external URLs, strict CSP, `V:\` containment enforced). Docker/WSL2/self-hosted CVAT are **NOT REQUIRED** for the 6–8 clip pilot.

### 2.6 Retention, Withdrawal & Verified Deletion Schedule

| Artifact Class | Maximum Retention | Deletion Method & Proof |
|---|---|---|
| **Raw camera SD-card copy** | Delete within **24 hours** of verified encrypted ingest + SHA-256 match | Full overwrite/format of camera card |
| **Raw consented MP4 clips & extracted frames** | **12 months** post-pilot completion **OR** end of academic term/project (**whichever is earlier**), unless extended by fresh signed consent | Secure deletion of files & encrypted container re-key/destroy (note SSD/TRIM limits → destroying VeraCrypt header/volume key provides cryptographic erasure!) |
| **Local annotator / evaluation artifacts** | Same as raw clips (delete `V:\pilot_eval\` contents & reports containing per-frame paths on expiry) | Secure deletion inside `V:\` + crypto-erase container header on final retirement |
| **Signed consent forms & withdrawal log** | Retain separately in `W:\` (`consents_vault.vc`) **only** as required to demonstrate lawful authorization (e.g., **3 years** post-deletion, then crypto-erase) | Offline encrypted vault / physical shred |
| **Aggregate numeric evaluation metrics (no PII/images)** | Indefinite (anonymous summary tables & CSV counts only) | N/A (contains zero personal data) |
| **Withdrawal request SLA** | Delete all clips containing withdrawing participant within **14 calendar days** (and note in withdrawal log) | Delete raw clip, extracted frames, `.txt`/`.json` annotations, and private crops inside `V:\`; re-verify SHA-256 absence |

### 2.7 Incident / Breach Response
If raw consented footage is accidentally synced to OneDrive, committed to Git, left unencrypted, or shared outside the authorized list:
1. Immediately halt access/sync, delete the misplaced copy (and empty cloud recycle bin / purge version history).
2. Notify project lead and affected site owner/participants promptly per applicable law.
3. Document root cause, affected `clip_id`s, remediation timestamp, and prevention control.
