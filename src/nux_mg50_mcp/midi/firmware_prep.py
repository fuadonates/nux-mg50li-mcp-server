"""Back up everything readable before a firmware update, and check the pedal after it.

NUX's guide says a firmware update erases the user settings (presets, globals, boot
image; assume user amps and user IRs too). ``nux-mg50 firmware-prep`` runs before the
update and only reads:

1. a full backup of 01A..99C (the same file as ``nux_pedal_backup_all``); it must be
   complete, otherwise the command fails and the update should wait;
2. the names of the user IRs U61..U120 (the impulses cannot be read over MIDI) and
   the names of the 30 user amps (their parameters cannot be read back yet);
3. a folder ``firmware/antes_<fecha>/`` in NUX_BACKUP_DIR with a copy of the backup,
   ``irs.json``, ``estado.json`` and ``LEEME.md``, the checklist for what MIDI cannot
   save (NUX Audio export with the IR impulses, user amps/NAM, global settings).

After the update, ``nux-mg50 firmware-check`` makes a new full backup and lists which
slots differ from the one taken before (what the update or the Factory Reset erased)
and which user IRs are missing. Neither command ever writes to the pedal.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

STATE_FILE = "estado.json"
FOLDER = "firmware"

CHECKLIST = """# Antes de actualizar el firmware ({stamp})

Respaldo por MIDI listo y completo: `{backup}` ({used} presets usados, {empty} vacíos).
Copia en esta carpeta. IRs de usuario cargados: {irs}.
Nombres de User Amps leídos: {amps}.

## Lo que este respaldo NO guarda (hazlo antes de seguir)

- [ ] Abre NUX Audio, Export Preset > Select All y guarda el `.mg50AllPreset` en esta
      carpeta. Por MIDI solo se lee el nombre de cada IR de usuario, no el impulso real
      (el WAV): este export es lo único que guarda los impulsos de los IRs de usuario.
- [ ] Amps de usuario (NAM / IMAGE): ten a mano los archivos originales.
- [ ] Ajustes globales: no se leen por MIDI. Fotografía GLOBAL SETTING (Input Trim,
      Output Mode, Global EQ, Display, MIDI, Other) y guarda las fotos aquí.
- [ ] Cierra NUX Audio antes de usar el MCP de nuevo (toma los puertos MIDI).

## Después de actualizar

1. Factory Reset (GLOBAL SETTING > SYSTEM) y calibrar EXP, como dice la guía de NUX.
2. `nux-mg50 firmware-check` (NUX Audio cerrado): respaldo nuevo y lista de lo que cambió.
3. Reponer los presets propios desde NUX Audio (Import Preset) o, slot por slot, con
   `nux_pedal_restore_slot` usando `{backup}`. Siempre con OK explícito.
