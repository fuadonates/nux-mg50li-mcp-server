from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .bridge import AccessibilityBridge
from .driver import NuxAudioDriver
from .models import ToneSpec
from .planner import plan_tone

# Slots the live tests may touch (Fuad's test slot).
LIVE_TEST_SLOTS = {"89C"}
PEDAL_TOOL_COMMANDS = {
    "list-models",
    "preview-preset",
    "set-params",
    "rename",
    "copy",
    "set-model",
    "backup-all",
    "diff-backups",
    "set-exp",
    "set-ctrl",
    "active-preset",
    "select-preset",
    "live-scene",
    "live-param",
    "live-block",
    "clear",
    "move",
    "swap",
    "arrange-setlist",
    "list-user-irs",
    "load-user-ir",
    "set-global",
    "list-backups",
    "restore-slot",
    "backup-compare",
}


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="nux-mg50", description="NUX MG-50Li control and diagnostics (macOS/Windows)"
    )
    subs = result.add_subparsers(dest="command", required=True)
    subs.add_parser("ports", help="list MIDI ports (Windows/any OS, sends nothing)")
    auto = subs.add_parser(
        "auto-backup",
        help="full backup (read only) plus a cambios_*.md report of what changed",
    )
    auto.add_argument(
        "--watch", action="store_true", help="keep running: back up each time the pedal connects"
    )
    auto.add_argument("--interval", type=float, default=15.0, help="seconds between port checks")
    subs.add_parser(
        "list-user-amps",
        help="read the names of the 30 user amps over MIDI (read-only)",
    )
    subs.add_parser(
        "firmware-prep",
        help="before a firmware update: full backup (read only), user IR and amp names, checklist",
    )
    fwc = subs.add_parser(
        "firmware-check",
        help="after a firmware update: new full backup compared with the pre-update one",
    )
    fwc.add_argument("--from", dest="prep", type=Path, help="firmware/antes_* folder (newest)")
    listen = subs.add_parser("listen", help="passively record what the MG-50Li sends")
    listen.add_argument("--seconds", type=float, default=10.0)
    listen.add_argument("--port")
    readp = subs.add_parser(
        "read-preset", help="read one preset from the pedal over MIDI (read-only)"
    )
    readp.add_argument("slot", help="slot like 89C")
    readp.add_argument("--compare", type=Path, help="backup to byte-compare against")
    live = subs.add_parser(
        "live-cc-test",
        help="test slot only: change GAIN live by CC, verify in the edit buffer, restore",
    )
    live.add_argument("slot", help="only 89C is allowed")
    live.add_argument("--value", type=int, required=True, help="GAIN value 0..100")
    slotw = subs.add_parser(
        "slot-write-test",
        help="test slot only: save GAIN of scene 1 by SysEx, verify, restore the original",
    )
    slotw.add_argument("slot", help="only 89C is allowed")
    slotw.add_argument("--value", type=int, required=True, help="GAIN value 0..100")
    slotw.add_argument(
        "--backup", type=Path, required=True, help="new JSON file for the original preset"
    )
    wp = subs.add_parser(
        "write-preset",
        help="build a preset from a JSON spec and write it to an EMPTY slot (or --dry-run)",
    )
    wp.add_argument("spec", type=Path, help="preset spec JSON (see preset_builder.py)")
    wp.add_argument("--reference", type=Path, required=True, help=".mg50AllPreset backup")
    wp.add_argument("--template", default="90B", help="preset whose CTRL/EXP area is copied")
    wp.add_argument("--backup", type=Path, help="new JSON file for what the slot held")
    wp.add_argument("--dry-run", action="store_true", help="only build and decode, send nothing")
    sb = subs.add_parser(
        "set-block", help="turn one block on/off in all 3 scenes of a stored preset"
    )
    sb.add_argument("slot", help="slot like 90A")
    sb.add_argument("block", help="NG, CMP, EFX, AMP, IR, EQ, DLY, RVB, S/R, WAH, MOD or PL")
    sb.add_argument("state", choices=["on", "off"])
    sb.add_argument("--expect-name", required=True, help="preset name the slot must hold")
    sb.add_argument("--backup", type=Path, required=True, help="new JSON file for the original")
    restore = subs.add_parser(
        "slot-restore",
        help="write back a backup JSON made by slot-write-test, write-preset or set-block",
    )
    restore.add_argument("slot", help="must match the slot stored in the backup")
    restore.add_argument("--from", dest="source", type=Path, required=True)
    rall = subs.add_parser(
        "restore-all",
        help="restore all used presets of a full backup JSON (plan first; --apply writes)",
    )
    rall.add_argument(
        "--from",
        dest="backup_file",
        required=True,
        help="file name in NUX_BACKUP_DIR (see nux-mg50 list-backups or nux_pedal_list_backups)",
    )
    rall.add_argument("--slots", nargs="+", help="only these slots (e.g. 91C 92A)")
    rall.add_argument("--first", default="01A", help="first slot of the range (default 01A)")
    rall.add_argument("--last", default="99C", help="last slot of the range (default 99C)")
    rall.add_argument(
        "--apply", action="store_true", help="write the differing slots (default: plan only)"
    )
    decode = subs.add_parser(
        "decode-capture", help="presets read/written in a USBPcap capture (MG-50Li protocol)"
    )
    decode.add_argument("file", type=Path)
    decode.add_argument("--device", type=int)
    analyze = subs.add_parser("analyze-capture", help="decode a USBPcap .pcapng capture")
    analyze.add_argument("file", type=Path)
    analyze.add_argument("--device", type=int)
    analyze.add_argument("--limit", type=int, default=500)
    inspect = subs.add_parser("inspect-file", help="inspect a .mg50AllPreset export")
    inspect.add_argument("file", type=Path)
    presets = subs.add_parser("list-presets", help="list presets in a .mg50AllPreset backup")
    presets.add_argument("file", type=Path)
    presets.add_argument("--all", action="store_true", help="include empty slots")
    show = subs.add_parser("show-preset", help="dump one preset block (slot like 01A)")
    show.add_argument("file", type=Path)
    show.add_argument("slot")
    diff = subs.add_parser("diff-presets", help="byte diff between two preset blocks")
    diff.add_argument("file", type=Path)
    diff.add_argument("a")
    diff.add_argument("b")
    diff.add_argument("--other", type=Path, help="take slot b from another backup")
    steps = subs.add_parser("diff-steps", help="diff one slot across backups, in the order given")
    steps.add_argument("files", type=Path, nargs="+")
    steps.add_argument("--slot", required=True, help="slot like 89C")
    export = subs.add_parser("export-presets", help="export a backup to JSON files")
    export.add_argument("file", type=Path)
    export.add_argument("out_dir", type=Path)
    export.add_argument("--all", action="store_true", help="include empty slots")
    sl = subs.add_parser(
        "setlist", help="setlist by song: preset and scene per part, plus a printable sheet"
    )
    sl.add_argument("file", type=Path, help="setlist JSON (see examples/setlist-ejemplo.json)")
    sl.add_argument("--source", choices=["auto", "backup", "specs"], default="auto")
    sl.add_argument("--sheet", action="store_true", help="write setlist.html/.md to a new folder")
    sl.add_argument("--out", type=Path, help="folder for --sheet (default NUX_BACKUP_DIR/setlists)")
    rp = subs.add_parser(
        "reaper-project",
        help="REAPER project from a setlist: tracks, tempo per song, preset/scene markers",
    )
    rp.add_argument("file", type=Path, help="setlist JSON (same as nux-mg50 setlist)")
    rp.add_argument(
        "--out", type=Path, help="parent folder (default NUX_REAPER_DIR or Music/REAPER)"
    )
    rp.add_argument("--template", type=Path, help=".RPP to start from (default: saved template)")
    lib = subs.add_parser(
        "library", help="preset library: one readable .md per preset plus HISTORIAL.md"
    )
    lib.add_argument("--first", default="01A")
    lib.add_argument("--last", default="99C")
    lib.add_argument("--backup-file", help="one backup file in NUX_BACKUP_DIR (default: newest)")
    lib.add_argument("--out", type=Path, help="library folder (default presets/biblioteca)")
    drift = subs.add_parser(
        "spec-drift", help="compare presets/specs with the newest full backups (reads files)"
    )
    drift.add_argument("slots", nargs="*", help="slots like 95B (default: every spec)")
    sync = subs.add_parser(
        "spec-sync",
        help="apply tuned level/gate values to presets/specs JSON (files only; dry-run first)",
    )
    sync.add_argument("slots", nargs="*", help="slots like 95B (default: every spec)")
    sync.add_argument(
        "--apply", action="store_true", help="rewrite the spec files (default: plan only)"
    )
    sync.add_argument(
        "--include-distinct",
        action="store_true",
        help="also update specs whose drift has other differences ('distinto')",
    )
    sync.add_argument(
        "--include-duplicates",
        action="store_true",
        help="also update duplicate specs for the same slot",
    )
    find = subs.add_parser(
        "find", help="search stored presets in the backups by text, block, model, IR or scene"
    )
    find.add_argument(
        "query", nargs="?", help="text: slot, name, block, model, CTRL/EXP (substring)"
    )
    find.add_argument(
        "--block", help="NG, CMP, EFX, AMP, IR, EQ, DLY, RVB, S/R, WAH, MOD, PL, DIV or MIX"
    )
    find.add_argument("--model", help="model substring, e.g. Muff, Tape Echo, U61")
    find.add_argument("--state", choices=["on", "off"], help="only blocks that are on/off")
    find.add_argument("--scene", type=int, help="only this scene (1, 2 or 3)")
    find.add_argument("--slots", nargs="+", help="only these slots or ranges like 83A-99C")
    find.add_argument("--backup-file", help="one backup file in NUX_BACKUP_DIR (default: newest)")
    find.add_argument("--limit", type=int, default=50, help="max presets to return (default 50)")
    health = subs.add_parser(
        "health", help="audit stored presets from the backups (reads files; no pedal)"
    )
    health.add_argument("--first", default="01A")
    health.add_argument("--last", default="99C")
    health.add_argument("--backup-file", help="one backup file in NUX_BACKUP_DIR (default: newest)")
    health.add_argument("--json", action="store_true", help="print the JSON instead of Markdown")
    audit = subs.add_parser(
        "audit-catalog",
        help="audit catalog models and knob counts against the stored presets in backups "
        "(reads files; no pedal)",
    )
    audit.add_argument("--first", default="01A")
    audit.add_argument("--last", default="99C")
    audit.add_argument("--backup-file", help="one backup file in NUX_BACKUP_DIR (default: newest)")
    audit.add_argument("--limit", type=int, default=100, help="max findings to list (default 100)")
    audit.add_argument("--json", action="store_true", help="print the JSON instead of Markdown")
    tone = subs.add_parser(
        "tone-compare",
        help="compare a preset's tone with a reference WAV (REAMP or a recorded WAV)",
    )
    tone.add_argument(
        "reference", type=Path, help="reference recording (WAV, 16/24/32-bit PCM or float)"
    )
    tone.add_argument("--slot", help="stored preset to hear through REAMP (e.g. 89C)")
    tone.add_argument("--scene", type=int, default=1, help="scene 1, 2 or 3 (default 1)")
    tone.add_argument("--recorded-file", type=Path, help="WAV of the preset instead of REAMP")
    tone.add_argument("--reference-start", type=float, help="seconds into the reference")
    tone.add_argument("--reference-seconds", type=float, help="length of the reference part")
    tone.add_argument("--di-file", type=Path, help="dry guitar WAV (48 kHz) for REAMP")
    tone.add_argument("--device", help="audio device name (default: NUX MG-50Li)")
    rank = subs.add_parser(
        "tone-rank",
        help="rank audition clips by how close they are to a reference recording (reads files)",
    )
    rank.add_argument("reference", type=Path, help="reference recording (WAV)")
    rank.add_argument("--slots", nargs="+", help="only clips of these slots (e.g. 95B 96A)")
    rank.add_argument("--scenes", nargs="+", type=int, help="only these scenes (1, 2, 3)")
    rank.add_argument("--top", type=int, default=5, help="how many matches to return")
    rank.add_argument(
        "--folder", type=Path, help="audition folder (default NUX_BACKUP_DIR/audicion)"
    )
    rank.add_argument("--reference-start", type=float, help="seconds into the reference")
    rank.add_argument("--reference-seconds", type=float, help="length of the reference part")
    level = subs.add_parser(
        "level",
        help="level slots one by one through REAMP, with a LUFS history report",
    )
    level.add_argument("slots", nargs="+", help="slots like 91C, or an inclusive range 89C-91A")
    level.add_argument("--target", type=float, default=-20.0, help="target LUFS (default -20)")
    level.add_argument(
        "--targets",
        help="per-slot/scene LUFS targets as JSON or a JSON file, e.g. "
        '\'{"91C": {"1": -20, "2": -21, "3": -18}, "92A": -21}\'',
    )
    level.add_argument("--tolerance", type=float, default=1.0, help="± LUFS (default 1)")
    level.add_argument("--scenes", nargs="+", type=int, help="scenes 1, 2 or 3 (default all)")
    level.add_argument("--di-file", type=Path, help="dry guitar WAV (48 kHz)")
    level.add_argument("--device", help="audio device name")
    level.add_argument(
        "--apply", action="store_true", help="save the proposals (backup and verify per slot)"
    )
    level.add_argument("--out", type=Path, help="report folder (default NUX_BACKUP_DIR/nivelacion)")
    subs.add_parser(
        "backup-report",
        help="rebuild reporte_respaldos.html/.md: backups and writes day by day",
    )
    subs.add_parser("doctor", help="check NUX Audio and Accessibility permission")
    subs.add_parser("request-access", help="open the macOS Accessibility permission prompt")
    subs.add_parser("snapshot", help="dump visible NUX Audio semantics as JSON")
    monitor = subs.add_parser("midi-monitor", help="capture read-only MG-50Li CoreMIDI input")
    monitor.add_argument("--seconds", type=float, default=5.0)
    apply = subs.add_parser("apply", help="apply a ToneSpec JSON file")
    apply.add_argument("file", type=Path)
    apply.add_argument("--dry-run", action="store_true")
    validate = subs.add_parser("validate", help="validate and plan a ToneSpec JSON file")
    validate.add_argument("file", type=Path)
    lm = subs.add_parser("list-models", help="models and control names for a preset spec")
    lm.add_argument(
        "block",
        nargs="?",
        help="NG, CMP, EFX, AMP, IR, EQ, DLY, RVB, S/R, WAH, MOD, PL, DIV or MIX",
    )
    pp = subs.add_parser(
        "preview-preset", help="build and show a preset spec without touching the pedal"
    )
    pp.add_argument("spec", type=Path, help="preset spec JSON")
    sp = subs.add_parser("set-params", help="change control values in a stored preset")
    sp.add_argument("slot", help="slot like 90A")
    sp.add_argument("--expect-name", required=True, help="preset name the slot must hold")
    sp.add_argument("--changes", type=Path, help="JSON list of changes (same as the MCP tool)")
    sp.add_argument(
        "--set",
        dest="set_values",
        action="append",
        nargs=3,
        metavar=("BLOCK", "PARAM", "VALUE"),
        help="change one control; repeat for more (e.g. --set DLY f.back 30)",
    )
    sp.add_argument(
        "--scenes", nargs="+", type=int, help="scenes 1 2 3 for --set (default: all three)"
    )
    rn = subs.add_parser("rename", help="rename a stored preset")
    rn.add_argument("slot", help="slot like 90A")
    rn.add_argument("new_name", help="new name (max 16 plain ASCII characters)")
    rn.add_argument("--expect-name", required=True, help="preset name the slot must hold")
    cp = subs.add_parser("copy", help="copy a stored preset into an EMPTY slot")
    cp.add_argument("source", help="slot to copy from")
    cp.add_argument("target", help="EMPTY slot to copy into")
    cp.add_argument("--name", dest="new_name", help="new name for the copy")
    sm = subs.add_parser("set-model", help="change the model of one block of a stored preset")
    sm.add_argument("slot", help="slot like 90A")
    sm.add_argument("block", help="NG, CMP, EFX, AMP, IR, EQ, DLY, RVB, WAH, MOD, PL, DIV or MIX")
    sm.add_argument("model", help="new model name")
    sm.add_argument("--expect-name", required=True, help="preset name the slot must hold")
    sm.add_argument(
        "--param",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="control value for the new model; repeat for more",
    )
    sm.add_argument("--scenes", nargs="+", type=int, help="scenes 1 2 3 (default: all three)")
    ba = subs.add_parser(
        "backup-all", help="read slots first..last and save one dated full backup JSON"
    )
    ba.add_argument("--first", default="01A", help="first slot (default 01A)")
    ba.add_argument("--last", default="99C", help="last slot (default 99C)")
    db = subs.add_parser("diff-backups", help="compare two backup files in NUX_BACKUP_DIR")
    db.add_argument("file_a", help="backup file name")
    db.add_argument("file_b", help="backup file name")
    se = subs.add_parser(
        "set-exp", help="assign the EXP pedal of a stored preset to a block control"
    )
    se.add_argument("slot", help="slot like 90A")
    se.add_argument("block", help="block in the chain (e.g. DLY, AMP, RVB)")
    se.add_argument("control", help="control name as read-preset shows it (e.g. f.back)")
    se.add_argument("--expect-name", required=True, help="preset name the slot must hold")
    sc = subs.add_parser("set-ctrl", help="set what CTRL does in a stored preset")
    sc.add_argument("slot", help="slot like 90A")
    sc.add_argument("target", help="TAP, SCENE, NONE or a block of the chain")
    sc.add_argument(
        "--which",
        choices=["footswitch", "external1", "external2"],
        default="footswitch",
        help="which switch (default footswitch)",
    )
    sc.add_argument("--expect-name", required=True, help="preset name the slot must hold")
    subs.add_parser("active-preset", help="which stored preset the pedal is playing (reads only)")
    sel = subs.add_parser("select-preset", help="switch the pedal to a stored preset (live only)")
    sel.add_argument("slot", help="slot like 90A")
    ls = subs.add_parser(
        "live-scene", help="switch the playing preset to scene 1, 2 or 3 (not saved)"
    )
    ls.add_argument("scene", type=int, help="scene 1, 2 or 3")
    lp = subs.add_parser(
        "live-param", help="change one control of the playing preset live (not saved)"
    )
    lp.add_argument("block", help="block name (e.g. DLY, AMP)")
    lp.add_argument("control", help="control name (e.g. f.back, gain)")
    lp.add_argument("value", type=int, help="raw value 0..100")
    lb = subs.add_parser(
        "live-block", help="turn a block of the playing preset on/off live (not saved)"
    )
    lb.add_argument("block", help="block name (e.g. EFX, DLY)")
    lb.add_argument("state", choices=["on", "off"])
    cl = subs.add_parser(
        "clear", help="empty a slot (USER'S EMPTY); backs up the preset first and verifies"
    )
    cl.add_argument("slot", help="slot like 90A")
    cl.add_argument("--expect-name", required=True, help="preset name the slot must hold")
    mv = subs.add_parser(
        "move", help="move a stored preset into an EMPTY slot and empty its old slot"
    )
    mv.add_argument("source", help="slot to move from")
    mv.add_argument("target", help="EMPTY slot to move into")
    mv.add_argument("--expect-name", required=True, help="preset name the source must hold")
    sw = subs.add_parser("swap", help="swap the presets of two slots")
    sw.add_argument("slot_a", help="first slot")
    sw.add_argument("slot_b", help="second slot")
    sw.add_argument("--expect-a", required=True, help="name the first slot must hold")
    sw.add_argument("--expect-b", required=True, help="name the second slot must hold")
    ar = subs.add_parser(
        "arrange-setlist",
        help="put presets in consecutive slots from --start (plan first; --apply writes)",
    )
    ar.add_argument(
        "file", type=Path, help="JSON list of {slot, name} in song order (or {presets: [...]})"
    )
    ar.add_argument("--start", required=True, help="first destination slot (e.g. 85A)")
    ar.add_argument("--apply", action="store_true", help="write the plan (default: plan only)")
    subs.add_parser("list-user-irs", help="list the user IR slots U61..U120 (read-only)")
    ii = subs.add_parser(
        "ir-info",
        help="inspect WAVs or folders for user IR loading without opening MIDI "
        "(rate, channels, samples used, ms, peak)",
    )
    ii.add_argument("wav", type=Path, nargs="+", help="WAV files or folders on this PC")
    ii.add_argument(
        "--recursive",
        action="store_true",
        help="with a folder, also inspect WAVs in its subfolders",
    )
    ni = subs.add_parser(
        "nam-info",
        help="inspect .nam captures or folders for MG-50Li A2-Lite compatibility "
        "without opening MIDI",
    )
    ni.add_argument("nam", type=Path, nargs="+", help=".nam files or folders on this PC")
    ni.add_argument(
        "--recursive",
        action="store_true",
        help="with a folder, also inspect .nam files in its subfolders",
    )
    lr = subs.add_parser("load-user-ir", help="load a 48 kHz WAV into user IR slot U61..U120")
    lr.add_argument("wav", type=Path, help="48 kHz WAV on this PC")
    lr.add_argument("slot", help="user IR slot like U62")
    lr.add_argument("name", help="IR name (max 16 printable ASCII characters)")
    lr.add_argument("--expect-name", help="current name, required to replace an occupied slot")
    sg = subs.add_parser(
        "set-global", help="change a global setting by CC (check the pedal screen)"
    )
    sg.add_argument(
        "setting",
        help="phones_volume, output_volume, xlr_volume, loop_volume, "
        "input_trim, lcd_brightness, footswitch_brightness, or fixed commands "
        "tuner, bluetooth, comp1_on (no value), or mute_phones, mute_output, mute_xlr "
        "(1 mute, 0 unmute, no value toggles)",
    )
    sg.add_argument(
        "value", nargs="?", type=int, help="value; omit for tuner, bluetooth and comp1_on"
    )
    lbk = subs.add_parser(
        "list-backups", help="list backups saved by the write tools (newest first)"
    )
    lbk.add_argument("slot", nargs="?", help="only backups of this slot")
    rs = subs.add_parser(
        "restore-slot", help="write a backup from NUX_BACKUP_DIR back into its slot"
    )
    rs.add_argument("slot", help="slot like 90A")
    rs.add_argument("--from", dest="backup_file", required=True, help="backup file name")
    subs.add_parser(
        "backup-compare", help="full backup of 01A..99C plus what changed since the previous one"
    )
    return result


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    if args.command == "diff-steps" and len(args.files) < 2:
        cli.error("diff-steps needs at least two backup files, in order")
    if args.command == "setlist":
        from .midi import setlist

        data = json.loads(args.file.read_text(encoding="utf-8"))
        if args.sheet:
            json.dump(
                setlist.write_sheet(data, args.source, args.out), sys.stdout, ensure_ascii=False
            )
            print()
        else:
            sys.stdout.write(setlist.render_markdown(setlist.build_plan(data, args.source)))
        return 0
    if args.command == "find":
        from .midi.find import find_presets

        output = find_presets(
            args.query,
            args.block,
            args.model,
            None if args.state is None else args.state == "on",
            args.scene,
            args.slots,
            args.backup_file,
            args.limit,
        )
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    if args.command in ("ir-info", "nam-info"):
        from .midi.file_info import inspect_files

        if args.command == "ir-info":
            output = inspect_files("ir", args.wav, args.recursive)
        else:
            output = inspect_files("nam", args.nam, args.recursive)
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0 if output.get("ok", True) else 1
    if args.command == "level":
        from .midi.leveling import run_leveling

        output = run_leveling(
            args.slots,
            args.target,
            args.tolerance,
            args.scenes,
            str(args.di_file) if args.di_file else None,
            args.device,
            args.apply,
            str(args.out) if args.out else None,
            targets=args.targets,
        )
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    if args.command == "restore-all":
        from .midi.restore_all import restore_all

        output = restore_all(
            args.backup_file,
            args.slots,
            args.first,
            args.last,
            dry_run=not args.apply,
        )
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    if args.command == "health":
        from .midi import health

        result = health.health_report(args.first, args.last, args.backup_file)
        if args.json:
            json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
            print()
        else:
            sys.stdout.write(health.report_markdown(result))
        return 0
    if args.command == "audit-catalog":
        from .midi import catalog_audit

        result = catalog_audit.audit_catalog(args.first, args.last, args.backup_file, args.limit)
        if args.json:
            json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
            print()
        else:
            sys.stdout.write(catalog_audit.report_markdown(result))
        return 0
    if args.command == "tone-rank":
        from .midi.tone import rank_tone

        output = rank_tone(
            str(args.reference),
            args.slots,
            args.scenes,
            args.top,
            args.reference_start,
            args.reference_seconds,
            str(args.folder) if args.folder else None,
        )
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    if args.command == "tone-compare":
        from .midi.tone import compare_tone

        output = compare_tone(
            str(args.reference),
            args.slot,
            args.scene,
            str(args.recorded_file) if args.recorded_file else None,
            args.reference_start,
            args.reference_seconds,
            str(args.di_file) if args.di_file else None,
            args.device,
        )
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    if args.command in {"reaper-project", "library", "backup-report", "spec-drift", "spec-sync"}:
        if args.command == "reaper-project":
            from .midi.reaper_project import write_project

            data = json.loads(args.file.read_text(encoding="utf-8"))
            output = write_project(data, args.out, args.template)
        elif args.command == "library":
            from .midi.library import write_library

            output = write_library(args.first, args.last, args.backup_file, args.out)
        elif args.command == "spec-drift":
            from .midi.drift import spec_drift

            output = spec_drift(args.slots or None)
        elif args.command == "spec-sync":
            from .midi.drift import spec_sync

            output = spec_sync(
                args.slots or None,
                apply=args.apply,
                include_distinct=args.include_distinct,
                include_duplicates=args.include_duplicates,
            )
        else:
            from .midi.backup_report import write_report

            output = write_report()
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    if args.command in {
        "ports",
        "auto-backup",
        "firmware-prep",
        "firmware-check",
        "list-user-amps",
        "listen",
        "analyze-capture",
        "decode-capture",
        "read-preset",
        "live-cc-test",
        "slot-write-test",
        "slot-restore",
        "write-preset",
        "set-block",
        "inspect-file",
        "list-presets",
        "show-preset",
        "diff-presets",
        "export-presets",
        "diff-steps",
    }:
        output = _midi_command(args)
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    if args.command in PEDAL_TOOL_COMMANDS:
        output = _pedal_command(args)
        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0
    bridge = AccessibilityBridge()
    driver = NuxAudioDriver(bridge)
    if sys.platform != "darwin" and args.command in {"doctor", "apply"}:
        from .midi.driver import MidiDriver

        driver = MidiDriver()  # type: ignore[assignment]
    if args.command == "doctor":
        output = driver.status()
    elif args.command == "request-access":
        output = bridge.request_access()
    elif args.command == "snapshot":
        output = driver.snapshot()
    elif args.command == "midi-monitor":
        output = bridge.run("midi-monitor", args.seconds)
    else:
        spec = ToneSpec.model_validate_json(args.file.read_text(encoding="utf-8"))
        plan = plan_tone(spec)
        output = (
            plan.model_dump()
            if args.command == "validate"
            else driver.apply(plan, dry_run=args.dry_run)
        )
    json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0


