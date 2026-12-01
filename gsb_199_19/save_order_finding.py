#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Save the human/UI-facing order-card finding for gsb_solo_199_19.

The earlier primary Shadow interpretation result carries the full machine-readable
order in `params.order` and a pristine reproducible shadow report. This third
result renders the decision directly in the MatFolio Saved-findings detail as
structured tables (which survey.js renders) and sets report.decision.usable =
False with the exact reason that the R3 return photo has not been read yet, so
the app disables Verify for this pre-shoot order (the future return-based
finding is what gets verified on the committed scope).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, "/workspace")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from matfolio.store import WorkspaceStore

ROOT = Path("/workspace/gsb_199_19")
INFO = json.loads((ROOT / "store_info.json").read_text(encoding="utf-8"))
ORDER = json.loads((ROOT / "order_199_19.json").read_text(encoding="utf-8"))
DATA_ROOT = "/workspace/data"

store = WorkspaceStore(DATA_ROOT)
ws_id = INFO["workspace_id"]
r2_id = INFO["captures"]["ORIG_R2"]
l2_id = INFO["captures"]["ORIG_L2"]
primary_id = INFO["primary_finding_id"]

h_r2 = store.find_capture(r2_id, ws_id)
primary = store.find_result(primary_id)
arrays = store.load_result_arrays(primary)   # genuine Shadow interpretation planes

elim_rows = []
for r in ORDER["elimination"]["rows"]:
    if r["survives"]:
        evidence = "jointly consistent with both original codes"
        verdict = "SURVIVES"
    else:
        evidence = " ; ".join(
            f"{v['photo']} x{v['x']} read {v['observed']} but model predicts {v['predicted']}"
            for v in r["violations"])
        verdict = "ELIMINATED"
    t = r["triple"]
    elim_rows.append({
        "set_id": r["compact"],
        "A_x16_mm": t[0], "B_x26_mm": t[1], "C_x21_mm": t[2],
        "verdict": verdict,
        "eliminating_evidence": evidence,
    })

sm = ORDER["slot_resolution"]["over_survivors"]
slot_rows = []
anchor = {"R3": "x25 (D=>A=3, B=>A=2)", "R4": "none clean (x25 merged by C=1 @4)",
          "L3": "x17 (D=>B=3, B=>B=2)", "L4": "none clean (x17 merged by C=1 @4)"}
for sid in ("R3", "R4", "L3", "L4"):
    info = sm[sid]
    slot_rows.append({
        "slot": sid,
        "direction": info["direction"],
        "columns_per_mm": info["rate"],
        "delivers_A_x16_unique": "yes" if info["guarantees"]["A_x16"]["guaranteed_unique"] else "no",
        "delivers_B_x26_unique": "yes" if info["guarantees"]["B_x26"]["guaranteed_unique"] else "no",
        "clean_anchor": anchor[sid],
        "decision": "ADOPTED THIS ORDER" if sid == ORDER["decision"]["adopted_slot"]
                    else ("PRE-AUTHORIZED FOLLOW-UP FOR B_x26"
                          if ORDER["decision"]["companion_slots_for_pending"].get("B_x26") == sid
                          else "not used"),
    })

code_rows = [
    {"photo": "ORIG_R2", "direction": "right (+x)", "rate_columns_per_mm": 2,
     "code_x12_to_x30_M_markers": ORDER["original_codes"]["ORIG_R2"],
     "key_evidence": "x23 D pins C_x21=1; x22 D merged with C right shadow; x27-30 B shadow saturated"},
    {"photo": "ORIG_L2", "direction": "left (-x)", "rate_columns_per_mm": 2,
     "code_x12_to_x30_M_markers": ORDER["original_codes"]["ORIG_L2"],
     "key_evidence": "x19 D pins C_x21=1; x20 D merged with C left shadow; x12-15 A shadow saturated"},
]

