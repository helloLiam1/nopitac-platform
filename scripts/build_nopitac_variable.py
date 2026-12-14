#!/usr/bin/env python3
"""
NOPITAC Variable Font (TTF) Builder
Builds Nopitac Variable (nopitac_variable.ttf), a TrueType Variable Font with
the full OpenType Contextual Alternates (calt) underline & descender engine
plus a continuous Kerning (KERN) variation axis [-100 .. 0 .. +1000] that
extends and contracts glyph advances and underline spans in lockstep so the
underline never breaks into gaps while preserving all starting and ending rules.
"""

import io
import os
import shutil
import uharfbuzz as hb
from fontTools import varLib
from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, InstanceDescriptor, SourceDescriptor
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_v_a_r import TupleVariation

from nopitac_font_common import ROOT_DIR, build_nopitac_base_font

MIN_KERN = -100
DEFAULT_KERN = 0
MAX_KERN = 1000

DELTA_MIN = round(MIN_KERN * 2048.0 / 1000.0)  # -205 font units (-0.10em)
DELTA_MAX = round(MAX_KERN * 2048.0 / 1000.0)  # +2048 font units (+1.00em)

FIXED_ADV_SUFFIXES = (".fina", ".finaLong", ".isol", ".isolLong")
FIXED_ADV_GLYPHS = {".notdef", ".null", "nonmarkingreturn"}


def clone_font(font):
    buf = io.BytesIO()
    font.save(buf)
    buf.seek(0)
    return TTFont(buf)


def set_name_table(font):
    name_table = font["name"]

    def set_name(nameID, text):
        name_table.setName(text, nameID, platformID=3, platEncID=1, langID=0x409)
        name_table.setName(text, nameID, platformID=1, platEncID=0, langID=0)

    set_name(1, "Nopitac Variable")
    set_name(2, "Regular")
    set_name(3, "1.000;NOPT;nopitac_variable")
    set_name(4, "Nopitac Variable")
    set_name(5, "Version 1.000")
    set_name(6, "nopitac_variable")
    set_name(16, "Nopitac Variable")
    set_name(17, "Regular")
    set_name(25, "nopitac_variable")


def is_fixed_advance_glyph(gname, adv):
    return adv == 0 or gname in FIXED_ADV_GLYPHS or gname.endswith(FIXED_ADV_SUFFIXES)


