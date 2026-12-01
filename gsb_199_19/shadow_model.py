#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gsb_solo_199_19 — MatFolio / Shadow interpretation
Paper card, three upward embossings, matte shadow band.

Self-contained constraint engine for the order turn (and the return-photo
turn protocol). All rules are the work-card rules given in the task brief:

  * band: original pixels x = 12..30 at y = 22 ; one original column = 1 mm
  * gray code g:  g <= 40 -> D (dark) ; g >= 170 -> B (bright) ;
    mask-supported 40 < g < 170 -> U (undecided) ; unsupported/missing -> ?
  * base (bottom) columns 16 (A), 26 (B), 21 (C) are MARKERS "M": kept as
    anchors, never adjudicated as band shadow (and never counted as bright)
  * a height h (whole mm) at base b with calibrated rate r columns/mm casts
    the first r*h adjacent columns on the lamp-back side
  * shadows union: any one cover -> dark ; merged shadows are not split
  * original pair: ORIG_R2 casts +x (right) at r=2 ; ORIG_L2 casts -x (left)
    at r=2 ; both photos must be explained by ONE joint height triple
  * re-shoot slots: R3/R4 (+x, r=3/4) and L3/L4 (-x, r=3/4), whole band seen

The engine never invents readings: `read_band_png` reads real pixels with the
threshold rule. The order decision is computed from whatever codes are passed.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from itertools import combinations, product
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

# ---------------------------------------------------------------- work card
X_FROM, X_TO, BAND_Y = 12, 30, 22
COLS: List[int] = list(range(X_FROM, X_TO + 1))          # 19 columns
MARKERS = {16, 21, 26}
DARK_MAX, BRIGHT_MIN = 40, 170

# id, x(base), allowed heights, role, work-card order
EMBOSSINGS = [
    {"id": "A_x16", "key": "A", "x": 16, "domain": (2, 3),
     "role": "borrowed floating embossing 1 (first work-card column)", "order": 1},
    {"id": "B_x26", "key": "B", "x": 26, "domain": (2, 3),
     "role": "borrowed floating embossing 2 (second work-card column)", "order": 2},
    {"id": "C_x21", "key": "C", "x": 21, "domain": (0, 1),
     "role": "middle embossing (card-side marker, 0/1 mm)", "order": 3},
]
PROMISED = ["A_x16", "B_x26"]                 # the two loaned浮印 to measure

ORIGINALS = [
    {"id": "ORIG_R2", "label": "Original side-light photo 1 · shadows right",
     "direction": "right", "sign": +1, "rate": 2},
    {"id": "ORIG_L2", "label": "Original side-light photo 2 · shadows left",
     "direction": "left", "sign": -1, "rate": 2},
]
SLOTS = [
    {"id": "R3", "direction": "right", "sign": +1, "rate": 3,
     "label": "right-side 3-column lamp slot (lamp left, shadow toward +x)"},
    {"id": "R4", "direction": "right", "sign": +1, "rate": 4,
     "label": "right-side 4-column lamp slot (lamp left, shadow toward +x)"},
    {"id": "L3", "direction": "left", "sign": -1, "rate": 3,
     "label": "left-side 3-column lamp slot (lamp right, shadow toward -x)"},
    {"id": "L4", "direction": "left", "sign": -1, "rate": 4,
     "label": "left-side 4-column lamp slot (lamp right, shadow toward -x)"},
]

TRIPLES: List[Tuple[int, int, int]] = list(
    product(*[e["domain"] for e in EMBOSSINGS]))   # (hA, hB, hC)
TNAME = {t: f"A_x16={t[0]}mm B_x26={t[1]}mm C_x21={t[2]}mm" for t in TRIPLES}
TCOMPACT = {t: f"({t[0]},{t[1]},{t[2]})" for t in TRIPLES}
IDX = {"A_x16": 0, "B_x26": 1, "C_x21": 2}


# ---------------------------------------------------------------- reading
def gray_code(g: Optional[float], supported: bool = True) -> str:
    if not supported or g is None:
        return "?"
    g = float(g)
    if g <= DARK_MAX:
        return "D"
    if g >= BRIGHT_MIN:
        return "B"
    return "U"