def _midi_command(args: argparse.Namespace) -> object:
    from .midi import ports
    from .midi.capture import analyze_capture
    from .midi.nux_sysex import describe_sysex
    from .midi.preset_file import inspect_file

    if args.command == "auto-backup":
        from .midi import auto_backup
        from .midi.pedal_tools import backup_dir

        if not args.watch:
            return auto_backup.run_once()
        log = auto_backup.log_to(backup_dir() / "auto_respaldo.log")
        log("vigilando la pedalera")
        auto_backup.watch(interval=max(args.interval, 5.0), log=log)
        return {"stopped": True}
    if args.command == "firmware-prep":
        from .midi import firmware_prep

        return firmware_prep.prepare()
    if args.command == "list-user-amps":
        from .midi.pedal_tools import list_user_amps

        if ports.nux_audio_running():
            raise SystemExit("Close NUX Audio first: it holds the MIDI ports.")
        return list_user_amps()
    if args.command == "firmware-check":
        from .midi import firmware_prep

        return firmware_prep.check(args.prep)
    if args.command == "ports":
        return ports.list_ports()
    if args.command == "listen":
        return [
            {"t": round(m.timestamp, 3), "kind": m.kind, "hex": m.hex()}
            | ({"sysex": describe_sysex(m.data)} if m.kind == "sysex" else {})
            for m in ports.monitor(args.seconds, args.port)
        ]
    if args.command in {
        "list-presets",
        "show-preset",
        "diff-presets",
        "export-presets",
        "diff-steps",
    }:
        from .midi import backup

        if args.command == "list-presets":
            return backup.describe_backup(args.file, include_empty=args.all)
        if args.command == "show-preset":
            return backup.preset_detail(args.file, args.slot)
        if args.command == "diff-steps":
            return backup.diff_steps(args.files, args.slot)
        if args.command == "diff-presets":
            return backup.diff_presets(args.file, args.a, args.b, args.other)
        return backup.export_backup(args.file, args.out_dir, include_empty=args.all)
    if args.command == "read-preset":
        from .midi.backup import slot_index
        from .midi.mg50_protocol import compare_with_backup, read_preset

        if ports.nux_audio_running():
            raise SystemExit("Close NUX Audio first: it holds the MIDI ports.")
        index = slot_index(args.slot)
        if not 0 <= index <= 296:
            raise SystemExit(f"slot {args.slot!r} out of range (01A..99C or 0..296)")
        result = read_preset(index)
        if args.compare:
            result["comparison"] = compare_with_backup(result, args.compare)
        result.pop("scene_bytes")
        return result
    if args.command == "live-cc-test":
        from .midi.backup import slot_index
        from .midi.mg50_protocol import live_cc_test

        if ports.nux_audio_running():
            raise SystemExit("Close NUX Audio first: it holds the MIDI ports.")
        if args.slot.upper() not in LIVE_TEST_SLOTS:
            raise SystemExit(f"live-cc-test only runs on {sorted(LIVE_TEST_SLOTS)}")
        if not 0 <= args.value <= 100:
            raise SystemExit("--value must be 0..100")
        return live_cc_test(slot_index(args.slot), args.value)
    if args.command == "slot-write-test":
        from .midi.backup import slot_index
        from .midi.mg50_protocol import slot_write_test

        if ports.nux_audio_running():
            raise SystemExit("Close NUX Audio first: it holds the MIDI ports.")
        if args.slot.upper() not in LIVE_TEST_SLOTS:
            raise SystemExit(f"slot-write-test only runs on {sorted(LIVE_TEST_SLOTS)}")
        if not 0 <= args.value <= 100:
            raise SystemExit("--value must be 0..100")
        return slot_write_test(slot_index(args.slot), args.value, args.backup)
    if args.command == "write-preset":
        from .midi import preset_builder
        from .midi.backup import load_backup, slot_index

        spec = preset_builder.load_spec(args.spec)
        index = slot_index(spec["slot"])
        if not 0 <= index <= 296:
            raise SystemExit(f"slot {spec['slot']!r} out of range (01A..99C or 0..296)")
        built = preset_builder.build_scenes(spec, load_backup(args.reference), args.template)
        if args.dry_run:
            return {
                "dry_run": True,
                "warnings": built["warnings"],
                "preset": preset_builder.describe(index, built["scenes"]),
            }
        if ports.nux_audio_running():
            raise SystemExit("Close NUX Audio first: it holds the MIDI ports.")
        if not args.backup:
            raise SystemExit("--backup is required when writing")
        result = preset_builder.write_preset(index, built["scenes"], args.backup)
        result["warnings"] = built["warnings"]
        return result
    if args.command == "set-block":
        from .midi.backup import slot_index
        from .midi.preset_builder import set_block_enabled

        if ports.nux_audio_running():
            raise SystemExit("Close NUX Audio first: it holds the MIDI ports.")
        index = slot_index(args.slot)
        if not 0 <= index <= 296:
            raise SystemExit(f"slot {args.slot!r} out of range (01A..99C or 0..296)")
        return set_block_enabled(
            index, args.block.upper(), args.state == "on", args.expect_name, args.backup
        )
    if args.command == "slot-restore":
        import time

        from .midi.backup import slot_index, slot_label
        from .midi.mg50_protocol import SCENE_SIZE, _Pedal
        from .midi.preset_builder import _write_verified

        if ports.nux_audio_running():
            raise SystemExit("Close NUX Audio first: it holds the MIDI ports.")
        index = slot_index(args.slot)
        if not 0 <= index <= 296:
            raise SystemExit(f"slot {args.slot!r} out of range (01A..99C or 0..296)")
        label = slot_label(index)
        saved = json.loads(args.source.read_text(encoding="utf-8"))
        if not isinstance(saved, dict) or saved.get("slot") != label:
            got = saved.get("slot") if isinstance(saved, dict) else None
            raise SystemExit(f"{args.source} holds slot {got}, not {label}")
        try:
            scenes = {int(n): bytes.fromhex(h) for n, h in saved["scene_bytes"].items()}
        except (KeyError, AttributeError, TypeError, ValueError) as exc:
            raise SystemExit(f"{args.source} has no readable scene_bytes") from exc
        if sorted(scenes) != [1, 2, 3] or any(len(d) != SCENE_SIZE for d in scenes.values()):
            raise SystemExit(f"{args.source} does not hold 3 scenes of {SCENE_SIZE} bytes")
        # Any slot can be restored now, so save what it holds first (and roll back if
        # the write fails part way), like every other write.
        stamp = time.strftime("%Y%m%d-%H%M%S")
        before_path = args.source.with_name(f"before-restore_{label}_{stamp}.json")
        with _Pedal() as pedal:
            before = pedal.read_scenes(index)
            after = _write_verified(pedal, index, before, scenes, before_path)
        return {
            "slot": label,
            "backup": str(args.source),
            "verified": after == scenes,
            "previous_saved_in": str(before_path),
        }
    if args.command == "decode-capture":
        from .midi.mg50_protocol import decode_capture

        return decode_capture(args.file, args.device)
    if args.command == "analyze-capture":
        return analyze_capture(args.file, args.device, args.limit)
    return inspect_file(args.file)