gate_rows = [
    {"gate": "REJECT_PHOTO", "condition_on_return_code": "no survivor triple explains the whole band D/B code",
     "action": "return the photo; no Verify"},
    {"gate": "PENDING_FURTHER_EVIDENCE", "condition_on_return_code": "compatible sets remain but committed A_x16 is not unique (e.g. anchor x25 read U/? )",
     "action": "keep pending; shoot companion L3 for B or re-shoot R3"},
    {"gate": "READY_TO_VERIFY_COMMITTED_SCOPE", "condition_on_return_code": "R3 anchor x25 is hard D or B -> A_x16 unique 3 or 2 mm",
     "action": "Verify only committed scope A_x16; B_x26 stays unknown until L3"},
]

scope_rows = [
    {"embossing": "A_x16", "base_column_x": 16, "allowed_mm": "2 or 3",
     "status": "COMMITTED on this R3 order", "resolving_slot": "R3", "anchor": "x25"},
    {"embossing": "B_x26", "base_column_x": 26, "allowed_mm": "2 or 3",
     "status": "PENDING / not measured on this order", "resolving_slot": "L3 (follow-up)", "anchor": "x17"},
    {"embossing": "C_x21", "base_column_x": 21, "allowed_mm": "0 or 1",
     "status": "already fixed by original pair = 1 mm", "resolving_slot": "ORIG_R2 x23 + ORIG_L2 x19", "anchor": "x19/x23"},
]

report = {
    "title": "影带灯槽单 gsb_solo_199_19 · 采用 R3 右3列 · 承诺 A_x16 / B_x26 待 L3",
    "unit": "shadow-band order (mm)",
    "default_layer": "shade",
    "captures": [
        {"id": r2_id,
         "name": "ORIG_R2 · side light, shadows RIGHT 2 col/mm (x=12..30,y=22)",
         "capture_time": "2026-12-01T10:00:00+00:00"},
        {"id": l2_id,
         "name": "ORIG_L2 · side light, shadows LEFT 2 col/mm (x=12..30,y=22)",
         "capture_time": "2026-12-01T10:05:00+00:00"},
    ],
    "statistics": {
        "task_id": "gsb_solo_199_19",
        "surviving_complete_sets": len(ORDER["survivors_triples"]),
        "adopted_slot": ORDER["decision"]["adopted_slot"],
        "committed_scope": "A_x16 only",
        "pending_scope": "B_x26 via L3",
        "C_x21_fixed_mm": 1,
        "original_R2_code": ORDER["original_codes"]["ORIG_R2"],
        "original_L2_code": ORDER["original_codes"]["ORIG_L2"],
        "r3_anchor_x25": "D -> A_x16=3mm ; B -> A_x16=2mm",
    },
    "decision": {
        "usable": False,
        "reason": ("Pre-shoot order saved with Save finding. The R3 return photo has not "
                   "been read yet, so the committed embossing A_x16 is not measured and "
                   "this order record must not be Verify'd now. After the independent "
                   "return is read in Paired image luminance, apply return_gate tables "
                   "and verify only A_x16 when unique; B_x26 remains unknown until L3."),
    },
    "height_set_ledger": elim_rows,
    "slot_resolution_matrix": slot_rows,
    "original_band_codes": code_rows,
    "return_verification_gates": gate_rows,
    "signable_scope": scope_rows,
    "legend": ("Gray-code rule at y=22 x=12..30: <=40 dark D, >=170 bright B, "
               "mask-supported middle U, unsupported/missing ? (never bright); "
               "x=16,21,26 are base markers M and are not band-shadow evidence. "
               "Shadows are the union of r*h adjacent columns from the first cell "
               "next to each base toward the lamp-back side."),
}

params = {
    "kind": "shadow-band-lamp-slot-order-card",
    "task_id": "gsb_solo_199_19",
    "adopted_slot": "R3",
    "signable_scope": ORDER["decision"]["signable_scope"],
    "companion_slots_for_pending": ORDER["decision"]["companion_slots_for_pending"],
    "full_order_json": str(ROOT / "order_199_19.json"),
    "full_markdown_report": str(ROOT / "FINDING.md"),
    "primary_machine_finding_id": primary_id,
    "order": ORDER,
}

result = store.create_result(ws_id, "shadow", [h_r2], params, report, arrays)
print("order-card finding:", result.id)
INFO["order_card_finding_id"] = result.id
INFO["primary_finding_id"] = primary_id
(ROOT / "store_info.json").write_text(json.dumps(INFO, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
print("updated store_info.json")
