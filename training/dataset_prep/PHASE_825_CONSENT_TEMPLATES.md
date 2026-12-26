# SafeSite AI — Phase 8.2.5 Draft Consent & Authorization Templates

> [!CAUTION]
> **DRAFT TEMPLATES ONLY — NOT LEGALLY APPROVED FORMS.**  
> These templates have **not** been reviewed by legal counsel, a data-protection officer, or an institutional ethics board (IRB). **Do not** circulate, collect signatures, or record any person or construction site until qualified legal counsel (and IRB/ethics committee, where applicable) approves the final jurisdiction-specific wording, retention period, and privacy notice.

**Project:** SafeSite AI — Construction-Site PPE Detection Pilot Evaluation (`V01`)  
**Status:** Draft for internal review (**zero site owners or workers contacted; zero footage recorded**).

---

## Template 1 — Site-Owner / Contractor Authorization Form *(DRAFT)*

**Form ID:** `SITE-AUTH-[YYYY]-[SITE_CODE]` *(opaque code; do not put site name in ML manifests)*

| Field | Entry |
|---|---|
| Legal entity / site operator name | `[TO BE COMPLETED]` |
| Authorized representative name & title | `[TO BE COMPLETED]` |
| Site location (internal offline file only) | `[TO BE COMPLETED]` |
| Authorized project lead / institution | `[TO BE COMPLETED]` |
| Authorized recording date(s) & time window | `[YYYY-MM-DD HH:MM – HH:MM]` |
| Approved camera zone(s) / fixed mounting points | `[Attach simple site sketch marking camera positions & excluded areas]` |
| Inactive staging area approved for missing-PPE test? | `☐ Yes (attach Safety-Supervisor Sign-Off)   ☐ No (PPE-compliant scenes only)` |

### Scope & Permitted Uses *(strike any clause not agreed)*
1. **Purpose:** Capture short fixed-camera video clips (`20–45 seconds` each, `2–3` clips) **solely** to evaluate the accuracy and tracking performance of the SafeSite AI prototype (`Person`, `helmet`, `no_helmet`, `vest`, `no_vest` detection).
2. **Prohibited Uses:** Footage **will NOT** be used for:
   - Disciplinary action, HR assessment, productivity scoring, or payroll decisions;
   - Facial recognition, biometric identification, or employee tracking across shifts;
   - Uploading to third-party cloud labeling platforms, public AI APIs (e.g., Groq, Roboflow Cloud), or public repositories;
   - Commercial resale, stock licensing, or marketing without a separate written agreement.
3. **Permitted Scope (check one only):**
   - `☐` Internal academic / research evaluation only (no public redistribution of raw video)
   - `☐` Internal commercial prototype evaluation only (no public redistribution of raw video)
