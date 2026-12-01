#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Persist the gsb_solo_199_19 order into the NATIVE MatFolio store
(/workspace/data/survey.sqlite3) using the app's own WorkspaceStore and the
registered 'shadow' (Shadow interpretation) operation.

Creates:
  * one survey workspace for the shadow-band lamp-slot order
  * two captures = the two original side-light plates (PNG + support)
  * one PRIMARY Shadow interpretation finding whose `params.order` carries the
    full machine-readable order (adopted slot, both photo refs, original codes,
    elimination ledger, survivor sets, slot matrix, signable scope, return
    protocol) -- this is the 'Save finding' record that survives reopen
  * one secondary ordinary Shadow interpretation finding for the left photo
"""
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "/workspace")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from matfolio.store import WorkspaceStore
from matfolio.frame import Frame, Scene
from matfolio.operations import compute

import shadow_model as M

ROOT = Path("/workspace/gsb_199_19")
DATA_ROOT = "/workspace/data"
R2_PNG = ROOT / "photos" / "original_R2_shadow_right_2col.png"
L2_PNG = ROOT / "photos" / "original_L2_shadow_left_2col.png"
ORDER_JSON = ROOT / "order_199_19.json"
INFO_JSON = ROOT / "store_info.json"

TITLE = "GSB-199-19 · 纸卡三凸印影带灯槽单（采用 R3 · 承诺 A_x16）"
LOCATION = "/workspace/gsb_199_19 · local MatFolio evidence"


def load_frame(png_path: Path, name: str, captured_at: str, notes: str) -> Frame:
    img = Image.open(png_path).convert("RGBA")
    rgb = np.asarray(img, dtype=np.uint8)[:, :, :3]
    valid = np.asarray(img, dtype=np.uint8)[:, :, 3] == 255
    scene = Scene(
        name=name,
        captured_at=captured_at,
        instrument="MatFolio Shadow bench · gsb_solo_199_19",
        orientation="upright",
        light_mode="raking",
        specimen_kind="mat-reference",
        specimen_part="whole-specimen",
        mm_per_pixel=1.0,            # one original band column = 1 mm
        notes=notes,
        synthetic=True,              # deterministic reconstruction from the brief
    )
    return Frame(rgb=rgb, valid=valid, metadata=scene)


def main():
    store = WorkspaceStore(DATA_ROOT)

    # get-or-create survey by exact title
    ws = next((w for w in store.workspaces() if w["title"] == TITLE), None)
    if ws is None:
        ws = store.create_workspace(TITLE, LOCATION)
    ws_id = ws["id"]
    print("workspace:", ws_id, TITLE)

    note_r = ("Two side-lit original plates of the three raised embossings; "
              "right-cast net 2 columns/mm at band y=22 x=12..30. "
              "No source photo files were shipped in the task container; this "
              "PNG is a deterministic reconstruction from the gsb_solo_199_19 "
              "work-card brief and its band codes were pixel-read back.")
    note_l = note_r.replace("right-cast net 2 columns/mm",
                             "left-cast net 2 columns/mm")
    frame_r = load_frame(R2_PNG,
                          "ORIG_R2 · side light, shadows RIGHT 2 col/mm (x=12..30,y=22)",
                          "2026-12-01T10:00:00+00:00", note_r)
    frame_l = load_frame(L2_PNG,
                          "ORIG_L2 · side light, shadows LEFT 2 col/mm (x=12..30,y=22)",
                          "2026-12-01T10:05:00+00:00", note_l)

    # Idempotent captures: reuse captures whose name matches if rerun.
    existing = {c.measurement.name: c for c in store.list_captures(ws_id)}
    h_r = existing.get(frame_r.metadata.name) or store.add_capture(ws_id, frame_r)
    h_l = existing.get(frame_l.metadata.name) or store.add_capture(ws_id, frame_l)
    print("captures:", h_r.id, h_l.id)

    # Pixel-read the band from the stored-source PNGs and build the order.
    read_r = M.read_band_png(R2_PNG)
    read_l = M.read_band_png(L2_PNG)
    order = M.build_order(read_r["code"], read_l["code"],
                          reads={"ORIG_R2": read_r, "ORIG_L2": read_l})
    order["photo_refs"] = {
        "ORIG_R2": {"capture_id": h_r.id, "frame_hash": h_r.frame_hash,
                    "name": h_r.measurement.name, "png": str(R2_PNG),
                    "measurement_hash": h_r.binding()["measurement_hash"]},
        "ORIG_L2": {"capture_id": h_l.id, "frame_hash": h_l.frame_hash,
                    "name": h_l.measurement.name, "png": str(L2_PNG),
                    "measurement_hash": h_l.binding()["measurement_hash"]},
    }
    ORDER_JSON.write_text(json.dumps(order, ensure_ascii=False, indent=2,
                                     default=str), encoding="utf-8")

    # PRIMARY native Shadow interpretation finding on ORIG_R2, with the full
    # order carried in the saved parameters (the durable 'Save finding' record).
    handles_r = [h_r]
    _frames, options_r, report_r, arrays_r = compute(
        store, ws_id, "shadow", [h_r.id], {"order": order})
    primary = store.create_result(ws_id, "shadow", handles_r,
                                  options_r, report_r, arrays_r)
    print("primary finding:", primary.id, "fingerprint", primary.fingerprint[:16])

    # Secondary ordinary Shadow interpretation statistics on ORIG_L2.
    _frames2, options_l, report_l, arrays_l = compute(
        store, ws_id, "shadow", [h_l.id], {})
    secondary = store.create_result(ws_id, "shadow", [h_l],
                                    options_l, report_l, arrays_l)
    print("secondary finding:", secondary.id)

    info = {"data_root": DATA_ROOT, "workspace_id": ws_id,
            "captures": {"ORIG_R2": h_r.id, "ORIG_L2": h_l.id},
            "primary_finding_id": primary.id,
            "secondary_finding_id": secondary.id,
            "adopted_slot": order["decision"]["adopted_slot"],
            "signable_scope": order["decision"]["signable_scope"],
            "survivors": order["elimination"]["survivor_names"]}
    INFO_JSON.write_text(json.dumps(info, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