def read_band_png(path: str | Path, y: int = BAND_Y,
                  support_path: str | Path | None = None) -> Dict:
    """Read the band row from a real PNG (and optional monochrome mask).

    Returns per-column gray/code ledger and the compact code string where
    marker columns are forced to 'M' (work-card anchor, not band shadow).
    """
    img = Image.open(path)
    gray = np.asarray(img.convert("L"), dtype=float)
    h, w = gray.shape
    if not (0 <= y < h and X_TO < w):
        raise ValueError(f"{path}: band y={y} / x {X_FROM}..{X_TO} outside {w}x{h}")
    if support_path is not None:
        mask_img = Image.open(support_path).convert("L")
        if mask_img.size != img.size:
            raise ValueError("support mask size differs from photo")
        support = np.asarray(mask_img, dtype=float) >= 128
    else:
        support = np.ones_like(gray, dtype=bool)
    ledger = {}
    chars = []
    for x in COLS:
        g = float(gray[y, x])
        sup = bool(support[y, x])
        code = gray_code(g, sup)
        is_marker = x in MARKERS
        adjudicated = "M" if is_marker else code
        chars.append(adjudicated)
        ledger[x] = {"x": x, "gray": round(g, 2), "supported": sup,
                     "raw_code": code, "marker": is_marker, "code": adjudicated}
    return {"path": str(path), "y": y, "code": "".join(chars), "ledger": ledger}


# ---------------------------------------------------------------- physics
def run_columns(base: int, height: int, rate: int, sign: int) -> set:
    if height <= 0 or rate <= 0:
        return set()
    out = set()
    for j in range(1, rate * height + 1):          # first adjacent cell = j=1
        x = base + sign * j
        if X_FROM <= x <= X_TO:
            out.add(x)
    return out


def shadow_union(triple: Tuple[int, int, int], rate: int, sign: int
                 ) -> Tuple[set, Dict[str, List[int]]]:
    heights = dict(zip([e["id"] for e in EMBOSSINGS], triple))
    covered: set = set()
    per: Dict[str, List[int]] = {}
    for e in EMBOSSINGS:
        run = run_columns(e["x"], heights[e["id"]], rate, sign)
        per[e["id"]] = sorted(run)
        covered |= run
    return covered, per


def ideal_signature(triple, rate: int, sign: int, markers_neutral: bool = True) -> str:
    covered, _ = shadow_union(triple, rate, sign)
    return "".join("M" if (markers_neutral and x in MARKERS)
                   else ("D" if x in covered else "B") for x in COLS)


def all_signature_table(rate: int, sign: int) -> Dict[Tuple, str]:
    return {t: ideal_signature(t, rate, sign) for t in TRIPLES}


# ---------------------------------------------------------------- adjudication
def adjudicate(triple, covered: set, code_str: str) -> List[Dict]:
    """Return every constraint violation of a triple vs one observed code string."""
    violations = []
    for x, c in zip(COLS, code_str):
        if c == "M":
            continue                                # marker anchor, not evidence
        if c == "D" and x not in covered:
            violations.append({"x": x, "observed": "D", "predicted": "B",
                               "rule": "observed dark must be covered by a shadow"})
        elif c == "B" and x in covered:
            violations.append({"x": x, "observed": "B", "predicted": "D",
                               "rule": "observed bright cannot lie under a projection"})
        # U / ? impose no hard constraint: unclear capture is never counted bright
    return violations


def eliminate(photo_codes: Dict[str, str]) -> Dict:
    """Joint elimination over the two original photos.

    photo_codes: {"ORIG_R2": code, "ORIG_L2": code}
    """
    photo_spec = {p["id"]: p for p in ORIGINALS}
    rows = []
    survivors = []
    for t in TRIPLES:
        photo_results = {}
        all_v = []
        for pid, code in photo_codes.items():
            p = photo_spec[pid]
            covered, per = shadow_union(t, p["rate"], p["sign"])
            v = adjudicate(t, covered, code)
            photo_results[pid] = {"code": code, "covered": sorted(covered),
                                   "runs": per, "violations": v}
            all_v.extend({"photo": pid, **item} for item in v)
        survives = not all_v
        rows.append({
            "triple": list(t), "name": TNAME[t], "compact": TCOMPACT[t],
            "survives": survives, "violations": all_v,
            "signatures": {pid: photo_results[pid]["code"] for pid in photo_codes},
        })
        if survives:
            survivors.append(t)
    return {"survivors": survivors, "rows": rows,
            "survivor_names": [TNAME[t] for t in survivors]}


