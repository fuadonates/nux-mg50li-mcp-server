# NUX MG-50Li MCP

> **Fork note (Windows / USB-MIDI).** This fork of
> [andwiseb/nux-mg50-mcp](https://github.com/andwiseb/nux-mg50-mcp) (MIT) adds a
> direct USB-MIDI driver that works on Windows without NUX Audio. It reads and writes
> stored presets over SysEx (backup first, read-back verification), edits blocks,
> knobs, models, EXP/CTRL and parallel routing, loads user IRs, levels presets by
> loudness through the pedal's REAMP mode, and adds backups, setlists, a preset
> library and REAPER helpers. See [USB-MIDI tools](#usb-midi-tools-windows) below.
> The protocol is decoded in [docs/PROTOCOL-MG50LI.md](docs/PROTOCOL-MG50LI.md) and the
> preset byte map in [docs/PRESET-MAP.md](docs/PRESET-MAP.md). Labels come partly from
> the community MG-30 family work:
> [voronkovd/nux-mg30-mcp](https://github.com/voronkovd/nux-mg30-mcp) and
> [szabarnabas/OpenTone](https://github.com/szabarnabas/OpenTone) (both MIT). Spanish
> setup guide: [docs/WINDOWS-es.md](docs/WINDOWS-es.md). Guía rápida en español de
> todas las herramientas y comandos: [docs/GUIA-RAPIDA-es.md](docs/GUIA-RAPIDA-es.md).
> Mapeo completo de la pedalera (funciones, modelos, menú GLOBAL, MIDI y qué cubre el
> MCP): [docs/MAPEO-COMPLETO-MG50LI.md](docs/MAPEO-COMPLETO-MG50LI.md).

Explore the [interactive Three.js model](visor-3d/README.md) with the nine presets
from banks 95–97. The offline build never opens MIDI ports. The live mode
(`scripts/visor_vivo.py`) reads the pedal over USB MIDI, and with `--control` it also
sends live, unsaved changes, each one confirmed by reading the pedal back.

Local, open-source MCP server that lets any stdio MCP client
control a **NUX MG-50Li** through the **NUX Audio** macOS editor (upstream driver) or
directly over USB-MIDI (this fork, any OS with python-rtmidi; tested on Windows 11).

The server exposes one scene-aware tone document instead of making an agent perform
dozens of blind clicks. A request can contain the preset, S1/S2/S3, tempo, stomp
states, signal-chain routing, effect/amp/IR models, every named knob and device
settings. The server validates it, orders the changes, applies them, and can leave the
result in the live buffer or explicitly save it.

Firmware 1.1.1 preset volume is represented as `preset_volume_db` (−12 to +12 dB).
The Accessibility driver applies it only when the installed NUX Audio build exposes
the top-level dB readout and otherwise fails closed with a clear compatibility error.
The official manuals do not document Preset Volume or ±12 dB (their `PRES.` amp knob is
*presence*); this is firmware 1.1.1/NUX Audio behavior recorded in the repo notes, not a
manual value.
The direct USB-MIDI preset builder also supports `preset_volume_db`: a whole number of
dB from -12 to 12 written to scene byte 342 (50 = 0 dB; verified on hardware: +3 dB =
62, +5 dB = 70, +6 dB = 75 and raw 25 shows -6 dB). The top-level value applies to all
three scenes and each scene can override it with `scenes.<n>.preset_volume_db`; when
omitted the builder writes the neutral 50. Reads report the rounded whole-dB value per
scene in `preset_volume_db`. Stored presets can be retuned with `nux_pedal_set_params`:
`{"block": "PRESET", "param": "volume_db", "value": -3, "scenes": [1, 2]}` (whole dB
-12..12, scene byte 342, backup and read-back); `nux_pedal_read_preset`, the library
and exports report `preset_volume_db`, and `spec-drift` reports volume differences as
"distinto". Tempo, stomp assignments and global pages are still only on the macOS/NUX
Audio path.

> This project is independent and is not affiliated with or endorsed by NUX or
> Cherub Technology. NUX and MG-50Li are trademarks of their respective owners.

## 3D Digital Twin & Interactive Interface

An offline Three.js / WebGL 2 visualizer (`visor-3d/`) mirrors the MG-50Li hardware layout, signal chain, amp/effect parameters, and model selector without requiring MIDI hardware.

| 3D Perspective Hardware Twin | Top-Down Signal Chain & Controls |
| :---: | :---: |
| ![3D Perspective Hardware Twin](docs/screenshots/visor-3d-overview.png) | ![Top-Down Signal Chain & Controls](docs/screenshots/visor-3d-home.png) |
| **Live Amp & Effect Parameter Editor** | **Interactive Model Selector** |
| ![Live Amp & Effect Parameter Editor](docs/screenshots/visor-3d-effect-editor.png) | ![Interactive Model Selector](docs/screenshots/visor-3d-model-picker.png) |

## Implementation status

- Preset selection and optional save
- Scene S1, S2 and S3
- Tempo/BPM, stomp states, and typed A/B/C stomp assignments
- Typed serial, split A/B + merge, and A-to-OUT/B-to-XLR routing plans
- NG, CMP, EFX, AMP, Image AMP, power amp, IR, EQ, S/R, DLY, RVB, WAH, MOD and P.L
- Model-specific knobs plus a forward-compatible arbitrary-control escape hatch
- One-message import of multilingual tone reports through `nux_apply_text`
- Input trim, global EQ, output/USB console, MIDI and other global settings
- Read-only dry-run plans, UI snapshots and diagnostics
- A deterministic mock driver for development without hardware

Surface note: the full `ToneSpec` surface (power amp/bias/cut/level, preset volume,
tempo, stomp assignments and the global-settings pages) belongs to the macOS NUX Audio
Accessibility driver. The direct USB-MIDI preset builder accepts only the spec keys
`slot`, `name`, `exp`, `exp2`, `ctrl`, `chain`, `branch_b`, `scenes` and
`preset_volume_db` (whole dB, also per scene), copies the amp
power-section bytes from a real reference preset, and does
not handle tempo, stomp assignments or global pages. Over USB-MIDI, `nux_pedal_set_global`
sends only the official MIDI List CCs (`phones/output/xlr/loop` volumes, `input_trim`,
`lcd/footswitch` brightness and fixed commands `tuner`, `bluetooth`, `mute_phones`,
`mute_output`, `mute_xlr`, `comp1_on`) with no state readback. See
[docs/DEVICE-SURFACE.md](docs/DEVICE-SURFACE.md).

Preset selection, independent S1/S2/S3 chains, tempo, stomp assignments, model/knob
changes, all three routing layouts, and the global settings pages have been exercised
on a real MG-50Li with NUX Audio 1.1.7. The driver verifies each rebuilt chain slot
before continuing and fails closed whenever the requested visible control cannot be
found.

The macOS mutation driver uses NUX Audio's Accessibility surface and remains the upstream
path for the complete `ToneSpec`. The USB-MIDI driver talks to the pedal directly:
stored-preset reads and writes, live CC edits and preset selection (CC84/85) are verified
on hardware (firmware 1.1.1). Every stored-preset write first backs the slot up to
`NUX_BACKUP_DIR` (a new file that is never overwritten), sends only to the intended slot
and reads all three scenes back to verify the result; a failed write tries to restore the
previous content. `nux_pedal_preview_preset`, `preview-preset` and `write-preset --dry-run`
build and decode a preset without sending anything. Global settings CCs and user IR
contents cannot be read back. Undocumented bytes are never guessed: they are copied from real
reference presets, and DeepImage amps are readable but writes to them are refused until
verified. See [architecture](docs/ARCHITECTURE.md).

Long tone reports are supported at the MCP-client layer as well as short commands.
The report may be in any language or mix prose, headings, and tables. The client
semantically reduces the final applicable settings to a `ToneSpec`; the server then
validates and orders that device-only structure. Research notes, alternate guitars,
conditional troubleshooting values, and playing advice are not applied as controls.
This language-neutral split is intentional: the hardware server never relies on a
fixed list of translated words such as “on”, “scene”, or “gain”.

Before any UI mutation, known model names, parameter names, numeric ranges, and enum
values are checked against the bundled device catalogue. A bad extraction therefore
fails before the selected scene's chain is rebuilt. Unknown future firmware models
remain usable and produce an explicit forward-compatibility warning.

## Requirements

The server has two independent control paths. Pick the one that matches how you want
to drive the pedal:

### macOS: NUX Audio Accessibility driver (upstream)

- macOS 13 or newer
- Python 3.11+
- Xcode Command Line Tools (`xcode-select --install`)
- NUX Audio installed and the MG-50Li connected to it

This is the upstream driver and the path that covers the complete `ToneSpec` surface
(power amp, preset volume, tempo, stomp assignments and the global settings pages).

### Windows: direct USB-MIDI fork

- Windows 10/11 (tested on Windows 11); the same driver is available on other systems
  with `python-rtmidi`
- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 for the project)
- Python 3.12 for the Windows `python-rtmidi` wheels (`uv sync --python 3.12`)
- MG-50Li connected to the computer's USB-C port (not the NBT-1 Bluetooth port)
- NUX Audio closed while the MCP uses the MIDI ports (Windows MIDI ports are exclusive)
- Optional: a `.mg50AllPreset` export from NUX Audio as `NUX_REFERENCE_BACKUP`, needed
  to build new presets

## Install

### Windows: direct USB-MIDI fork

In PowerShell:

```powershell
winget install --id=astral-sh.uv -e
git clone https://github.com/fuadonates/nux-mg50li-mcp-server.git
cd nux-mg50li-mcp
uv sync --extra midi --python 3.12
uv run nux-mg50 ports
uv run nux-mg50 doctor
```

`--extra midi` installs `python-rtmidi`. Add `--extra levels`
(`uv sync --extra midi --extra levels`) for the REAMP measurements: LUFS leveling,
audition clips, tone comparison and gate calibration (`nux_pedal_match_levels`,
`nux_pedal_audition`, `level`, `tone-compare`, `tone-rank`).

`uv run nux-mg50 ports` lists the MIDI inputs and outputs and which ones look like the
MG-50Li (`nux_input` / `nux_output`). `uv run nux-mg50 doctor` reports the driver,
platform, detected ports, `ready` (true when both NUX ports are present) and whether
NUX Audio appears to be running, with hints when something is missing.

The Spanish step-by-step guide ([docs/WINDOWS-es.md](docs/WINDOWS-es.md)) covers the
MCP client configuration (`NUX_DRIVER=midi`, `NUX_BACKUP_DIR`, `NUX_REFERENCE_BACKUP`),
the USB-C ports, offline backup inspection and Wireshark captures. The tools are listed
in [USB-MIDI tools (Windows)](#usb-midi-tools-windows).

### macOS: NUX Audio Accessibility driver (upstream)

With [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/andwiseb/nux-mg50-mcp.git
cd nux-mg50-mcp
uv sync --extra dev
./scripts/build-bridge.sh
uv run nux-mg50 doctor
```

Grant Accessibility access to the application that launches the MCP server and, if
macOS lists it separately, `.build/nux-audio-bridge` under:

`System Settings → Privacy & Security → Accessibility`

You can trigger the macOS prompt with:

```bash
uv run nux-mg50 request-access
```

Connect the MG-50Li by USB, open NUX Audio, then repeat `doctor`. A ready installation
reports `"midiDeviceConnected": true` and `"ready": true`. `midiEndpoints` contains
the exact CoreMIDI endpoints used for that decision, so merely opening the editor can
no longer produce a false-positive health check.

Screen Recording is optional. It is used only to read the painted color of an existing
Console mute or pre-existing module bypass before deciding whether a click is needed.
Named module parameter switches use absolute drag positions, and applying a complete
tone with rebuilt chains does not require Screen Recording. On macOS 14+, grant it to
the launcher/helper if you want idempotent readback for existing mute/bypass states.

## MCP client configuration

Use the absolute checkout path. Standard stdio MCP clients accept a
configuration equivalent to:

```json
{
  "mcpServers": {
    "nux-mg50": {
      "command": "uv",
      "args": [
        "--directory",
        "/ABSOLUTE/PATH/nux-mg50-mcp",
        "run",
        "nux-mg50-mcp"
      ]
    }
  }
}
```

On Windows the direct USB-MIDI driver is selected by default outside macOS. Use the
Windows checkout path and the 3.12 interpreter in the arguments (for example
`["--directory", "C:\\Users\\you\\nux-mg50li-mcp", "run", "--python", "3.12", "nux-mg50-mcp"]`)
and set `NUX_DRIVER=midi`, `NUX_BACKUP_DIR` and, if you build presets,
`NUX_REFERENCE_BACKUP` in `env`; [docs/WINDOWS-es.md](docs/WINDOWS-es.md) has a complete
configuration. Close NUX Audio while the MCP uses the MIDI ports. On macOS the
Accessibility driver is the default.

Restart the client after changing its configuration. On macOS, the client process itself
needs Accessibility permission because it launches the native helper.

## Easiest use: paste a tone report

You do not need to write JSON. Paste a tone report into any
capable MCP client and add one sentence describing the destination and persistence:

> Apply this report to the currently selected preset and save it. Use the explicit
> final tables; ignore research notes, alternate guitars and conditional calibration
> suggestions.

The client calls `nux_apply_text` with the original document and its semantic
`ToneSpec` extraction. The server validates every known model, enum, control and range
before touching NUX Audio, then applies the operations in a safe order. A SHA-256
receipt identifies the exact source text used for the extraction.

Saving is controlled by a separate outer `save` flag. Text pasted from a report cannot
silently grant itself permission to overwrite a preset. If you say “do not save” or do
not mention persistence, the result stays in the live buffer. If you name no preset
slot, the server never invents one; an explicit save applies to the currently selected
slot.

The language understanding comes from the MCP host you are already talking to. The
local server needs no external LLM API key and contains no fragile Turkish/English
keyword parser. This also lets it handle long mixed-language prose and tables while
the hardware layer remains deterministic and auditable.

## Example request

You can say:

> Select preset 43A. Make S1 a tight Brit 800 rhythm tone, S2 add more drive and
> delay, and S3 a louder lead. Set tempo to 112 BPM. Keep the preset unsaved.

The agent should call `nux_plan_tone` or `nux_apply_tone` with a structured `ToneSpec`.
A complete example is in [examples/complete-tone.json](examples/complete-tone.json).
An example distilled from a long-form tone report is in
[examples/beggin-17.json](examples/beggin-17.json).
Scene-local changes default to S1 when `scene` is omitted; pass `scene: 2` or `3`
explicitly for the other scenes.

CLI dry-run:

```bash
uv run nux-mg50 validate examples/complete-tone.json
uv run nux-mg50 apply --dry-run examples/complete-tone.json
```

## MCP tools (NUX Audio driver)

| Tool | Purpose |
|---|---|
| `nux_doctor` | Check NUX Audio and permissions |
| `nux_snapshot` | Read visible controls/values for discovery and verification |
| `nux_capabilities` | Describe models, parameters, ranges, routing and settings |
| `nux_plan_tone` | Validate and order a complete tone without changing anything |
| `nux_apply_tone` | Apply the full `ToneSpec` surface |
| `nux_apply_text` | Validate and apply a semantic extraction from pasted prose/tables; records a source receipt |
| `nux_set_scene` | Select S1/S2/S3 |
| `nux_set_preset` | Select a preset and optionally save |
| `nux_set_tempo` | Set BPM |
| `nux_set_stomp` | Change a stomp-assigned block |
| `nux_assign_stomp` | Assign effect blocks to physical switch A, B or C |
| `nux_set_module` | Change one module/model/bypass/knob set |
| `nux_set_control` | Set a newly added or uncatalogued visible parameter |

## USB-MIDI tools (Windows)

These talk to the pedal over USB-MIDI (close NUX Audio first: Windows ports are
exclusive). Every tool that saves a stored preset backs the slot up to `NUX_BACKUP_DIR` and
verifies by reading it back (global settings and user IRs cannot be read back in full). Presets are described as JSON specs (`presets/specs/` holds the ones
on the author's pedal).

For user IRs, MIDI only exposes the slot name: the real impulse (the WAV) cannot be read
or backed up over MIDI, so JSON backups keep only names and the `.mg50AllPreset` export
from NUX Audio (or the source WAVs you keep in `irs/cargados`) is needed to restore the
audio. `uv run nux-mg50 ir-info file.wav` checks a WAV offline (sample rate, channels,
samples used, milliseconds, peak) with the same validation as `nux_pedal_load_user_ir`.
`uv run nux-mg50 nam-info file.nam` (or a folder with optional `--recursive`) checks
`.nam` captures offline for MG-50Li firmware V1.1.1 A2-Lite compatibility (`SlimmableContainer`,
48 kHz, loudness, validation ESR and whether to keep the IR block on or off).
The read-only MCP tools `nux_nam_info` and `nux_ir_info` accept the same inputs as
the CLI via `paths` (a non-empty list) and `recursive` (default false). A single file
returns metadata. A folder or multiple paths return a summary and per-file errors.
`nux_pedal_list_models` also lists the 44 DeepImage amps (`IMG <name>`) with their
readable knobs; they are read-only and writes to them are refused.

Manual cross-check: the English User Manual p. 13 and the Spanish Quick Start Guide p. 9
list 27 white-box modeling amps and 33 DeepImage amps, but the manual's own Firmware
V1.0.8 parameter table (English manual pp. 15-17) lists 28 `AMP / MODELING` and 44
`AMP / DEEPIMAGE` rows, which is what the code follows. For `PV 5150` the manual p. 16
lists gain, volume, bass, middle, treble, pres. and depth, while the code only names
gain and volume because the observed bytes do not line up; for `XTC Blue`/`XTC Red` the
manual p. 17 lists gain, volume, bass, middle and treble, the catalogue follows that
table, and the read-only `image_amp_controls` still names only gain and volume because
those bytes are not confirmed. The manual p. 16 lists DeepImage `FIREMAN HBE` with
middle and `TK FAL RHYTHM` with gain, volume, bass and treble only; the catalogue follows
the printed table. The manuals describe
`.image`, `.deepimage` (2 to 6 `.image` files) and NAM import through NUX IMAGE (pp. 11-12)
and declare 30 User Amps, but give no MIDI commands or bytes; the MCP reads only their
names. Both manuals declare 60 factory and 60 user IRs (English p. 13, Spanish p. 9),
but the parameter table (pp. 17-18) lists 41 named factory IRs versus 42 names in the
catalogue, and neither manual documents the user IR WAV format or the U61..U120 names.
Other manual contradictions: p. 6 says "99 preset slots" while p. 13 says 150 factory +
147 user = 297 (99 banks x A/B/C, as the p. 10 MIDI list covers 01A..99C); the parameter
table header says Firmware V1.0.8 while the p. 10 System screen shows v2.3.02; the code
works with firmware 1.1.1 verified over USB-MIDI. Manual spellings accepted as aliases
without changing model/cab indices: `CT-2` -> `CE-2`, `HOSE WAH` -> `Horse Wah`,
`OCTAE-SHIFT` -> `Octave-Shift`, `Digital Delay` -> `Digi Delay`, `PL`/`P.L`, and the
manual IR spellings (`F12+V-Type`, `FIRE412+Fane`, `MBLSAR+AlnicoRub`,
`FPrice112+Ten30`, `FDeluxe112+AlnicoBL`). Output Mode follows the manual's 9 options
(p. 8); Global EQ keeps the local `200` band key (the manual screen prints `220` and the
manual text says "10-band" while its screen shows 7 bands + HPF/LPF/LEVEL; no extra band
is invented). See [docs/PRESET-MAP.md](docs/PRESET-MAP.md) and
[docs/DEVICE-SURFACE.md](docs/DEVICE-SURFACE.md).

| Area | Tools |
|---|---|
| Read and inspect | `nux_pedal_read_preset`, `nux_pedal_list_models`, `nux_pedal_active_preset`, `nux_pedal_list_user_irs`, `nux_pedal_list_user_amps` (names only), `nux_pedal_health` (audit from backups: S/R on, muted blocks, extreme volumes, broken CTRL/EXP, duplicates), `nux_find_presets` (search stored presets by text, block, model/user IR, on/off, scene), `nux_list_midi_ports`, `nux_midi_monitor`, `nux_pedal_watch_exp`, `nux_analyze_usb_capture` |
| Build and write presets | `nux_pedal_preview_preset`, `nux_pedal_write_preset`, `nux_pedal_copy_preset`, `nux_pedal_clear_slot`, `nux_pedal_move_preset`, `nux_pedal_swap_presets`, `nux_pedal_rename_preset` |
| Edit stored presets | `nux_pedal_set_block`, `nux_pedal_set_params`, `nux_pedal_set_model`, `nux_pedal_set_exp`, `nux_pedal_set_ctrl`, `nux_pedal_load_user_ir` |
| Global settings | `nux_pedal_set_global` (not read back: check the screen) |
| Live (not saved) | `nux_pedal_select_preset`, `nux_pedal_live_scene`, `nux_pedal_live_param`, `nux_pedal_live_block` |
| Sound through REAMP | `nux_pedal_match_levels` (LUFS leveling, optional per-scene `targets`), `nux_pedal_audition` (WAV per scene plus an HTML page), `nux_pedal_compare_tone` (reference recording vs. preset: 6-band balance, dynamics, EQ proposals; no saving), `nux_pedal_rank_tone` (rank audition clips against a reference), `nux_pedal_measure_parallel`, `nux_pedal_calibrate_gate` |
| Backups | `nux_pedal_backup_all`, `nux_pedal_diff_backups`, `nux_pedal_backup_compare`, `nux_pedal_list_backups`, `nux_pedal_restore_slot`, `nux_pedal_restore_all` (all used presets of a full backup; plan first, then write with per-slot backup and verification), `nux_pedal_export_presets`, `nux_backup_report`, `nux_pedal_spec_drift` (specs vs. latest backup), `nux_pedal_spec_sync` (apply tuned level/gate values to the spec JSON files; dry-run by default) |
| Backup files | `nux_inspect_preset_file`, `nux_list_backup_presets`, `nux_show_backup_preset`, `nux_diff_backup_presets`, `nux_diff_backup_steps`, `nux_export_backup_json` |
| Setlists and recording | `nux_setlist_plan`, `nux_setlist_sheet`, `nux_pedal_arrange_setlist`, `nux_reaper_project`, `nux_preset_library` |
| Firmware | `nux_pedal_firmware_prep`, `nux_pedal_firmware_check` |

Much of this is also available from the command line: `uv run nux-mg50 --help` (for example
`read-preset`, `write-preset`, `auto-backup`, `setlist`, `reaper-project`, `library`,
`spec-drift`, `spec-sync`, `backup-report`, `firmware-prep`, `health`, `find`, `tone-compare`,
`tone-rank`, `restore-all`, `level`, `list-models`, `preview-preset`, `set-params`,
`set-model`, `set-exp`, `set-ctrl`, `rename`, `copy`, `move`, `swap`, `clear`,
`backup-all`, `backup-compare`, `diff-backups`, `list-backups`, `restore-slot`,
`list-user-irs`, `load-user-ir`, `set-global`, `active-preset`, `select-preset`,
`live-scene`, `live-param`, `live-block`, `arrange-setlist`, `ir-info`, `nam-info`).

## Safety behavior

- Changes are **not saved by default**. Set `save: true` explicitly.
- `dry_run: true` produces the exact ordered operation list without touching the UI.
- The server never writes guessed bytes to a preset or USB-MIDI endpoint.
- Chain application preserves every block already in the correct slot. It removes only
  mismatching/trailing blocks and adds only missing ones; preset storage remains
  untouched until `save: true` is supplied.
- Unknown firmware controls remain available through `nux_snapshot` and
  `nux_set_control`; the catalogue is guidance, not a version lock.

## Development

```bash
uv run pytest
NUX_DRIVER=mock uv run nux-mg50-mcp
```

The native helper is intentionally small and auditable. Build it after editing:

```bash
./scripts/build-bridge.sh
```

For protocol verification, a read-only CoreMIDI monitor records only real MG-50Li
source packets and never transmits bytes:

```bash
uv run nux-mg50 midi-monitor --seconds 10
```

Without GitHub Actions minutes, `uv run --no-project python scripts/ci_local.py`
runs the same checks locally (Python 3.11 and 3.12, ruff, pytest, build); `--publicar` also sets a `ci-local` commit status
(docs/WINDOWS-es.md, "CI local").

Hardware/UI verification instructions are in [CONTRIBUTING.md](CONTRIBUTING.md).
The current device evidence and remaining checks are tracked in
[docs/HARDWARE-VERIFICATION.md](docs/HARDWARE-VERIFICATION.md).

## License

[MIT](LICENSE)
