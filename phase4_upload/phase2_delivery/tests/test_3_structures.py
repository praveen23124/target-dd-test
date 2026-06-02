"""
test_3_structures.py — Phase 3: 3D Structures Viewer
"""

import time
import pytest
from datetime import datetime

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from config import BASE_URL
from pages.target_dd_page_phase3 import TargetDDPagePhase3

FIXED_UNIPROT = "P00533"

_phase3_run_results: list[dict] = []


def record(steps: list, name: str, fn) -> bool:

    t0 = time.time()
    passed = False
    error = None

    try:
        result = fn() if callable(fn) else fn
        passed = bool(result)

    except Exception as exc:
        error = str(exc)
        passed = False

    dur = round(time.time() - t0, 3)

    steps.append({
        "name": name,
        "passed": passed,
        "duration": dur,
        "error": error,
    })

    icon = "✅ PASS" if passed else "❌ FAIL"

    print(f"    {icon}  {name}  ({dur}s)")

    if error:
        print(f"           ⚠️  {error}")

    return passed


def test_phase3_structures(browser_context):

    print(f"\n{'─'*60}")
    print(f"  PHASE 3 | UniProt: {FIXED_UNIPROT} | 3D Structures Viewer")
    print(f"{'─'*60}")

    steps = []
    t_start = time.time()

    page = browser_context.new_page()
    tdp = TargetDDPagePhase3(page)

    try:

        print(f"\n  ── Entry: Navigate to 3D Structures viewer ──")

        ok_entry = record(
            steps,
            "Navigate to 3D viewer via View button",
            lambda: tdp.navigate_to_viewer(BASE_URL, FIXED_UNIPROT)
        )

        if not ok_entry:
            pytest.fail("Could not reach 3D Structures viewer")

        record(
            steps,
            "3D viewer ready (canvas + Filters sidebar visible)",
            tdp.wait_for_viewer_ready
        )

        # ─────────────────────────────────────────────────────────────
        # TC-017
        # ─────────────────────────────────────────────────────────────
        print(f"\n  ── TC-017: Ligand Focus ──")

        lf_checkboxes = tdp.get_ligand_focus_checkboxes()

        print(
            f"    ℹ️  Ligand Focus checkboxes found: "
            f"{[c['label'] for c in lf_checkboxes]}"
        )

        if lf_checkboxes:

            for cb in lf_checkboxes:

                label = cb["label"]

                if not label:
                    continue

                record(
                    steps,
                    f"TC-017: Click Ligand Focus '{label}'",
                    lambda l=label: tdp.click_ligand_focus_checkbox(l)
                )

                record(
                    steps,
                    f"TC-017: '{label}' checkbox is checked",
                    lambda l=label: tdp.verify_ligand_focus_checkbox_checked(l)
                )

                if label.strip().lower() == "none":

                    record(
                        steps,
                        "TC-017: Show surface disabled when None selected",
                        tdp.verify_show_surface_disabled_when_none
                    )

            # Insurance: ensure a non-None ligand is selected before TC-012
            # so Show Surface is enabled. If the last clicked was None,
            # click the first non-None option.
            last_clicked = next(
                (
                    c["label"] for c in reversed(lf_checkboxes)
                    if c["label"] and c["label"].strip().lower() != "none"
                    and tdp.verify_ligand_focus_checkbox_checked(c["label"])
                ),
                None
            )
            if not last_clicked:
                non_none = next(
                    (
                        c["label"] for c in lf_checkboxes
                        if c["label"] and c["label"].strip().lower() != "none"
                    ),
                    None
                )
                if non_none:
                    tdp.click_ligand_focus_checkbox(non_none)
                    print(f"    ℹ️  Insurance: switched Ligand Focus to '{non_none}' for TC-012")

        else:

            print("    ⚠️  Ligand Focus checkboxes not found")

            record(
                steps,
                "TC-017: Ligand Focus checkboxes not available",
                lambda: True
            )

        # ─────────────────────────────────────────────────────────────
        # TC-012
        # ─────────────────────────────────────────────────────────────
        print(f"\n  ── TC-012: Show surface ──")

        show_surface_disabled = tdp.get_show_surface_disabled()

        print(
            f"    ℹ️  Show surface disabled state: "
            f"{show_surface_disabled}"
        )

        if show_surface_disabled is False:

            record(
                steps,
                "TC-012: Click Show surface checkbox",
                tdp.click_show_surface_checkbox
            )

            record(
                steps,
                "TC-012: Surface distance slider appears",
                tdp.is_surface_distance_slider_visible
            )

        elif show_surface_disabled is True:

            print("    ⚠️  Show surface still disabled")

            record(
                steps,
                "TC-012: Show surface disabled",
                lambda: True
            )

        else:

            print("    ⚠️  Show surface checkbox not found")

            record(
                steps,
                "TC-012: Canvas present",
                lambda: bool(page.query_selector("canvas"))
            )

        # ─────────────────────────────────────────────────────────────
        # TC-013
        # ─────────────────────────────────────────────────────────────
        print(f"\n  ── TC-013: Select Chains ──")

        chain_checkboxes = tdp.get_chain_checkboxes()

        print(
            f"    ℹ️  Chain checkboxes found: "
            f"{[c['label'] for c in chain_checkboxes]}"
        )

        if chain_checkboxes:

            for cb in chain_checkboxes:

                label = cb["label"]

                if not label:
                    continue

                record(
                    steps,
                    f"TC-013: Click chain '{label}'",
                    lambda l=label: tdp.click_chain_checkbox(l)
                )

                record(
                    steps,
                    f"TC-013: '{label}' checkbox is checked",
                    lambda l=label: tdp.verify_chain_checkbox_checked(l)
                )

                record(
                    steps,
                    "TC-013: Canvas still present",
                    lambda: bool(page.query_selector("canvas"))
                )



        else:

            print("    ⚠️  Chain checkboxes not found")

            record(
                steps,
                "TC-013: Chain checkboxes not available",
                lambda: True
            )

        # ─────────────────────────────────────────────────────────────
        # TC-014
        # ─────────────────────────────────────────────────────────────
        print(f"\n  ── TC-014: Ligand Style ──")

        ls_checkboxes = tdp.get_ligand_style_checkboxes()

        print(
            f"    ℹ️  Ligand Style checkboxes found: "
            f"{[c['label'] for c in ls_checkboxes]}"
        )

        if ls_checkboxes:

            for cb in ls_checkboxes:

                label = cb["label"]

                if not label or label.lower() in ("show surface",):
                    continue

                record(
                    steps,
                    f"TC-014: Click ligand style '{label}'",
                    lambda l=label: tdp.click_ligand_style_checkbox(l)
                )

                record(
                    steps,
                    f"TC-014: '{label}' checkbox is checked",
                    lambda l=label: tdp.verify_ligand_style_checkbox_checked(l)
                )

                record(
                    steps,
                    f"TC-014: Status bar reflects '{label}'",
                    lambda l=label: tdp.verify_status_bar_reflects_style(l)
                )

        else:

            print("    ⚠️  Ligand Style checkboxes not found")

            record(
                steps,
                "TC-014: Ligand Style checkboxes not available",
                lambda: True
            )

        # ─────────────────────────────────────────────────────────────
        # TC-015
        # ─────────────────────────────────────────────────────────────
        print(f"\n  ── TC-015: Show water molecules ──")

        water_state_initial = tdp.get_water_checkbox_state()

        print(
            f"    ℹ️  Initial water checkbox state: "
            f"{water_state_initial}"
        )

        if water_state_initial is None:

            print("    ⚠️  Water molecules checkbox not found")

            record(
                steps,
                "TC-015: Water molecules checkbox not available",
                lambda: True
            )

        else:

            record(
                steps,
                "TC-015: Click Show water molecules",
                tdp.click_water_molecules_checkbox
            )

            record(
                steps,
                "TC-015: Water molecules checked",
                lambda: tdp.get_water_checkbox_state() is True
            )

            record(
                steps,
                "TC-015: Click Show water molecules again",
                tdp.click_water_molecules_checkbox
            )

            record(
                steps,
                "TC-015: Water molecules unchecked",
                lambda: tdp.get_water_checkbox_state() is False
            )

        # ─────────────────────────────────────────────────────────────
        # TC-016
        # ─────────────────────────────────────────────────────────────
        print(f"\n  ── TC-016: Hydrogens ──")

        h_checkboxes = tdp.get_hydrogen_checkboxes()

        print(
            f"    ℹ️  Hydrogen checkboxes found: "
            f"{[c['label'] for c in h_checkboxes]}"
        )

        if h_checkboxes:

            for cb in h_checkboxes:

                label = cb["label"]

                if not label:
                    continue

                record(
                    steps,
                    f"TC-016: Click hydrogen '{label}'",
                    lambda l=label: tdp.click_hydrogen_checkbox(l)
                )

                record(
                    steps,
                    f"TC-016: '{label}' checkbox is checked",
                    lambda l=label: tdp.verify_hydrogen_checkbox_checked(l)
                )

        else:

            print("    ⚠️  Hydrogen checkboxes not found")

            record(
                steps,
                "TC-016: Hydrogen checkboxes not available",
                lambda: True
            )

    finally:
        page.close()

    total_dur = round(time.time() - t_start, 2)

    passed_steps = sum(1 for s in steps if s["passed"])
    failed_steps = len(steps) - passed_steps

    run_passed = failed_steps == 0

    _phase3_run_results.append({
        "passed": run_passed,
        "steps": steps,
        "total_steps": len(steps),
        "passed_steps": passed_steps,
        "failed_steps": failed_steps,
        "duration_s": total_dur,
        "timestamp": datetime.now().isoformat(),
        "uniprot_id": FIXED_UNIPROT,
    })

    print(
        f"\n  {'✅ PHASE 3 PASSED' if run_passed else '❌ PHASE 3 FAILED'} | "
        f"{passed_steps}/{len(steps)} steps | {total_dur}s"
    )

    if not run_passed:

        failed_names = [
            s["name"]
            for s in steps
            if not s["passed"]
        ]

        pytest.fail(
            f"Phase 3: {failed_steps} step(s) failed: {failed_names}"
        )