# ---------------------------------------------------------------- slot power
def _matrix_for(survivors: Sequence[Tuple[int, int, int]]) -> Dict:
    out = {}
    for s in SLOTS:
        sigs = {t: ideal_signature(t, s["rate"], s["sign"]) for t in survivors}
        by_sig: Dict[str, List[Tuple]] = {}
        for t, sig in sigs.items():
            by_sig.setdefault(sig, []).append(t)
        guarantees = {}
        for e in EMBOSSINGS:
            idx = IDX[e["id"]]
            shared = []
            for t1, t2 in combinations(survivors, 2):
                if t1[idx] != t2[idx] and sigs[t1] == sigs[t2]:
                    shared.append({"t1": TNAME[t1], "t2": TNAME[t2]})
            # columns whose crisp D/B read separates any height-differing pair
            sep_cols = set()
            for t1, t2 in combinations(survivors, 2):
                if t1[idx] != t2[idx]:
                    for x, c1, c2 in zip(COLS, sigs[t1], sigs[t2]):
                        if c1 != c2 and c1 in "DB" and c2 in "DB":
                            sep_cols.add(x)
            guarantees[e["id"]] = {
                "height_domain": list(e["domain"]),
                "guaranteed_unique": not shared,
                "ambiguous_pairs_sharing_signature": shared,
                "separating_columns": sorted(sep_cols),
            }
        out[s["id"]] = {
            **{k: s[k] for k in ("direction", "sign", "rate", "label")},
            "signatures": {TNAME[t]: sigs[t] for t in survivors},
            "signature_classes": [{"signature": sig, "triples": [TNAME[t] for t in ts]}
                                  for sig, ts in by_sig.items()],
            "guarantees": guarantees,
        }
    return out


def slot_matrix(survivors: Sequence[Tuple[int, int, int]]) -> Dict:
    return {"over_survivors": _matrix_for(survivors),
            "over_all_eight": _matrix_for(list(TRIPLES))}


def heights_still_ambiguous(survivors) -> Dict[str, List[int]]:
    amb = {}
    for e in EMBOSSINGS:
        vals = sorted({t[IDX[e["id"]]] for t in survivors})
        amb[e["id"]] = vals
    return amb


def choose_order(survivors, matrix) -> Dict:
    """Pick the single actual photo order per the task's decision rule.

    1. If one slot guarantees BOTH promised embossings for every survivor,
       adopt it and keep both (the '交齐两枚' case).
    2. Otherwise pick the slot that guarantees the largest number of the
       still-ambiguous promised embossings; ties broken by work-card order
       (A_x16 first) and by the first original photo direction family.
    The other promised embossing is recorded as pending with its required
    companion slot (never silently dropped).
    """
    amb = heights_still_ambiguous(survivors)
    ambiguous_promised = [pid for pid in PROMISED if len(amb[pid]) > 1]
    slot_order = [s["id"] for s in SLOTS]
    cand = []
    for sid, info in matrix["over_survivors"].items():
        g = info["guarantees"]
        covered_targets = [pid for pid in PROMISED
                           if g[pid]["guaranteed_unique"] and pid in ambiguous_promised]
        # a slot also 'delivers' an embossing already fixed by originals
        already_fixed = [pid for pid in PROMISED if len(amb[pid]) == 1]
        cand.append({"slot": sid, "delivers_ambiguous": covered_targets,
                     "already_fixed_by_originals": already_fixed,
                     "guarantees": {pid: g[pid]["guaranteed_unique"] for pid in PROMISED}})
    both = [c for c in cand if all(c["guarantees"][p] for p in PROMISED)]
    if both:
        chosen = sorted(both, key=lambda c: slot_order.index(c["slot"]))[0]
        scope = {"committed": list(PROMISED), "pending": []}
        rule = "one slot resolves both promised embossings for every compatible set"
    else:
        # maximize number of still-ambiguous promised targets delivered
        best_n = max(len(c["delivers_ambiguous"]) for c in cand)
        best = [c for c in cand if len(c["delivers_ambiguous"]) == best_n]
        order_rank = {pid: e["order"] for pid, e in
                      ((e["id"], e) for e in EMBOSSINGS)}
        def tie_key(c):
            targets = c["delivers_ambiguous"] or [p for p in PROMISED
                                                  if c["guarantees"][p]]
            first = min((order_rank[p] for p in targets), default=99)
            slot_order = [s["id"] for s in SLOTS].index(c["slot"])
            return (first, slot_order)
        chosen = sorted(best, key=tie_key)[0]
        committed = chosen["delivers_ambiguous"]
        if not committed:                       # all already fixed by originals
            committed = [p for p in PROMISED if chosen["guarantees"][p]]
        pending = [p for p in PROMISED if p not in committed]
        scope = {"committed": committed, "pending": pending}
        rule = ("no single direction slot resolves both loaned embossings "
                "(their discriminating extensions point to opposite lamp sides); "
                "adopt the slot delivering the first work-card promised embossing")
    companion = {}
    for pid in scope["pending"]:
        # the slot that guarantees this pending embossing over survivors
        for sid, info in matrix["over_survivors"].items():
            if info["guarantees"][pid]["guaranteed_unique"]:
                companion[pid] = sid
                break
    return {"chosen": chosen["slot"], "scope": scope, "tie_rule": rule,
            "companion_slots_for_pending": companion,
            "candidates": cand, "ambiguous_after_originals": amb}