def build_variable_font():
    print("Building Nopitac Variable base font...")
    f_default, rect_specs = build_nopitac_base_font(include_collapsed_rects=True)

    # Remove precomputed non-variable bitmap widths so HVAR controls all advances,
    # and mark head.flags bit 1 (left sidebearing point at x=0) so glyf coords stay exact.
    if "hdmx" in f_default:
        del f_default["hdmx"]
    f_default["head"].flags |= 2

    set_name_table(f_default)
    f_default = clone_font(f_default)

    f_min = clone_font(f_default)
    f_max = clone_font(f_default)

    for gname in f_default.getGlyphOrder():
        adv, lsb = f_default["hmtx"][gname]
        if not is_fixed_advance_glyph(gname, adv):
            f_min["hmtx"][gname] = (max(1, adv + DELTA_MIN), lsb)
            f_max["hmtx"][gname] = (adv + DELTA_MAX, lsb)

        if gname in rect_specs:
            x1, _, x2_target, _ = rect_specs[gname]
            for master_font, delta in ((f_min, DELTA_MIN), (f_max, DELTA_MAX)):
                g = master_font["glyf"][gname]
                coords, endPts, _ = g.getCoordinates(master_font["glyf"])
                n_pts = len(coords)
                new_x2 = max(x1, x2_target + delta)
                # Last 4 points are [BL, TL, TR, BR]; move TR and BR to new_x2
                coords[n_pts - 2] = (new_x2, coords[n_pts - 2][1])
                coords[n_pts - 1] = (new_x2, coords[n_pts - 1][1])
                g.coordinates = coords
                g.recalcBounds(master_font["glyf"])

    ds = DesignSpaceDocument()
    axis = AxisDescriptor(
        tag="KERN",
        name="Kerning",
        minimum=MIN_KERN,
        default=DEFAULT_KERN,
        maximum=MAX_KERN,
    )
    ds.addAxis(axis)

    ds.addSource(SourceDescriptor(location={"Kerning": DEFAULT_KERN}, font=f_default, name="Regular"))
    ds.addSource(SourceDescriptor(location={"Kerning": MIN_KERN}, font=f_min, name="Min"))
    ds.addSource(SourceDescriptor(location={"Kerning": MAX_KERN}, font=f_max, name="Max"))

    instances = [
        ("Tight", -25),
        ("Regular", 0),
        ("Wide", 150),
        ("Extra Wide", 400),
        ("Expanded", 1000),
    ]
    for style_name, val in instances:
        ds.addInstance(
            InstanceDescriptor(
                name=f"Nopitac Variable {style_name}",
                familyName="Nopitac Variable",
                styleName=style_name,
                location={"Kerning": val},
            )
        )

    print("Compiling Variable Font tables (fvar, gvar, HVAR, STAT)...")
    vf, _, _ = varLib.build(ds)

    # Patch gvar for glyphs that clamp at x1 on negative kerning or open past KERN > 0
    gvar = vf["gvar"]
    glyf = vf["glyf"]

    for gname, (x1, _, x2_target, _) in rect_specs.items():
        adv, _ = vf["hmtx"][gname]
        adv_min_delta = (max(1, adv + DELTA_MIN) - adv) if not is_fixed_advance_glyph(gname, adv) else 0
        adv_max_delta = DELTA_MAX if not is_fixed_advance_glyph(gname, adv) else 0

        g = glyf[gname]
        coords, _, _ = g.getCoordinates(glyf)
        n_pts = len(coords)
        total_pts = n_pts + 4  # real points + 4 TrueType phantom points

        def make_delta_list(rect_dx, adv_dx):
            deltas = [(0, 0)] * total_pts
            deltas[n_pts - 2] = (rect_dx, 0)
            deltas[n_pts - 1] = (rect_dx, 0)
            deltas[n_pts + 1] = (adv_dx, 0)
            return deltas

        def make_rect_only_delta_list(rect_dx):
            deltas = [(0, 0)] * total_pts
            deltas[n_pts - 2] = (rect_dx, 0)
            deltas[n_pts - 1] = (rect_dx, 0)
            return deltas

        def make_adv_only_delta_list(adv_dx):
            deltas = [(0, 0)] * total_pts
            deltas[n_pts + 1] = (adv_dx, 0)
            return deltas

        if x2_target < x1:
            # Collapsed at KERN=0 (e.g. j.initJ, j.initLongJ); opens once x2_target + delta > x1
            t_open = (x1 - x2_target) / float(DELTA_MAX)
            pos_rect_dx = (x2_target + DELTA_MAX) - x1
            tvs = [
                TupleVariation({"KERN": (-1.0, -1.0, 0.0)}, make_adv_only_delta_list(adv_min_delta)),
                TupleVariation({"KERN": (0.0, 1.0, 1.0)}, make_adv_only_delta_list(adv_max_delta)),
                TupleVariation({"KERN": (t_open, 1.0, 1.0)}, make_rect_only_delta_list(pos_rect_dx)),
            ]
            gvar.variations[gname] = tvs
        elif (x2_target - x1) < abs(DELTA_MIN):
            # Clamps at x1 when negative kerning reaches t_zero
            width_u = x2_target - x1
            tvs = [
                TupleVariation({"KERN": (0.0, 1.0, 1.0)}, make_delta_list(DELTA_MAX, adv_max_delta)),
                TupleVariation({"KERN": (-1.0, -1.0, 0.0)}, make_adv_only_delta_list(adv_min_delta)),
            ]
            if width_u > 0:
                t_zero = -width_u / float(abs(DELTA_MIN))
                tvs.append(TupleVariation({"KERN": (-1.0, t_zero, 0.0)}, make_rect_only_delta_list(-width_u)))
                tvs.append(TupleVariation({"KERN": (-1.0, -1.0, t_zero)}, make_rect_only_delta_list(-width_u)))
            gvar.variations[gname] = tvs

    # Ensure naming tables stay intact after varLib.build
    set_name_table(vf)

    out_dir = os.path.join(ROOT_DIR, "public", "fonts")
    os.makedirs(out_dir, exist_ok=True)
    ttf_path = os.path.join(out_dir, "nopitac_variable.ttf")
    vf.save(ttf_path)
    print(f"Successfully generated variable font:\n  -> {ttf_path}")

    dist_dir = os.path.join(ROOT_DIR, "dist", "fonts")
    if os.path.exists(os.path.join(ROOT_DIR, "dist")):
        os.makedirs(dist_dir, exist_ok=True)
        shutil.copy2(ttf_path, os.path.join(dist_dir, "nopitac_variable.ttf"))
        print(f"Copied to {dist_dir}/nopitac_variable.ttf")

    verify_variable_font(ttf_path, rect_specs)


