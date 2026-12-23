# Architecture

```text
MCP Client / Host
          │ semantic extraction
          ├── pasted prose/tables + ToneSpec ── nux_apply_text
          └── ToneSpec directly ─────────────── nux_apply_tone
          │ MCP stdio
          ▼
 server.py (MCP tools) ── cli.py (nux-mg50 commands)
          │
          ├── macOS upstream: ToneSpec ── Validator + planner ── dry-run / mock driver
          │                                    │ ordered operations
          │                                    ▼
          │                             NuxAudioDriver
          │                                    │
          │                             NUX Audio Accessibility compatibility driver
          │                             (native/NuxAudioBridge.swift)
          │
          └── USB-MIDI fork: stored-preset and live tools (nux_pedal_*, nux_find_presets, ...)
                    │
                    ├── midi/preset_builder.py   spec → three 343-byte scenes
                    ├── midi/pedal_tools.py      read / edit / write / backup / verify
                    ├── midi/backup.py           .mg50AllPreset decoder, slot JSON backups
                    └── midi/mg50_protocol.py    SysEx frames, 7-bit packing, python-rtmidi
                              │
                              ▼
                         MG-50Li over USB-MIDI
```

## Two control paths

`server.py` and `cli.py` expose two independent ways to drive the same pedal. They
share the device catalogue and file formats, but not the operation path and not the
same surface:

- **macOS upstream: NUX Audio Accessibility driver.** `NuxAudioDriver` (`driver.py` +
  `bridge.py`) controls the official NUX Audio editor through its Accessibility tree
  using `native/NuxAudioBridge.swift`, the only privileged native component. It is
  the path that covers the complete `ToneSpec` surface: power amp, preset volume,
  tempo, stomp assignments and the global settings pages.
- **Fork: direct USB-MIDI driver.** `midi/` talks to the pedal through `python-rtmidi`
  with no NUX Audio involved, Windows-first and usable on any OS with the `midi` extra.
  It reads, builds, writes and verifies stored presets, edits live CCs, loads user IRs
  and measures through REAMP. These are the `nux_pedal_*` tools and the matching
  `nux-mg50` commands.

`server.default_driver()` picks `MockDriver` for `NUX_DRIVER=mock`, `MidiDriver` when
`NUX_DRIVER=midi` or when the variable is unset outside macOS, and `NuxAudioDriver`
otherwise. On `MidiDriver` the legacy ToneSpec tools stay dry-run only: `apply` returns
the ordered operations for `dry_run=true` and raises `ProtocolNotVerified` for real
writes. The USB-MIDI way to change a stored preset is `nux_pedal_write_preset`,
`nux_pedal_set_params` and the other `nux_pedal_*` tools, not `nux_apply_tone`.

## Why the boundary exists

The MG-50Li editor protocol is not treated as public or stable. Sending speculative
SysEx or editing undocumented preset offsets can corrupt user data. The upstream
driver therefore uses the official NUX Audio editor as the protocol authority and
controls its semantic macOS Accessibility tree.

`ToneSpec` is transport-neutral. It represents preset, scenes, routing, modules, stomp,
tempo and settings. The planner converts it into deterministic operations in this order:

1. select preset and scene;
2. select routing and rebuild the active scene's chain when requested;
3. select a chain module/model, then set bypass/switches and knobs;
4. rebuild the base layout independently in each explicit non-base scene and apply its overrides;
5. apply stomp assignments and global settings;
6. rename/save only when requested.

Natural-language interpretation deliberately stays in the MCP host. The MCP client
already has the multilingual semantic context needed to distinguish final tables from
research notes and conditional alternatives. `nux_apply_text` receives both the exact
source and that structured extraction, validates the extraction locally, and returns a
SHA-256 source receipt. This avoids a second cloud API key and avoids pretending that a
fixed regex/keyword parser can understand arbitrary tone reports. Its outer `save`
argument overrides any embedded `spec.save` value, so pasted content cannot authorize
persistence by itself.