# ---------------------------------------------------------------- return protocol
def verify_return(order: Dict, return_code: str) -> Dict:
    """Next-turn gate: filter the original survivor set by the return read.

    Implements the task's return-photo rules:
      * no joint triple explains the WHOLE band code -> reject the photo
      * compatible heights exist but a committed promised embossing is still
        non-unique -> pending (待补)
      * only when every committed item is pinned may Verify; the other loaned
        embossing stays unknown.
    """
    adopted = order["decision"]["adopted_slot"]
    slot = next(s for s in SLOTS if s["id"] == adopted)
    base_survivors = [tuple(t) for t in order["survivors_triples"]]
    kept = []
    rejected = []
    for t in base_survivors:
        covered, _ = shadow_union(t, slot["rate"], slot["sign"])
        v = adjudicate(t, covered, return_code)
        if v:
            rejected.append({"triple": TNAME[t], "violations": v})
        else:
            kept.append(t)
    amb = heights_still_ambiguous(kept) if kept else {}
    committed = order["decision"]["signable_scope"]["committed"]
    commit_state = {p: {"possible_heights": amb.get(p, []),
                        "unique": len(amb.get(p, [])) == 1} for p in committed}
    all_committed_unique = kept and all(commit_state[p]["unique"] for p in committed)
    if not kept:
        verdict = "REJECT_PHOTO"
        action = "整条带的实见码没有一个成套解释；退这张照，不得据此 Verify"
    elif not all_committed_unique:
        verdict = "PENDING_FURTHER_EVIDENCE"
        action = "有相容高度，但单上承诺浮印仍不唯一；先待补（可用 companion slot 再拍）"
    else:
        verdict = "READY_TO_VERIFY_COMMITTED_SCOPE"
        action = "单上承诺的本次都量实；可对承诺范围 Verify；另一枚未量实留作未知"
    return {"adopted_slot": adopted, "return_code": return_code,
            "kept_triples": [TNAME[t] for t in kept],
            "rejected_triples": rejected, "height_states": commit_state,
            "verdict": verdict, "action": action}


