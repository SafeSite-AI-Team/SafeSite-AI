"""Apply Phase 8.2.1 visual QA screening decisions to all 265 VincentGOURBIN images.

Preserves training/dataset_work/external_candidate/ strictly read-only.
Writes:
  - training/dataset_work/clean_candidate_pool/{images,labels,data.yaml}
  - training/dataset_work/qa_sheets/{excluded_sheets,uncertain_sheets}/*.jpg
  - training/dataset_work/manifests/phase821_screening_summary.json
  - training/dataset_prep/EXTERNAL_DATASET_EXCLUSION_LOG.csv
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .annotations import validate_yolo_label_file
from .schema import CLASS_ID_TO_NAME, NUM_CLASSES, render_dataset_yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = REPO_ROOT / "training" / "dataset_work"
EXT_DIR = WORK_DIR / "external_candidate" / "vincent_ppe_detection"
MANIFEST_DIR = WORK_DIR / "manifests"
QA_DIR = WORK_DIR / "qa_sheets"
CLEAN_DIR = WORK_DIR / "clean_candidate_pool"
PREP_DIR = REPO_ROOT / "training" / "dataset_prep"

SOURCE_NAMES: dict[int, str] = {
    0: "helmet",
    1: "no-helmet",
    2: "no-vest",
    3: "person",
    4: "vest",
}

# Verified mapping from VincentGOURBIN/ppe-detection (nc=5) to best.pt (nc=12)
SOURCE_TO_TARGET_ID: dict[int, int] = {
    0: 0,   # helmet -> helmet
    1: 6,   # no-helmet -> no_helmet
    2: 11,  # no-vest -> no_vest
    3: 5,   # person -> Person
    4: 2,   # vest -> vest
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# Duplicate/same-camera clusters identified from strong/borderline pair sheets
CLUSTER_MAP: dict[str, str] = {
    # Same 2018/04/12 and 2018/05/16 rooftop CCTV camera series
    "071": "C01_rooftop_cam_2018",
    "072": "C01_rooftop_cam_2018",
    "088": "C01_rooftop_cam_2018",
    "190": "C01_rooftop_cam_2018",
    "198": "C01_rooftop_cam_2018",
    # Paixin.com exact duplicate across valid/test (S007)
    "122": "C02_paixin_dup",
    "227": "C02_paixin_dup",
    # Same 2018-06-04 PTZ pier camera across valid/test (S008, S009, S022)
    "128": "C03_ptz_pier_20180604",
    "244": "C03_ptz_pier_20180604",
    "246": "C03_ptz_pier_20180604",
    # Bedroom webcam duplicate (S011)
    "142": "C04_bedroom_webcam",
    "143": "C04_bedroom_webcam",
    # Street fashion portrait duplicate across valid/test (S012)
    "145": "C05_street_fashion",
    "250": "C05_street_fashion",
    # Getty Images duplicate across valid/test (S016)
    "152": "C06_getty_dup",
    "257": "C06_getty_dup",
    # @kevinbparry meme/treadmill video frames (S017-S020, S023, B089-B095, B102)
    "156": "C07_kevinbparry_video",
    "157": "C07_kevinbparry_video",
    "159": "C07_kevinbparry_video",
    "160": "C07_kevinbparry_video",
    "161": "C07_kevinbparry_video",
    "162": "C07_kevinbparry_video",
    "163": "C07_kevinbparry_video",
    "164": "C07_kevinbparry_video",
    "259": "C07_kevinbparry_video",
    "260": "C07_kevinbparry_video",
    "262": "C07_kevinbparry_video",
    "263": "C07_kevinbparry_video",
    # Shutterstock duplicate (S024)
    "264": "C08_shutterstock_dup",
    "265": "C08_shutterstock_dup",
}


def _build_decisions() -> dict[str, tuple[str, str, str, str]]:
    """Return qa_id -> (decision, primary_reason, all_reasons, visual_note).

    Decisions: ELIGIBLE | UNCERTAIN | EXCLUDED.
    Every single ID 001..265 is explicitly assigned based on full visual inspection
    of all_images/sheet_01..17.jpg, strong/borderline/cross pair sheets,
    zoom_01..10.jpg, and verify_01..03.jpg.
    """
    d: dict[str, tuple[str, str, str, str]] = {}

    def put(ids: list[str], decision: str, primary: str, extra: str, note: str) -> None:
        for qid in ids:
            if qid in d:
                raise ValueError(f"Duplicate qa_id assignment: {qid}")
            reasons = ";".join(x for x in (primary, extra) if x)
            d[qid] = (decision, primary, reasons, note)

    # --- ELIGIBLE (visually clean, non-watermarked, real construction/industrial, complete 5-class boxes) ---
    # NOTE: copyright_clearance_status remains UNVERIFIED_WEB_SOURCE for ALL of these!
    put(["014"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Real site worker close-up (blue helmet, reflective vest); 1P/1H/1V; no visible watermark")
    put(["015"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Two utility/site workers beside SJJ truck; 2P/2H/2V; no visible watermark")
    put(["039"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Concrete/pool demolition site with jackhammer; 2P/2H/2NV (lime shirts without reflective strips); no visible watermark")
    put(["041"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Concrete pump pour with four workers; 4P/4H/4V; no visible watermark")
    put(["059"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "UK construction site worker (CAREY branded vest); 1P/1H/1V; no visible watermark")
    put(["063"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Three roofers in hi-vis vests and helmets on tile roof; 3P/3H/3V; no visible watermark")
    put(["102"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Two workers at concrete mixer without vests; 2P/2H/2NV; no visible watermark")
    put(["113"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Interior blockwork site worker in helmet and gray shirt; 1P/1H/1NV; no visible watermark")
    put(["120"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Underground tunnel construction worker in hi-vis vest and helmet; 1P/1H/1V; no visible watermark")
    put(["121"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Site worker shoveling wearing red helmet and white shirt; 1P/1H/1NV; no visible watermark")
    put(["125"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Two workers in steel/industrial hall without vests; 2P/2H/2NV; no visible watermark")
    put(["133"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Substation bucket-lift worker in helmet without vest; 1P/1H/1NV; no visible watermark")
    put(["185"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Carpenter measuring lumber in helmet and orange reflective vest; 1P/1H/1V; no visible watermark")
    put(["207"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Worker pushing wheelbarrow at rebar/formwork site; 1P/1H/1V; no visible watermark")
    put(["217"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Two roof-framing workers in white helmets and lime hi-vis vests; 2P/2H/2V; no visible watermark")
    put(["243"], "ELIGIBLE", "CLEAN_VISUAL_AND_LABELS", "", "Crane rigging modular cabin with worker in helmet and lime vest; 1P/1H/1V; no visible watermark")

    # --- WATERMARK_STOCK (EXCLUDED) ---
    wm_notes: dict[str, tuple[str, str]] = {
        "012": ("", "Chinese stock site watermark (nipic/昵图网)"),
        "013": ("", "redocn.com stock watermark"),
        "019": ("STUDIO_CUTOUT", "Chinese ABS helmet e-commerce advertisement"),
        "021": ("", "Alamy stock watermark"),
        "028": ("", "huitu.com stock watermark"),
        "029": ("STUDIO_CUTOUT", "Dreamstime watermark on white studio background"),
        "032": ("STUDIO_CUTOUT", "Dreamstime watermark on white studio background"),
        "045": ("", "Dreamstime stock watermark"),
        "049": ("PRESS_EDITORIAL", "people.cn press watermark"),
        "050": ("", "Promotional advertisement banner text (WORK HARD WITH COMFORT)"),
        "055": ("", "Instagram screenshot overlay (michaelanthonyadams)"),
        "057": ("", "Copyright watermark (© Thomas Mundy)"),
        "062": ("", "16sucai.com stock watermark"),
        "065": ("STUDIO_CUTOUT", "Storyblocks watermark on white studio background"),
        "073": ("NON_CONSTRUCTION", "Chinese watermark; forest firefighters scene"),
        "078": ("PRESS_EDITORIAL", "cnwest.com news watermark"),
        "080": ("", "Chinese watermark at bottom-left"),
        "082": ("", "quanjing.com stock watermark"),
        "085": ("", "Red 9F logo watermark"),
        "089": ("", "Watermark visible at bottom-left"),
        "090": ("PRESS_EDITORIAL", "csxnews.com news watermark"),
        "091": ("PRESS_EDITORIAL", "Chinese newspaper watermark (北方晨报)"),
        "092": ("", "Getty Images watermark"),
        "095": ("", "Chinese stock watermark"),
        "098": ("", "DISSOLVE stock watermark"),
        "101": ("", "iStock watermark"),
        "104": ("", "Chinese blue logo watermark"),
        "106": ("", "cntuku.cn stock watermark"),
        "109": ("", "Dreamstime stock watermark"),
        "111": ("", "Bottom-left watermark bar"),
        "115": ("", "Dreamstime stock watermark"),
        "116": ("", "vcg.com stock watermark"),
        "118": ("", "cntuku.cn stock watermark"),
        "122": ("DUPLICATE_CLUSTER", "Paixin.com watermark; cross-split exact duplicate of #227 (S007)"),
        "123": ("STUDIO_CUTOUT", "Paixin.com watermark on white studio background"),
        "126": ("", "Alamy stock watermark"),
        "127": ("", "vcg.com stock watermark"),
        "130": ("", "huitu.com stock watermark"),
        "131": ("", "huitu.com stock watermark"),
        "139": ("NON_CONSTRUCTION", "Alamy WXHFN6 watermark; standing_8_11_23 non-construction"),
        "140": ("NON_CONSTRUCTION", "Shutterstock 364726895 watermark; standing_8_11_23 non-construction"),
        "151": ("NON_CONSTRUCTION;OVEREXPOSED", "Adobe Stock watermark; brightness_mean=236.95 overexposed; standing_8_11_23"),
        "152": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "Getty Images watermark; cross-split duplicate of #257 (S016)"),
        "156": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry watermarked video frame; duplicate cluster C07 (S017)"),
        "157": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry watermarked video frame; duplicate cluster C07 (S017)"),
        "159": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; duplicate cluster C07 (S018-S020)"),
        "160": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; duplicate cluster C07 (S018-S020)"),
        "161": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; duplicate cluster C07 (S018-S023)"),
        "162": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; duplicate cluster C07 (S018-S023)"),
        "163": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry watermarked video frame; cluster C07"),
        "164": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry watermarked video frame; cluster C07"),
        "170": ("", "Dreamstime stock watermark"),
        "171": ("PRESS_EDITORIAL;LABEL_DEFECT", "Chinese news watermark (星辰在线); crowd missing P/V/NV labels"),
        "172": ("PRESS_EDITORIAL;NON_CONSTRUCTION", "sun0769.com news watermark; scene includes child"),
        "174": ("", "Dreamstime 117869332 watermark"),
        "175": ("", "Dreamstime stock watermark"),
        "178": ("", "Bottom-right credit watermark on stock sunset silhouette"),
        "181": ("", "Dreamstime stock watermark"),
        "184": ("PRESS_EDITORIAL", "BOAO FORUM / beareyes.com watermark"),
        "187": ("", "Promotional graphic banner with cartoon emoji icon bottom-right"),
        "189": ("PRESS_EDITORIAL", "QIANLONG news watermark"),
        "191": ("", "vcg.com stock watermark"),
        "192": ("", "quanjing.com stock watermark"),
        "199": ("", "Chinese watermark at bottom-left"),
        "201": ("PRESS_EDITORIAL", "News logo watermark (快报)"),
        "202": ("", "Chinese stock watermark"),
        "203": ("", "Storyblocks stock watermark"),
        "205": ("PRESS_EDITORIAL", "iqilu.com news watermark"),
        "206": ("PRESS_EDITORIAL", "cnwest.com news watermark"),
        "209": ("", "Fotosearch x15992264 watermark"),
        "210": ("", "Fotosearch bld167810 watermark"),
        "211": ("", "Alamy stock watermark"),
        "213": ("", "Depositphotos stock watermark"),
        "215": ("PRESS_EDITORIAL", "Chinese news watermark"),
        "221": ("", "Tiny www.vcg.com watermark at bottom-left (caught on zoom sheet 09)"),
        "222": ("", "vcg.com stock watermark"),
        "223": ("", "cntuku.cn stock watermark"),
        "224": ("PRESS_EDITORIAL", "Chinese news watermark (正北方网)"),
        "227": ("DUPLICATE_CLUSTER", "Paixin.com watermark; cross-split exact duplicate of #122 (S007)"),
        "228": ("PRESS_EDITORIAL", "jiaodong.net news watermark"),
        "229": ("", "cntuku.cn stock watermark"),
        "230": ("PRESS_EDITORIAL", "Copyright watermark (© 东方IC)"),
        "231": ("", "Chinese promotional poster text overlay"),
        "232": ("PRESS_EDITORIAL", "FOCUS.CN watermark"),
        "234": ("", "age fotostock watermark"),
        "239": ("", "Bottom-left watermark"),
        "240": ("", "Dreamstime stock watermark"),
        "241": ("", "Bottom-left watermark"),
        "247": ("", "Chinese watermark (东方风)"),
        "248": ("STUDIO_CUTOUT", "Bottom bar watermark on white studio background"),
        "253": ("NON_CONSTRUCTION", "iStock watermark; standing_8_11_23 non-construction"),
        "254": ("NON_CONSTRUCTION", "Depositphotos watermark; standing_8_11_23 non-construction"),
        "255": ("NON_CONSTRUCTION", "Dreamstime watermark; standing_8_11_23 non-construction"),
        "257": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "Getty Images watermark; cross-split duplicate of #152 (S016)"),
        "259": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; cluster C07 (S019-S023)"),
        "260": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; cluster C07 (S019-S023)"),
        "261": ("NON_CONSTRUCTION", "Life Fitness branded promo image; standing_8_11_23"),
        "262": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; cluster C07 (S020-S023)"),
        "263": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "@kevinbparry treadmill video frame; cluster C07 (S020-S023)"),
        "264": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "Shutterstock 1101555863 watermark; duplicate of #265 (S024)"),
        "265": ("NON_CONSTRUCTION;DUPLICATE_CLUSTER", "Shutterstock 1101555863 watermark; duplicate of #264 (S024)"),
    }
    for qid, (extra, note) in wm_notes.items():
        put([qid], "EXCLUDED", "WATERMARK_STOCK", extra, note)

    # --- STUDIO_CUTOUT (EXCLUDED) ---
    put(["020"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "Child toy construction costume on plain background")
    put(["025"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "Circular graphic avatar illustration")
    put(["035"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "Child toy costume on plain background")
    put(["043"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "Cartoon black-outlined cutout figure")
    put(["061"], "EXCLUDED", "STUDIO_CUTOUT", "", "White studio suit cutout")
    put(["141", "148", "149", "150"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "standing_8_11_23 studio cutout portrait")
    put(["186"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "Child costume graphic (KYLE)")
    put(["256"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "Transparent PNG checkerboard cutout")
    put(["258"], "EXCLUDED", "STUDIO_CUTOUT", "NON_CONSTRUCTION", "White studio background cutout")

    # --- NON_CONSTRUCTION (EXCLUDED) ---
    non_con_notes = {
        "001": ("", "Beach crowd group photo (12_Group)"),
        "002": ("", "Pop band group photo (12_Group)"),
        "003": ("", "Library group photo (12_Group)"),
        "004": ("", "Family group portrait (12_Group)"),
        "006": ("", "Classroom/training room scene"),
        "026": ("", "Tiny workers in recycling warehouse"),
        "027": ("", "Port/cargo ship scene"),
        "031": ("", "Tourists at mine entrance"),
        "074": ("", "Posed port container photo"),
        "114": ("", "Film crew shooting scene"),
        "119": ("", "Person sleeping on steps"),
        "124": ("", "Cleaner at ticket kiosks"),
        "138": ("", "standing_8_11_23 non-construction personal photo"),
        "142": ("DUPLICATE_CLUSTER", "standing_8_11_23 bedroom webcam; exact dup of #143 (S011)"),
        "143": ("DUPLICATE_CLUSTER", "standing_8_11_23 bedroom webcam; exact dup of #142 (S011)"),
        "144": ("", "standing_8_11_23 non-construction personal/street photo"),
        "145": ("DUPLICATE_CLUSTER", "standing_8_11_23 street fashion portrait; cross-split dup of #250 (S012)"),
        "146": ("", "standing_8_11_23 non-construction photo"),
        "147": ("", "standing_8_11_23 non-construction photo"),
        "153": ("", "standing_8_11_23 non-construction fitness/street photo"),
        "154": ("", "standing_8_11_23 non-construction photo"),
        "155": ("", "standing_8_11_23 non-construction photo"),
        "158": ("", "standing_8_11_23 non-construction dog-park/outdoor photo"),
        "165": ("", "Office group photo (12_Group)"),
        "166": ("", "Military uniforms group photo (12_Group)"),
        "245": ("", "Football meme graphic"),
        "249": ("", "standing_8_11_23 non-construction webcam/street photo"),
        "250": ("DUPLICATE_CLUSTER", "standing_8_11_23 street fashion portrait; cross-split dup of #145 (S012)"),
        "251": ("", "standing_8_11_23 non-construction street/motorcycle photo"),
        "252": ("", "standing_8_11_23 non-construction street/motorcycle photo"),
    }
    for qid, (extra, note) in non_con_notes.items():
        put([qid], "EXCLUDED", "NON_CONSTRUCTION", extra, note)

    # --- PRESS_EDITORIAL (EXCLUDED) ---
    press_notes = {
        "009": ("", "Press/editorial posed site group photo"),
        "010": ("", "Press/editorial posed site group photo"),
        "022": ("", "EMAT groundbreaking ceremony press photo"),
        "023": ("", "Barry Callebaut groundbreaking ceremony press photo"),
        "036": ("", "Editorial lunch photo credited to 'Photo by Stanley Li'"),
        "038": ("", "AP news editorial frame"),
        "053": ("", "Posed PR/editorial group photo"),
        "097": ("", "Dignitaries visiting port ceremony"),
        "167": ("", "Stage bridge banner event photo"),
        "180": ("", "Posed publicity photo inside excavator bucket"),
        "193": ("", "Royal/dignitary construction-site visit"),
        "194": ("", "Nighttime dignitaries editorial photo"),
        "197": ("", "PR blueprint review group photo"),
        "220": ("", "Corporate headshot (MULTIPLEX / 300 George Street)"),
        "242": ("", "Suits touring rebar — editorial/PR visit"),
    }
    for qid, (extra, note) in press_notes.items():
        put([qid], "EXCLUDED", "PRESS_EDITORIAL", extra, note)

    # --- DUPLICATE_CLUSTER_DROP (EXCLUDED) ---
    put(["072", "088", "190"], "EXCLUDED", "DUPLICATE_CLUSTER", "LABEL_DEFECT", "Same 2018/04/12-05/16 rooftop CCTV camera cluster C01 as #071/#198")
    put(["198"], "EXCLUDED", "DUPLICATE_CLUSTER", "WATERMARK_STOCK", "Same 2018/05/16 rooftop CCTV camera cluster C01; timestamp overlay 2018/05/16 16:45:16")
    put(["244", "246"], "EXCLUDED", "DUPLICATE_CLUSTER", "", "Same 2018-06-04 PTZ pier CCTV camera cluster C03 as #128 (S008, S009, S022)")

    # --- LABEL_DEFECT (EXCLUDED) ---
    defect_notes = {
        "005": ("", "Background worker unlabeled; red coveralls labeled V ambiguously"),
        "008": ("", "Right worker head cropped out; 2P/2V/1H (missing 1 helmet box); lime shirt w/o strips labeled V"),
        "034": ("", "Left worker missing V label"),
        "046": ("", "Two workers missing V/NV labels; messy annotations"),
        "047": ("", "Right worker orange vest missing V; background worker unlabeled"),
        "048": ("", "Plain orange t-shirts mislabeled as V"),
        "051": ("", "Worker wearing hi-vis vest under denim jacket mislabeled as NV"),
        "054": ("", "Zero V or NV boxes present on 2 workers wearing vests (2P/2H only)"),
        "068": ("", "Roughly five middle workers completely unlabeled"),
        "070": ("", "Right worker missing P box (1P/2H/2NV)"),
        "071": ("DUPLICATE_CLUSTER", "Left worker missing H and NV; rooftop CCTV cluster C01 (S006)"),
        "075": ("", "Three or more workers completely unlabeled"),
        "076": ("", "Left worker missing P; both workers missing NV"),
        "077": ("", "Four workers wearing hard hats missing all H boxes"),
        "079": ("", "Background worker missing NV box"),
        "087": ("", "One of five workers missing P box (4P/5H/5NV)"),
        "094": ("", "Four or more workers on right unlabeled"),
        "096": ("", "Right worker missing P; both missing NV"),
        "100": ("", "Both workers missing P and NV boxes"),
        "103": ("", "Crouching worker missing H; background incomplete"),
        "105": ("", "No V/NV boxes at all across roughly nine workers"),
        "108": ("", "Only one H box; missing P and V/NV"),
        "110": ("", "One of three workers missing NV box (3P/3H/2NV)"),
        "128": ("DUPLICATE_CLUSTER", "PTZ pier cluster C03; four workers missing H/NH"),
        "129": ("", "Two workers missing H/NH"),
        "132": ("", "Top climber missing H; overlapping middle workers incomplete"),
        "134": ("", "Two climbers on pole unlabeled"),
        "135": ("", "Top climber missing H/NV; lower two missing NV; upper worker unlabeled"),
        "176": ("", "Noisy overlapping cropped crowd; missing V/P boxes"),
        "196": ("", "5P but only 1V+2NV=3 torso boxes; far-right orange reflective vest unlabeled"),
        "204": ("", "Severe mislabel: orange reflective vest labeled NV; left worker missing P box (2P for 3 workers)"),
        "214": ("", "P boxes only — missing all H and V/NV labels"),
        "219": ("", "Three of four workers missing H; all missing V/NV"),
        "225": ("", "Three workers missing NV boxes"),
        "226": ("", "Missing H and V/NV across several workers"),
        "236": ("", "Right worker missing NV box"),
        "237": ("", "Partial worker behind right scaffold unlabeled"),
        "238": ("", "Severe mislabel: bright orange reflective vest with silver stripes labeled NV"),
    }
    for qid, (extra, note) in defect_notes.items():
        put([qid], "EXCLUDED", "LABEL_DEFECT", extra, note)

    # --- UNCERTAIN (conservatively excluded from clean pool) ---
    unc_notes = {
        "016": ("AMBIGUOUS_PPE_LABEL", "Orange full-body harness over dark shirt labeled V (not clearly a reflective vest)"),
        "083": ("AMBIGUOUS_PPE_LABEL", "Orange welding jacket without reflective strips labeled V"),
        "136": ("UNLABELED_BACKGROUND_BYSTANDER", "Unlabeled seated pedestrian visible in right mid-ground behind detour barrier"),
        "183": ("AMBIGUOUS_COPYRIGHT_OR_PROVENANCE", "Break-time outdoor scene with drink bottle; complete 3P/2H/1NH/2V/1NV boxes but uncertain site context and copyright"),
    }
    for qid, (primary, note) in unc_notes.items():
        put([qid], "UNCERTAIN", primary, "", note)

    stock_look_ids = [
        "007", "011", "017", "018", "024", "030", "033", "037", "040", "042", "044",
        "052", "056", "058", "060", "064", "066", "067", "069", "081", "084", "086",
        "093", "099", "107", "112", "117", "137", "168", "169", "173", "177", "179",
        "182", "188", "195", "200", "208", "212", "216", "218", "233", "235",
    ]
    special_stock_notes = {
        "030": "uvex-branded product promotional photo; uncertain copyright",
        "040": "Posed PR-style photo with overlapping boxes; uncertain copyright",
        "044": "Editorial street-style look; uncertain copyright",
        "067": "Window-washer posed stock look; uncertain copyright",
        "173": "Close-up branded portrait (WIMCO/JE); uncertain copyright",
        "177": "Posed smiling worker near rebar; uncertain copyright",
        "182": "Oil/gas industrial posed scene; uncertain copyright",
        "218": "Offshore oil-rig scene; uncertain copyright",
    }
    for qid in stock_look_ids:
        note = special_stock_notes.get(qid, "Posed stock/commercial/editorial appearance; upstream copyright unverified")
        put([qid], "UNCERTAIN", "AMBIGUOUS_COPYRIGHT_OR_PROVENANCE", "", note)

    # Strict completeness & exclusivity check across 001..265
    expected = {f"{i:03d}" for i in range(1, 266)}
    actual = set(d.keys())
    if actual != expected:
        missing = sorted(expected - actual)
        extra_ids = sorted(actual - expected)
        raise AssertionError(f"QA map mismatch! missing={missing}, extra={extra_ids}")
    return d


def _remap_label_file(src_label: Path, dst_label: Path) -> tuple[Counter[int], Counter[int]]:
    src_counts: Counter[int] = Counter()
    dst_counts: Counter[int] = Counter()
    out_lines: list[str] = []
    for raw_line in src_label.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 5:
            raise ValueError(f"Unexpected label line in {src_label}: {line!r}")
        src_cid = int(parts[0])
        if src_cid not in SOURCE_TO_TARGET_ID:
            raise ValueError(f"Unknown source class id {src_cid} in {src_label}")
        dst_cid = SOURCE_TO_TARGET_ID[src_cid]
        src_counts[src_cid] += 1
        dst_counts[dst_cid] += 1
        out_lines.append(f"{dst_cid} {' '.join(parts[1:])}")
    dst_label.write_text("\n".join(out_lines) + ("\n" if out_lines else ""), encoding="utf-8")
    return src_counts, dst_counts


def _render_review_sheets(items: list[dict], out_dir: Path, prefix: str, banner_bgr: tuple[int, int, int]) -> list[str]:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cols, rows_per, ts, hh, pad = 4, 4, 320, 34, 6
    per_sheet = cols * rows_per
    written: list[str] = []
    for s_idx in range((len(items) + per_sheet - 1) // per_sheet):
        batch = items[s_idx * per_sheet : (s_idx + 1) * per_sheet]
        canvas = np.full(
            (rows_per * (ts + hh + pad) + pad, cols * (ts + pad) + pad, 3),
            (28, 28, 28),
            dtype=np.uint8,
        )
        for local_i, item in enumerate(batch):
            r = local_i // cols
            c = local_i % cols
            x = pad + c * (ts + pad)
            y = pad + r * (ts + hh + pad)
            img = cv2.imread(str(WORK_DIR / item["relative_path"]), cv2.IMREAD_COLOR)
            if img is None:
                tile = np.full((ts, ts, 3), (40, 0, 120), dtype=np.uint8)
            else:
                h, w = img.shape[:2]
                sc = min(ts / w, ts / h)
                nw, nh = max(1, int(w * sc)), max(1, int(h * sc))
                res = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
                tile = np.full((ts, ts, 3), (200, 200, 200), dtype=np.uint8)
                y0, x0 = (ts - nh) // 2, (ts - nw) // 2
                tile[y0 : y0 + nh, x0 : x0 + nw] = res
            canvas[y + hh : y + hh + ts, x : x + ts] = tile
            cv2.rectangle(canvas, (x, y), (x + ts, y + hh), banner_bgr, -1)
            line1 = f"#{item['qa_id']} [{item['original_split'][0].upper()}] {item['primary_reason'][:26]}"
            line2 = item["original_filename"].split(".rf.")[0][:38]
            cv2.putText(canvas, line1, (x + 4, y + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.41, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.putText(canvas, line2, (x + 4, y + 29), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (230, 230, 230), 1, cv2.LINE_AA)
        out_path = out_dir / f"{prefix}_sheet_{s_idx + 1:02d}.jpg"
        cv2.imwrite(str(out_path), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        written.append(str(out_path.relative_to(REPO_ROOT)).replace("\\", "/"))
    return written


def _verify_original_unchanged(qa_rows: list[dict]) -> dict[str, int | bool]:
    checked = 0
    mismatches = 0
    for row in qa_rows:
        p = WORK_DIR / row["relative_path"]
        checked += 1
        if not p.is_file() or _sha256(p) != row["sha256"]:
            mismatches += 1
    return {"checked": checked, "mismatches": mismatches, "unchanged": mismatches == 0}


def main() -> int:
    qa_rows = json.loads((QA_DIR / "qa_index.json").read_text(encoding="utf-8"))
    if len(qa_rows) != 265:
        raise RuntimeError(f"Expected 265 QA rows, got {len(qa_rows)}")

    decisions = _build_decisions()

    # Reset clean candidate pool output directory cleanly (never touches external_candidate!)
    if CLEAN_DIR.exists():
        shutil.rmtree(CLEAN_DIR)
    (CLEAN_DIR / "images").mkdir(parents=True, exist_ok=True)
    (CLEAN_DIR / "labels").mkdir(parents=True, exist_ok=True)

    csv_rows: list[dict[str, str]] = []
    decision_counts: Counter[str] = Counter()
    primary_reason_counts: Counter[str] = Counter()
    decision_by_split: Counter[str] = Counter()

    pool_target_boxes: Counter[int] = Counter()
    pool_target_images: Counter[int] = Counter()
    pool_source_boxes: Counter[int] = Counter()
    pool_splits: Counter[str] = Counter()
    all_source_boxes: Counter[int] = Counter()
    all_source_images: Counter[int] = Counter()
    label_validation_errors: list[str] = []
    label_validation_warnings: list[dict[str, object]] = []

    excluded_items: list[dict] = []
    uncertain_items: list[dict] = []

    for row in qa_rows:
        qid = row["qa_id"]
        split = row["split"]
        fname = row["filename"]
        stem = row["stem"]
        src_img = WORK_DIR / row["relative_path"]
        src_lbl = EXT_DIR / split / "labels" / f"{stem}.txt"
        decision, primary, all_reasons, note = decisions[qid]
        cluster_id = CLUSTER_MAP.get(qid, "")

        img_src_classes: Counter[int] = Counter()
        for raw_line in src_lbl.read_text(encoding="utf-8").splitlines():
            parts = raw_line.split()
            if len(parts) == 5:
                cid = int(parts[0])
                img_src_classes[cid] += 1
                all_source_boxes[cid] += 1
        for cid in img_src_classes:
            all_source_images[cid] += 1

        src_class_str = ";".join(
            f"{SOURCE_NAMES[c]}:{img_src_classes[c]}" for c in sorted(img_src_classes)
        )

        decision_counts[decision] += 1
        primary_reason_counts[f"{decision}:{primary}"] += 1
        decision_by_split[f"{split}:{decision}"] += 1

        record = {
            "qa_id": qid,
            "original_split": split,
            "original_filename": fname,
            "decision": decision,
            "primary_reason": primary,
            "all_reasons": all_reasons,
            "cluster_id": cluster_id,
            "box_count": str(sum(img_src_classes.values())),
            "source_classes": src_class_str,
            "visual_note": note,
            "copyright_clearance_status": "UNVERIFIED_WEB_SOURCE",
        }
        csv_rows.append(record)

        if decision == "ELIGIBLE":
            dst_img = CLEAN_DIR / "images" / fname
            dst_lbl = CLEAN_DIR / "labels" / f"{stem}.txt"
            shutil.copy2(src_img, dst_img)
            src_c, dst_c = _remap_label_file(src_lbl, dst_lbl)
            vres = validate_yolo_label_file(dst_lbl, num_classes=NUM_CLASSES)
            if not vres.valid:
                label_validation_errors.append(f"{fname}: {vres.errors}")
            if vres.warnings:
                label_validation_warnings.append({"qa_id": qid, "file": fname, "warnings": list(vres.warnings)})
            pool_source_boxes.update(src_c)
            pool_target_boxes.update(dst_c)
            for cid in dst_c:
                pool_target_images[cid] += 1
            pool_splits[split] += 1
        elif decision == "UNCERTAIN":
            uncertain_items.append({**record, "relative_path": row["relative_path"]})
        else:
            excluded_items.append({**record, "relative_path": row["relative_path"]})

    # Write dataset.yaml matching best.pt 12-class schema
    (CLEAN_DIR / "data.yaml").write_text(
        render_dataset_yaml(dataset_root=str(CLEAN_DIR).replace("\\", "/")),
        encoding="utf-8",
    )

    # Write full 265-row exclusion log CSV
    csv_path = PREP_DIR / "EXTERNAL_DATASET_EXCLUSION_LOG.csv"
    fieldnames = [
        "qa_id",
        "original_split",
        "original_filename",
        "decision",
        "primary_reason",
        "all_reasons",
        "cluster_id",
        "box_count",
        "source_classes",
        "visual_note",
        "copyright_clearance_status",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    # Render excluded & uncertain review contact sheets
    excluded_sheets = _render_review_sheets(
        excluded_items, QA_DIR / "excluded_sheets", "excluded", (35, 35, 145)
    )
    uncertain_sheets = _render_review_sheets(
        uncertain_items, QA_DIR / "uncertain_sheets", "uncertain", (20, 105, 165)
    )

    orig_check = _verify_original_unchanged(qa_rows)
    best_pt_path = REPO_ROOT / "backend" / "storage" / "models" / "best.pt"
    best_pt_sha = _sha256(best_pt_path)

    # Load duplicate summary for cross-check
    dups = json.loads((MANIFEST_DIR / "duplicate_lists.json").read_text(encoding="utf-8"))
    strong_pairs = dups["external_internal"]["strong_near_dup_pairs"]
    border_pairs = dups["external_internal"]["borderline_pairs"]
    id_by_key = {f"{r['split']}/{r['filename']}": r["qa_id"] for r in qa_rows}

    def _pair_touches_eligible(pair: dict) -> bool:
        qa_a = id_by_key.get(pair.get("file_a", ""), "")
        qa_b = id_by_key.get(pair.get("file_b", ""), "")
        return (
            decisions.get(qa_a, ("",))[0] == "ELIGIBLE"
            or decisions.get(qa_b, ("",))[0] == "ELIGIBLE"
        )

    strong_both_eligible = [
        p for p in strong_pairs
        if decisions.get(id_by_key.get(p["file_a"], ""), ("",))[0] == "ELIGIBLE"
        and decisions.get(id_by_key.get(p["file_b"], ""), ("",))[0] == "ELIGIBLE"
    ]
    border_both_eligible = [
        p for p in border_pairs
        if decisions.get(id_by_key.get(p["file_a"], ""), ("",))[0] == "ELIGIBLE"
        and decisions.get(id_by_key.get(p["file_b"], ""), ("",))[0] == "ELIGIBLE"
    ]
    strong_touch_eligible = [p for p in strong_pairs if _pair_touches_eligible(p)]
    border_touch_eligible = [p for p in border_pairs if _pair_touches_eligible(p)]

    summary = {
        "total_images_reviewed": len(qa_rows),
        "decision_counts": dict(sorted(decision_counts.items())),
        "decision_by_split": dict(sorted(decision_by_split.items())),
        "primary_reason_counts": dict(sorted(primary_reason_counts.items())),
        "original_dataset_totals": {
            "total_boxes": sum(all_source_boxes.values()),
            "per_source_class_images": {SOURCE_NAMES[c]: all_source_images[c] for c in sorted(SOURCE_NAMES)},
            "per_source_class_boxes": {SOURCE_NAMES[c]: all_source_boxes[c] for c in sorted(SOURCE_NAMES)},
        },
        "clean_pool": {
            "image_count": decision_counts["ELIGIBLE"],
            "split_origin": dict(sorted(pool_splits.items())),
            "total_boxes": sum(pool_target_boxes.values()),
            "per_target_class_images": {
                f"{cid}:{CLASS_ID_TO_NAME[cid]}": pool_target_images[cid]
                for cid in (0, 6, 11, 5, 2)
            },
            "per_target_class_boxes": {
                f"{cid}:{CLASS_ID_TO_NAME[cid]}": pool_target_boxes[cid]
                for cid in (0, 6, 11, 5, 2)
            },
            "label_validation_errors": label_validation_errors,
            "label_validation_warnings": label_validation_warnings,
            "copyright_clearance_status": "UNVERIFIED_WEB_SOURCE",
        },
        "duplicate_checks": {
            "strong_internal_pairs_total": len(strong_pairs),
            "strong_internal_both_eligible": len(strong_both_eligible),
            "strong_internal_touch_eligible": len(strong_touch_eligible),
            "borderline_internal_pairs_total": len(border_pairs),
            "borderline_internal_both_eligible": len(border_both_eligible),
            "borderline_internal_touch_eligible": len(border_touch_eligible),
            "borderline_touch_eligible_details": [
                {
                    "qa_a": id_by_key.get(p["file_a"]),
                    "qa_b": id_by_key.get(p["file_b"]),
                    "d": p.get("hamming_distance"),
                    "cross_split": p.get("cross_split"),
                }
                for p in border_touch_eligible
            ],
            "clusters_count": len(set(CLUSTER_MAP.values())),
            "clustered_images_count": len(CLUSTER_MAP),
        },
        "sheets_written": {
            "excluded_sheets": excluded_sheets,
            "uncertain_sheets": uncertain_sheets,
        },
        "integrity_checks": {
            "original_external_dataset": orig_check,
            "best_pt_sha256": best_pt_sha.upper(),
            "best_pt_expected_match": best_pt_sha.lower() == "6eb301b36d1c9b5ad3dda145eede4c8360220a812f2d84ded2d426f478b5e863",
        },
    }

    summary_path = MANIFEST_DIR / "phase821_screening_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0 if (not label_validation_errors and orig_check["unchanged"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