def _int_params(pairs: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for pair in pairs:
        name, sep, raw = pair.partition("=")
        if not sep or not name.strip():
            raise SystemExit(f"--param expects NAME=VALUE, got {pair!r}")
        try:
            out[name.strip()] = int(raw)
        except ValueError:
            raise SystemExit(f"--param {pair!r}: value must be a whole number") from None
    return out


def _set_param_changes(args: argparse.Namespace) -> list[dict[str, object]]:
    changes: list[dict[str, object]] = []
    if args.changes:
        loaded = json.loads(args.changes.read_text(encoding="utf-8"))
        if not isinstance(loaded, list):
            raise SystemExit(f"{args.changes} must hold a JSON list of changes")
        changes.extend(loaded)
    for block, param, raw in args.set_values or []:
        try:
            value = int(raw)
        except ValueError:
            raise SystemExit(f"--set {param}: value must be a whole number") from None
        change: dict[str, object] = {"block": block, "param": param, "value": value}
        if args.scenes:
            change["scenes"] = list(args.scenes)
        changes.append(change)
    if not changes:
        raise SystemExit("set-params needs --set BLOCK PARAM VALUE or --changes FILE")
    return changes


def _pedal_command(args: argparse.Namespace) -> object:
    """Console entry points that call the same helpers as the nux_pedal_* MCP tools."""
    from .midi import pedal_tools, preset_builder

    if args.command == "list-models":
        return pedal_tools.list_models(args.block)
    if args.command == "preview-preset":
        return pedal_tools.preview_preset(preset_builder.load_spec(args.spec))
    if args.command == "set-params":
        return pedal_tools.set_params(args.slot, args.expect_name, _set_param_changes(args))
    if args.command == "rename":
        return pedal_tools.rename_preset(args.slot, args.expect_name, args.new_name)
    if args.command == "copy":
        return pedal_tools.copy_preset(args.source, args.target, args.new_name)
    if args.command == "set-model":
        return pedal_tools.set_model(
            args.slot,
            args.expect_name,
            args.block,
            args.model,
            _int_params(args.param),
            args.scenes,
        )
    if args.command == "backup-all":
        return pedal_tools.backup_all(args.first, args.last)
    if args.command == "diff-backups":
        return pedal_tools.diff_backups(args.file_a, args.file_b)
    if args.command == "set-exp":
        return pedal_tools.set_exp(args.slot, args.expect_name, args.block, args.control)
    if args.command == "set-ctrl":
        return pedal_tools.set_ctrl(args.slot, args.expect_name, args.target, args.which)
    if args.command == "active-preset":
        return pedal_tools.active_preset()
    if args.command == "select-preset":
        return pedal_tools.select_preset(args.slot)
    if args.command == "live-scene":
        return pedal_tools.live_set_scene(args.scene)
    if args.command == "live-param":
        return pedal_tools.live_set_param(args.block, args.control, args.value)
    if args.command == "live-block":
        return pedal_tools.live_set_block(args.block, args.state == "on")
    if args.command == "clear":
        return pedal_tools.clear_slot(args.slot, args.expect_name)
    if args.command == "move":
        return pedal_tools.move_preset(args.source, args.expect_name, args.target)
    if args.command == "swap":
        return pedal_tools.swap_presets(args.slot_a, args.expect_a, args.slot_b, args.expect_b)
    if args.command == "arrange-setlist":
        data = json.loads(args.file.read_text(encoding="utf-8"))
        presets = data.get("presets") if isinstance(data, dict) else data
        return pedal_tools.arrange_setlist(presets, args.start, dry_run=not args.apply)
    if args.command == "list-user-irs":
        return pedal_tools.list_user_irs()
    if args.command == "load-user-ir":
        return pedal_tools.load_user_ir(str(args.wav), args.slot, args.name, args.expect_name)
    if args.command == "set-global":
        return pedal_tools.set_global(args.setting, args.value)
    if args.command == "list-backups":
        return pedal_tools.list_backups(args.slot)
    if args.command == "restore-slot":
        return pedal_tools.restore_slot(args.slot, args.backup_file)
    if args.command == "backup-compare":
        return pedal_tools.backup_and_compare()
    raise SystemExit(f"unknown command {args.command!r}")


if __name__ == "__main__":
    raise SystemExit(main())