NUX Audio stores the signal chain independently in S1, S2 and S3. The planner therefore
copies a top-level routing layout and module baseline into every explicitly requested
non-base scene unless that scene provides its own routing. The compatibility driver
maps visible blocks to fixed slots, preserves exact matches, removes only mismatches or
trailing blocks, and fills only missing slots. It does not clear and rebuild a whole
scene merely because a chain was supplied.

The native helper uses semantic Accessibility nodes where NUX Audio publishes them.
For custom-painted Flutter controls it uses calibrated coordinates relative to the
editor window, followed by semantic/readout verification. It never sends undocumented
USB or preset bytes.

## Direct USB-MIDI architecture

The fork's direct path was decoded from a USBPcap capture of NUX Audio and verified on
a real MG-50Li (firmware 1.1.1). It does not reuse `ToneSpec` operations: it works on
the pedal's stored presets, which are three scenes of 343 bytes each, and on the live
Control Changes the manual documents.

### Transport and SysEx frame layer

`midi/mg50_protocol.py` builds and parses the frames; `midi/ports.py` discovers and
opens the MIDI ports through `python-rtmidi` (`NUX_MIDI_PORT` overrides the name
match). Windows MIDI ports are exclusive, so `nux_pedal_*` refuses to run while NUX
Audio appears to be open and the docs tell the user to close it. `midi/usb_midi.py`
and `midi/capture.py` decode USB-MIDI event packets and USBPcap captures offline for
diagnostics; they never transmit.

- **SysEx:** `F0 00 21 7A 70 <cmd> <op> <payload> F7`. `cmd` is `0B` for a stored preset
  and `0C` for the edit buffer; `op` is `00` request, `01` write, `02` reply/data and
  `03` write acknowledgement. The payload is an 8-bit byte string packed into 7-bit
  MIDI bytes least significant bit first (`pack7` / `unpack7`).
- **Preset payload:** `u16` preset index (0 = 01A, 296 = 99C), `u8` scene (0..2), a
  pad byte, `u32` byte offset inside the scene, `u32` scene size (343), then up to 136
  data bytes. A scene is read or written in three chunks (offsets 0, 136 and 272:
  136 + 136 + 71 bytes), so a whole preset is nine messages.
- **Reads:** one request per chunk; the reply must match command, scene, offset and
  stored index, and short replies are rejected. Every request has a timeout.
- **Writes:** the nine chunks are `cmd 0B, op 01`; each one must be acknowledged by a
  matching `op 03` (index, scene, offset) before the next is sent.
- **Live control:** knob moves, block on/off, scenes and preset selection are plain
  Control Changes on status `BF` (channel 16). They never save.

`_Pedal._send` is a narrow guard in front of the MIDI output: it only allows preset
read requests, the fixed panel and settings queries (15/00 and 14/00),
instrument selection and brightness on channel 1 (CC6, values 0 to 5 and 20 to 35),
console levels (CC7/8/9, values 0 to 100) and mute toggles (CC6, values
40 to 42) on channel 1, the live
Control Changes listed in `ALLOWED_LIVE_CC`, two fixed channel-16 pairs for the
onboard CTRL switch (CC97 = 8 followed by CC98 = 16 or 17), and stored-preset
writes to the single index currently enabled for a write (`allow_writes_to`). Anything
else is refused before it reaches the port.

### Presets, builder and verification

`midi/backup.py` is the read-only decoder shared by the offline file tools and the
live path. It reads NUX Audio `.mg50AllPreset` exports (`NUXGeneralData` header, 297
preset blocks of 1169 bytes marked `PRE_E`) and decodes names, the three 343-byte
scenes, the 16-position chain of 18-byte slots and the amp controls. The bytes read
over MIDI are the same scene bytes stored at `80 + 343 * scene` in a backup block, so
one decoder serves both.

`midi/preset_builder.py` turns a readable JSON spec into the three scenes:

- Model and control order come from the manual's parameter table, checked against
  real user presets; values are the raw 0..100 bytes the pedal stores. Blocks: NG, CMP,
  EFX, AMP (modeling), IR, EQ, S/R, DLY, RVB, WAH, MOD, PL, DIV and MIX, plus the
  `branch_b` parallel branch (`DIV` + `MIX` in the chain, copies read as `AMP2`, `IR2`).