4. Volver a cargar los IRs de usuario de la lista y repasar los globales con las fotos.
"""


def _folder_root(create: bool = True) -> Path:
    from .pedal_tools import backup_dir

    root = backup_dir(create=create) / FOLDER
    if create:
        root.mkdir(parents=True, exist_ok=True)
    return root


def _new_folder() -> Path:
    root = _folder_root()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for n in range(1, 100):
        path = root / (f"antes_{stamp}" if n == 1 else f"antes_{stamp}_{n:02d}")
        try:
            path.mkdir()
        except FileExistsError:
            continue
        return path
    raise RuntimeError(f"no free folder name in {root}")


def prepare(_rtmidi_module: Any = None) -> dict[str, Any]:
    """Read-only backup before a firmware update. Raises if the backup is incomplete."""
    from .pedal_tools import backup_all, backup_dir, list_user_amps, list_user_irs

    result = backup_all(_rtmidi_module=_rtmidi_module)
    if not result.get("complete"):
        raise RuntimeError(
            f"respaldo incompleto ({result.get('error')}); NO actualices el firmware. "
            f"Revisa el cable USB, cierra NUX Audio y vuelve a correr firmware-prep."
        )
    try:
        irs: dict[str, Any] = list_user_irs(_rtmidi_module=_rtmidi_module)
        ir_error = None
    except (OSError, RuntimeError, ValueError) as exc:  # backup is still useful
        irs, ir_error = {"loaded": [], "empty": []}, str(exc)
    try:
        amps: dict[str, Any] = list_user_amps(_rtmidi_module=_rtmidi_module)
        amp_error = None
    except (OSError, RuntimeError, ValueError) as exc:  # backup is still useful
        amps, amp_error = {"amps": []}, str(exc)
    folder = _new_folder()
    shutil.copy2(backup_dir() / result["file"], folder / result["file"])
    (folder / "irs.json").write_text(
        json.dumps({**irs, "error": ir_error}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (folder / "amps.json").write_text(
        json.dumps({**amps, "error": amp_error}, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    loaded = [f"{s['slot']} {s.get('name', '')}".strip() for s in irs.get("loaded", [])]
    loaded_amps = [f"{s['slot']:02d} {s.get('name', '')}".strip() for s in amps.get("amps", [])]
    state = {
        "kind": "firmware_prep",
        "made_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "backup": result["file"],
        "used": result["used"],
        "empty": result["empty"],
        "user_presets": result.get("user_presets", {}),
        "user_irs": loaded,
        "ir_error": ir_error,
        "user_amps": loaded_amps,
        "amp_error": amp_error,
    }
    (folder / STATE_FILE).write_text(
        json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    irs_text = ", ".join(loaded) if loaded else "ninguno"
    if ir_error:
        irs_text = f"no se pudieron leer ({ir_error})"
    amps_text = ", ".join(loaded_amps) if loaded_amps else "ninguno"
    if amp_error:
        amps_text = f"no se pudieron leer ({amp_error})"
    (folder / "LEEME.md").write_text(
        CHECKLIST.format(
            stamp=time.strftime("%Y-%m-%d %H:%M"),
            backup=result["file"],
            used=result["used"],
            empty=result["empty"],
            irs=irs_text,
            amps=amps_text,
        ),
        encoding="utf-8",
    )
    return {
        "ok": True,
        "folder": str(folder),
        "backup": result["file"],
        "used": result["used"],
        "empty": result["empty"],
        "user_presets": result.get("user_presets", {}),
        "user_irs": loaded,
        "ir_error": ir_error,
        "user_amps": loaded_amps,
        "amp_error": amp_error,
        "next": "Exporta también el .mg50AllPreset desde NUX Audio a esa carpeta "
        "(guarda los impulsos de los IRs) y fotografía los ajustes globales; ver LEEME.md.",
    }


def latest_prep() -> Path:
    """Newest firmware/antes_* folder that has a valid estado.json."""
    root = _folder_root(create=False)
    found = []
    if root.is_dir():
        for path in root.glob("antes_*"):
            try:
                state = json.loads((path / STATE_FILE).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(state, dict) and state.get("kind") == "firmware_prep":
                found.append((str(state.get("made_at", "")), path.name, path))
    if not found:
        raise RuntimeError(
            f"no hay respaldo previo al firmware en {root}; corre firmware-prep primero"
        )
    return max(found)[2]


def check(prep_folder: str | Path | None = None, _rtmidi_module: Any = None) -> dict[str, Any]:
    """After the update: new full backup (read only), compared with the pre-update one."""
    from .pedal_tools import backup_all, backup_dir, diff_backups, list_user_amps, list_user_irs

    folder = Path(prep_folder) if prep_folder else latest_prep()
    state = json.loads((folder / STATE_FILE).read_text(encoding="utf-8"))
    before = str(state.get("backup", ""))
    if Path(before).name != before or not before.endswith(".json"):
        raise ValueError(f"estado.json de {folder} no nombra un respaldo válido")
    if not (backup_dir(create=False) / before).is_file():
        # the copy in the prep folder is the same file; put it back where diff looks
        shutil.copy2(folder / before, backup_dir() / before)
    result = backup_all(_rtmidi_module=_rtmidi_module)
    if not result.get("complete"):
        raise RuntimeError(
            f"respaldo de después incompleto ({result.get('error')}): no se puede saber qué "
            "se perdió. Revisa el cable, cierra NUX Audio y REAPER y vuelve a correrlo."
        )
    diff = diff_backups(before, result["file"])
    try:
        now = list_user_irs(_rtmidi_module=_rtmidi_module)
        now_irs = [f"{s['slot']} {s.get('name', '')}".strip() for s in now.get("loaded", [])]
        missing_irs = [x for x in state.get("user_irs", []) if x not in now_irs]
        ir_error = None
        if state.get("ir_error"):
            missing_irs, ir_error = None, "sin lista previa de IRs (no se leyó antes)"
    except (OSError, RuntimeError, ValueError) as exc:
        now_irs, missing_irs, ir_error = None, None, str(exc)
    try:
        now_amps_data = list_user_amps(_rtmidi_module=_rtmidi_module)
        now_amps = [
            f"{s['slot']:02d} {s.get('name', '')}".strip() for s in now_amps_data.get("amps", [])
        ]
        if state.get("amp_error") or "user_amps" not in state:
            missing_amps, amp_error = None, "sin lista previa de User Amps (no se leyó antes)"
        else:
            missing_amps = [x for x in state.get("user_amps", []) if x not in now_amps]
            amp_error = None
    except (OSError, RuntimeError, ValueError) as exc:
        now_amps, missing_amps, amp_error = None, None, str(exc)
    user = state.get("user_presets", {})
    changed_user = [c for c in diff["changed"] if c["slot"] in user]
    return {
        "prep_folder": str(folder),
        "before": before,
        "after": result["file"],
        "complete": result.get("complete"),
        "changed": len(diff["changed"]),
        "changed_user_presets": changed_user,
        "changed_slots": [c["slot"] for c in diff["changed"]],
        "user_irs_now": now_irs,
        "user_irs_missing": missing_irs,
        "ir_error": ir_error,
        "user_amps_now": now_amps,
        "user_amps_missing": missing_amps,
        "amp_error": amp_error,
        "note": "Para reponer un preset propio: nux_pedal_restore_slot con el archivo "
        f"{before}, slot por slot y con OK explícito.",
    }