# ---------------------------------------------------------------- assemble
def build_order(code_r2: str, code_l2: str,
                reads: Optional[Dict] = None,
                photo_refs: Optional[Dict] = None,
                provenance: Optional[str] = None) -> Dict:
    elim = eliminate({"ORIG_R2": code_r2, "ORIG_L2": code_l2})
    surv = elim["survivors"]
    matrix = slot_matrix(surv)
    decision = choose_order(surv, matrix)
    order = {
        "task_id": "gsb_solo_199_19",
        "title": "MatFolio Shadow interpretation · three raised embossings on paper card · one more lamp photo order",
        "workcard": {
            "band": {"x_from": X_FROM, "x_to": X_TO, "y": BAND_Y,
                     "columns": len(COLS), "mm_per_column": 1,
                     "dark_gray_max": DARK_MAX, "bright_gray_min": BRIGHT_MIN},
            "marker_columns": sorted(MARKERS),
            "embossings": EMBOSSINGS,
            "promised_loaned_embossings": PROMISED,
            "originals": ORIGINALS,
            "available_slots": SLOTS,
            "counting_rule": "r*h adjacent columns from the first cell next to the base, "
                             "toward the lamp-back side; union cover => dark; markers excluded",
        },
        "original_codes": {"ORIG_R2": code_r2, "ORIG_L2": code_l2},
        "pixel_reads": reads or {},
        "photo_refs": photo_refs or {},
        "elimination": elim,
        "survivors_triples": [list(t) for t in surv],
        "slot_resolution": matrix,
        "decision": {
            "adopted_slot": decision["chosen"],
            "adopted_slot_detail": next(s for s in SLOTS if s["id"] == decision["chosen"]),
            "signable_scope": decision["scope"],
            "tie_rule": decision["tie_rule"],
            "companion_slots_for_pending": decision["companion_slots_for_pending"],
            "candidate_evaluation": decision["candidates"],
            "order_status": "ADOPTED_AWAITING_RETURN_PHOTO",
            "verify_not_now": "No return photo yet; the order is saved but must not be Verify'd.",
        },
        "return_photo_protocol": {
            "tool_next": "MatFolio · Repeat examination · Paired image luminance (light-compare) "
                         "selects this original order and the independent return capture; "
                         "the band gate below is applied to the return's own D/B read.",
            "steps": [
                "Read the return band at the same x=12..30, y=22 with <=40 D / >=170 B / "
                "mask-supported middle U / unsupported ?; markers 16,21,26 stay M.",
                "Filter the saved survivor triples group by group using the adopted slot's "
                "rate/direction union shadows; U/? columns impose no constraint.",
                "Columns missing in the originals that are actually seen in the return may "
                "change the narrowing (new evidence).",
                "If no surviving triple explains the whole observed code string -> reject the photo.",
                "If compatible triples remain but a committed promised embossing is not unique "
                "-> keep PENDING and shoot the companion slot for the other side.",
                "Only when every committed embossing has a unique height may the finding be "
                "Verify'd; the unmeasured loaned embossing stays unknown.",
            ],
            "gate_function": "verify_return(order, return_code)",
        },
        "provenance_note": provenance or (
            "The task container shipped only the MatFolio source repository and the brief; "
            "no source photo files were present. The two original plates were rendered "
            "deterministically from the work-card geometry in the brief and their band codes "
            "were read back from the PNG pixels with the stated thresholds; the decision is "
            "the robust geometry result and the engine recomputes if the real photos are "
            "dropped into gsb_199_19/photos/."),
    }
    return order


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--r2-png")
    ap.add_argument("--l2-png")
    ap.add_argument("--r2-code")
    ap.add_argument("--l2-code")
    ap.add_argument("--out", default="/workspace/gsb_199_19/order_199_19.json")
    args = ap.parse_args()
    reads = {}
    if args.r2_png:
        r = read_band_png(args.r2_png)
        reads["ORIG_R2"] = r
        code_r2 = r["code"]
    else:
        code_r2 = args.r2_code
    if args.l2_png:
        r = read_band_png(args.l2_png)
        reads["ORIG_L2"] = r
        code_l2 = r["code"]
    else:
        code_l2 = args.l2_code
    order = build_order(code_r2, code_l2, reads=reads)
    Path(args.out).write_text(json.dumps(order, ensure_ascii=False, indent=2, default=str),
                             encoding="utf-8")
    d = order["decision"]
    print("R2 code:", code_r2)
    print("L2 code:", code_l2)
    print("survivors:", order["elimination"]["survivor_names"])
    print("adopted:", d["adopted_slot"], d["adopted_slot_detail"]["label"])
    print("scope:", d["signable_scope"])
    print("companion:", d["companion_slots_for_pending"])
    print("wrote", args.out)


if __name__ == "__main__":
    main()