- Bytes the manual does not name are never invented: each block starts from a real
  reference instance of the same model found in `NUX_REFERENCE_BACKUP` (the amp power
  section, hidden trailing bytes), and the area after the chain (CTRL, EXP, name)
  starts from a template preset (90B by default). If no reference instance exists the
  builder warns and leaves those unnamed bytes zero.
- The spec keys are `slot`, `name`, `exp`, `exp2`, `ctrl`, `chain`, `branch_b`,
  `scenes` and `preset_volume_db`; each block takes `block`, `model`, `params` and
  `enabled`, and each scene takes `off`, `on`, `params`, `models` and
  `preset_volume_db`. `lint_spec` warns about unknown keys and `build_scenes` refuses
  them. `preset_volume_db` is a whole number of dB from -12 to 12: the top-level value
  applies to all scenes, a per-scene value overrides it, and the builder writes scene
  byte 342 as `floor(50 + dB * 50 / 12)` (50 = 0 dB, verified on hardware: +3 -> 62,
  +5 -> 70, +6 -> 75, raw 25 displays -6 dB). Reading reports the rounded whole-dB value
  per scene. Tempo, stomp assignments and the global settings pages are not part of
  the USB-MIDI builder.
- DeepImage amps (`IMG <name>`) are readable only; the write tools reject them.
  Power amp, bias/cut and the power-section level are not edited over MIDI.

`midi/pedal_tools.py` implements read, edit, write, backup and restore on top of that:

- **Backup before any write:** `_write_verified` first saves what the slot held to a
  new JSON file in `NUX_BACKUP_DIR` (`open(..., "x")`; names are never reused). It then
  enables writes only for that preset index, sends the nine chunks, waits for each
  acknowledgement and reads all three scenes back to compare with what was written.
  If sending fails it tries to write the previous content back and reports whether that
  restore verified. Callers return the `verified` flag and the backup file name.
- **Guardrails:** edits to an occupied slot require its exact current name
  (`expect_name`); new presets only go into empty slots; an edit that changes nothing
  sends nothing. `nux_pedal_restore_all` is a dry-run plan by default and writes only
  differing slots when applied, backing up and verifying each one.
- **Readback limits:** the viewer reads the active instrument, PHONES, OUTPUT
  and XLR levels and mutes, and both brightness levels using the
  14/02 record. Other global controls lack verified readback. User IRs expose only the
  slot name, so MIDI backups keep the name and WAV path, not the impulse. Full backups
  saved to `NUX_BACKUP_DIR` hold the presets only. User IR loading uses the same
  backup-check-write-read pattern for the name and verifies the uploaded name.
- **Dry-run first:** `preview-preset` and `write-preset --dry-run` build and decode a
  preset without opening the ports; `restore_all`, `arrange_setlist`, `spec_sync` and
  the setlist tools plan before writing.

### Tools and supporting modules

`server.py` registers the MCP tools; `cli.py` exposes the same functions as
`nux-mg50` commands. Around the core above:

- `user_ir.py`, `user_amp.py`: user IR upload (48 kHz WAV, first 2048 samples) and
  read-only user-amp names.
- `restore_all.py`, `backup.py`, `drift.py`: restore from full backup JSON, backup
  diffs, spec drift and spec sync (files only).
- `levels.py`, `leveling.py`, `gate.py`, `audition.py`, `tone.py`, `parallel.py`: REAMP
  measurements (LUFS leveling, gate calibration, audition clips, tone comparison,
  parallel routing check). They need the optional `levels` extra and only change live
  values; saving goes through `nux_pedal_set_params`.
- `setlist.py`, `library.py`, `reaper_project.py`, `backup_report.py`, `auto_backup.py`,
  `find.py`, `health.py`, `firmware_prep.py`: offline setlists, preset library, REAPER
  helpers, reports, searches and firmware preparation. They read backups or specs and
  never write to the pedal.

Undocumented bytes stay off limits on both paths. The direct transport only builds
frames that were verified against captures and readback, refuses other output in
`_Pedal._send`, rejects unverified spec fields, and keeps NUX Audio on macOS as the
upstream route for the complete `ToneSpec`.