4. **Access, Encryption & Storage:** Raw clips and derived keyframes/annotations will be stored exclusively inside an encrypted, offline, non-OneDrive-synced VeraCrypt container (`C:\SafeSite_Local_Data\pilot_vault.vc`, mounted locally as `V:\pilot_eval\`), and signed consent/authorization forms will be stored separately inside `C:\SafeSite_Local_Data\consents_vault.vc` (mounted as `W:\`). Both are strictly isolated from `backend/storage/`, MongoDB, OneDrive, and Git.
5. **Retention & Deletion:** Raw footage will be securely deleted no later than **`[RETENTION_DATE — e.g., 12 months post-evaluation or project completion, whichever comes first]`**, or within **`[e.g., 14 calendar days]`** of written withdrawal, with a signed deletion certificate supplied upon request.
6. **Public Reporting:** Only **aggregate/per-clip numeric metrics** may appear in reports or theses. Any visual figure containing a person **must** receive irreversible face/identifier blur prior to publication (and no unblurred `"VIOLATION"` overlays will be published).
7. **Non-Consenting Personnel & Bystanders:** Recording must avoid public streets, non-consenting workers, and license plates; any incidental capture must be excluded or masked prior to annotation.

### Signatures *(DRAFT — DO NOT SIGN BEFORE LEGAL REVIEW)*
- Authorized Site Representative: `______________________`  Title: `______________`  Date: `__________`
- Project Lead / Evaluator: `______________________`  Institution: `______________`  Date: `__________`
- Legal / Compliance Review Stamp *(if required)*: `______________________`  Date: `__________`

---

## Template 2 — Individual Worker Informed Consent Form *(DRAFT)*

> *Translate into the worker's preferred spoken/written language and read aloud before signing. Participation must be strictly voluntary with zero workplace penalty for declining.*

**Consent Reference ID:** `CONSENT-[SITE_CODE]-[NNN]` *(store this signed form **separately** from video files and never enter the worker's name inside ML CSVs or XMLs!)*

### Plain-Language Information Sheet
- **What is this project?** SafeSite AI is computer software being tested to detect whether construction workers are wearing hard hats and high-visibility safety vests in video footage.
- **Why am I being asked?** You are invited to appear in short recorded test clips (`20–45 seconds`) filmed from a fixed camera at `[APPROVED AREA]`.
- **Will I be asked to remove safety gear in a dangerous area?** **NO.** You will only remove a hard hat or vest if you volunteer **inside a barricaded, inactive, low-risk staging area** approved by your site safety supervisor, and you will put it back on immediately afterward.
- **What happens to the video?**
  - Videos are **never** posted online, sold, or uploaded to cloud AI tools.
  - Videos are stored encrypted on a restricted local computer used only by `[NAMED EVALUATORS]`.
  - The software assigns temporary track numbers (e.g., `#1`, `#2`) only to follow movement inside a clip — **it does NOT perform facial recognition or record your name.**
  - Any image shown in a final report or presentation will have **your face blurred** so you cannot be recognized (or no photo will be shown at all).
  - Recordings will **NOT** affect your job, pay, safety record, or employer evaluation.
- **How long is the video kept?** Until **`[RETENTION_DATE — e.g., 12 months post-evaluation or project completion]`**, after which the raw video will be permanently deleted.
- **Can I say NO or change my mind?** **YES.** Saying no will not affect your job in any way. You may withdraw your consent at any time before publication/deletion by contacting `[CONTACT NAME / PHONE / EMAIL]` and giving your Consent Reference ID (`CONSENT-[SITE_CODE]-[NNN]`). All clips containing you will be deleted within **`[14]`** calendar days of withdrawal (aggregate anonymous statistics already published cannot be reversed).

### Consent Checkboxes *(check each box explicitly)*
- `☐` I have read (or had read to me) and understand this information sheet, and had time to ask questions.
- `☐` I voluntarily agree to be recorded in the approved test zone solely for SafeSite AI prototype evaluation.
- `☐` *(Optional)* I agree to be included in **irreversibly face-blurred** academic illustrations/figures. *(Declining does NOT exclude you from participating in metrics-only clips.)*
- `☐` I understand I can withdraw consent at any time without penalty.

### Signatures *(DRAFT — DO NOT SIGN BEFORE LEGAL REVIEW)*
- Participant Name (printed): `______________________`  Signature: `______________________`  Date: `__________`
- Translator / Witness *(if read aloud)*: `______________________`  Date: `__________`
- Person Obtaining Consent: `______________________`  Date: `__________`

---

## Template 3 — Staging-Area Entry Signage *(DRAFT)*

> **NOTICE: SAFETY-SOFTWARE TEST RECORDING IN PROGRESS**  
> Date/Time: `[YYYY-MM-DD HH:MM – HH:MM]` · Contact: `[NAME / PHONE]`  
> Recording is limited strictly to consenting participants inside the marked zone.  
> **Do not enter this area unless you have signed a voluntary participant consent form.**  
> Video is stored offline & encrypted for research testing only — no facial recognition or HR monitoring.

---

## Template 4 — Withdrawal & Deletion Request Log Entry *(DRAFT)*

Store offline alongside signed consent forms (never in Git):

`consent_ref_id | site_code | request_date | requester_method | clip_ids_affected | raw_video_deleted_date | frames_and_crops_deleted_date | verified_by | certificate_sent_date`