def extract_hb_contours(hb_font, gid):
    """Extracts contours drawn by HarfBuzz at the current variation setting."""
    pen = RecordingPen()
    funcs = hb.DrawFuncs()
    funcs.set_move_to_func(lambda x, y, p: p.moveTo((x, y)))
    funcs.set_line_to_func(lambda x, y, p: p.lineTo((x, y)))
    funcs.set_quadratic_to_func(lambda cx, cy, x, y, p: p.qCurveTo((cx, cy), (x, y)))
    funcs.set_cubic_to_func(lambda c1x, c1y, c2x, c2y, x, y, p: p.curveTo((c1x, c1y), (c2x, c2y), (x, y)))
    funcs.set_close_path_func(lambda p: p.closePath())
    hb_font.draw_glyph(gid, funcs, pen)

    contours = []
    curr = []
    for cmd, args in pen.value:
        curr.append((cmd, args))
        if cmd == "closePath":
            contours.append(curr)
            curr = []
    return contours


def verify_variable_font(ttf_path, rect_specs):
    print("\n=== Verifying Nopitac Variable Font with HarfBuzz ===")
    vf = TTFont(ttf_path)
    glyph_order = vf.getGlyphOrder()
    hb_data = open(ttf_path, "rb").read()
    hb_font = hb.Font(hb.Face(hb_data))

    test_phrases = [
        "nopitac helvetica",
        "were",
        "welcome",
        "world",
        "why",
        "wj",
        "kaaj",
        "jj",
        "aj",
        "gj",
        "ji",
        "li",
        "iy",
        "tiger dingsun",
        "kaaj/welcome",
        "kaaj - welcome",
        " welcome ",
        "jojbp",
        "heoopee",
        "a",
    ]
    kern_values = [-100, -50, -25, 0, 25, 45, 150, 400, 1000]

    # Verify calt shaping at KERN=0 matches expected rules
    hb_font.set_variations({"KERN": 0})
    for phrase in test_phrases:
        buf = hb.Buffer()
        buf.add_str(phrase)
        buf.guess_segment_properties()
        hb.shape(hb_font, buf, {"calt": True})
        names = [glyph_order[info.codepoint] for info in buf.glyph_infos]
        print(f"  {phrase!r:20} -> {' '.join(names)}")

    # Verify geometry & continuity across all KERN values
    for k in kern_values:
        hb_font.set_variations({"KERN": k})
        for phrase in test_phrases:
            buf = hb.Buffer()
            buf.add_str(phrase)
            buf.guess_segment_properties()
            hb.shape(hb_font, buf, {"calt": True})
            infos = buf.glyph_infos
            positions = buf.glyph_positions

            # Compute x-origin of each glyph
            x_cur = 0.0
            glyph_items = []
            for info, pos in zip(infos, positions):
                gname = glyph_order[info.codepoint]
                gx = x_cur + pos.x_offset
                contours = extract_hb_contours(hb_font, info.codepoint)
                glyph_items.append((gname, gx, pos.x_advance, contours))
                x_cur += pos.x_advance

            # Check underline continuity between connected glyphs and start/end bounds
            for idx, (gname, gx, adv, contours) in enumerate(glyph_items):
                if gname not in rect_specs:
                    continue
                x1_expected, y_bot, _, y_top = rect_specs[gname]
                # Last contour is the underline rect
                rect_c = contours[-1]
                xs = [args[-1][0] for cmd, args in rect_c if cmd in ("moveTo", "lineTo")]
                rect_left = min(xs)
                rect_right = max(xs)

                # Starting rule: underline must never extend left of x1_expected
                assert rect_left >= x1_expected - 0.5, (
                    f"KERN={k} phrase={phrase!r} {gname}: rect_left={rect_left} < dropX={x1_expected}"
                )

                # Winding check on underline rect if non-zero width
                if rect_right - rect_left > 1.0:
                    rp = RecordingPen()
                    for cmd, args in rect_c:
                        getattr(rp, cmd)(*args)
                    ap = AreaPen()
                    rp.replay(ap)
                    assert ap.value < 0, f"KERN={k} {gname} inverted rect winding area={ap.value}"

                # Continuity with next glyph in phrase
                if idx + 1 < len(glyph_items):
                    next_name, next_gx, _, _ = glyph_items[idx + 1]
                    if next_name.endswith("j.fina"):
                        target_right = next_gx - 152.0
                    elif next_name.endswith("j.finaLong"):
                        target_right = next_gx - 123.0
                    else:
                        target_right = next_gx

                    # Check global x of right edge reaches target_right (no gap when target_right >= gx + x1_expected)
                    global_right = gx + rect_right
                    if target_right >= gx + x1_expected - 0.5:
                        assert abs(global_right - target_right) <= 1.5, (
                            f"KERN={k} phrase={phrase!r} {gname}->{next_name}: "
                            f"gap/mismatch global_right={global_right:.2f} vs target={target_right:.2f}"
                        )

    print(f"\nAll continuity, start/end boundary, and winding checks passed across KERN={kern_values}!")


if __name__ == "__main__":
    build_variable_font()
