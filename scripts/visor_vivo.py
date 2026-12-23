"""Visor de la MG-50Li en 127.0.0.1. Control transitorio opcional y sin guardado."""

from __future__ import annotations

import argparse
import json
import re
import secrets
import threading
import time
from collections import deque
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from visor_control import LIGHTS, MUTES, OUTPUTS, Commands, State, observe
from visor_respaldo import DIST, read_patch

from nux_mg50_mcp.midi.backup import CHAIN_SLOT_SIZE, TYPE_MASK, slot_label
from nux_mg50_mcp.midi.drift import _scenes_from_entry
from nux_mg50_mcp.midi.mg50_protocol import CHUNK, _Pedal
from nux_mg50_mcp.midi.parallel import _exp_places
from nux_mg50_mcp.midi.pedal_tools import _check_ports
from nux_mg50_mcp.midi.ports import list_ports
from nux_mg50_mcp.midi.preset_builder import CHAIN_BYTES, EXP_OFFSET, _slot_name

Scenes = dict[int, bytes]
OUTPUT_LABELS = {offset: name.upper() for name, offset in OUTPUTS.items()}
MUTE_LABELS = {offset: "MUTE " + name.upper() for name, offset in MUTES.items()}


def fingerprint(raw: Scenes) -> tuple[str, bytes]:
    return _slot_name(raw[1]), b"".join(raw[n][:CHAIN_BYTES] for n in (1, 2, 3))


class SlotIndex:
    """El comando 0C no identifica el banco. Nunca elegir entre copias idénticas."""

    def __init__(self, backup: dict[str, Any] | None = None) -> None:
        self.keys: dict[tuple[str, bytes], list[str]] = {}
        self.names: dict[str, list[str]] = {}
        self.labels: dict[str, str] = {}
        if backup is None:
            return
        if backup.get("kind") != "full" or backup.get("complete") is not True:
            raise ValueError("Se necesita un respaldo completo.")
        for i in range(297):
            slot = slot_label(i)
            data = _scenes_from_entry(backup["slots"].get(slot))
            if data is None:
                raise ValueError(f"Posición incompleta en el respaldo · {slot}")
            key = fingerprint(data)
            self.labels[slot] = key[0]
            self.keys.setdefault(key, []).append(slot)
            self.names.setdefault(key[0], []).append(slot)

    def identify(self, raw: Scenes) -> tuple[str, str]:
        key = fingerprint(raw)
        exact = self.keys.get(key, [])
        if len(exact) == 1:
            return exact[0], "match"
        names = self.names.get(key[0], [])
        if key[0] and len(names) == 1:
            return names[0], "name"
        return "???", "unknown"


def exp_value(data: bytes) -> int | None:
    """Valor actual del destino del EXP en el buffer: refleja la última posición del pedal
    o el valor guardado si todavía no se movió. Tampoco es un sensor de ángulo."""
    kind, model, control = data[EXP_OFFSET : EXP_OFFSET + 3]
    if (kind & TYPE_MASK) in (0, 15) or control >= CHAIN_SLOT_SIZE - 3:
        return None
    places = _exp_places(data, kind, model)
    if len(places) != 1:
        return None
    value = data[places[0] * CHAIN_SLOT_SIZE + 3 + control]
    return value if value <= 100 else None


def exp_change(before: bytes, now: bytes) -> int | None:
    """Solo un cambio en el destino asignado. No es la lectura de un sensor de ángulo."""
    assignment = now[EXP_OFFSET : EXP_OFFSET + 3]
    kind, model, control = assignment
    if (kind & TYPE_MASK) in (0, 15) or control >= CHAIN_SLOT_SIZE - 3:
        return None
    if assignment != before[EXP_OFFSET : EXP_OFFSET + 3]:
        return None
    places = _exp_places(now, kind, model)
    if len(places) != 1 or places != _exp_places(before, kind, model):
        return None
    pos = places[0] * CHAIN_SLOT_SIZE
    offset = pos + 3 + control
    if (
        now[pos : pos + 3] != before[pos : pos + 3]
        or now[offset] == before[offset]
        or now[offset] > 100
    ):
        return None
    return now[offset]


def changed_field(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    for row in ("a", "b"):
        if old[row] == new[row]:
            continue
        for i, fx in enumerate(new[row]):
            tag = {"block": fx["id"]}
            if i >= len(old[row]) or old[row][i]["id"] != fx["id"]:
                return {**tag, "label": "Cadena"}
            other = old[row][i]
            if fx["model"] != other["model"]:
                return {**tag, "label": fx["model"]}
            if fx["on"] != other["on"]:
                return {**tag, "label": "ON" if fx["on"] else "BYPASS"}
            for k, v in fx["params"].items():
                if other["params"].get(k) != v:
                    return {**tag, "param": k, "label": f"{k} {v}"}
        return {"label": "Cadena"}
    for field in ("volume", "target", "ctrl"):
        if old.get(field) != new.get(field):
            return {"label": f"{field} {new[field]}"}
    if old.get("assignments") != new.get("assignments"):
        return {"label": "CTRL / EXP"}
    return {}


def snapshot(raw: Scenes, last: Scenes | None, index: SlotIndex) -> dict[str, Any]:
    patch = read_patch(raw, 0)
    patch["slot"], match = index.identify(raw)
    result = {"patch": patch, "match": match, "exp_values": [exp_value(raw[n]) for n in (1, 2, 3)]}
    if last is None:
        return result
    old = read_patch(last, 0)
    if old["name"] != patch["name"]:
        result["change"] = {"label": "Preset"}
        return result
    changed = [i for i in range(3) if patch["scenes"][i] != old["scenes"][i]]
    if len(changed) == 1:
        i = changed[0]
        change = changed_field(old["scenes"][i], patch["scenes"][i])
        change["scene"] = i + 1
        exp = exp_change(last[i + 1], raw[i + 1])
        if exp is not None:
            change["exp"] = exp
        result["change"] = change
    elif changed:
        result["change"] = {"label": "Varias escenas"}
    return result


class PanelMonitor:
    """Historial limitado a la apertura actual de MIDI. No realiza consultas."""

    def __init__(self) -> None:
        self.session = secrets.token_hex(6)
        self.rows: deque[dict[str, Any]] = deque(maxlen=24)
        self.serial = 0
        self.hint: int | None = None
        self.pending: tuple[int, float] | None = None
        self.record: bytes | None = None

    def append(self, label: str, value: str) -> None:
        self.serial += 1
        self.rows.appendleft(
            {"id": self.serial, "time": time.strftime("%H:%M:%S"), "label": label, "value": value}
        )

    def on_control(self, status: int, cc: int, value: int) -> None:
        if status != 0xBF:
            return
        if cc == 93 and 0 <= value <= 2:
            self.hint = value + 1
        # El par recibido es evidencia separada de la relectura del registro.
        now = time.monotonic()
        if cc == 87 and self.pending and now - self.pending[1] <= 0.35:
            self.append("MIDI · canal 16", f"CC86 = {self.pending[0]} · CC87 = {value}")
        self.pending = (value, now) if cc == 86 else None

    def sample(self, record: bytes | None, previous: State | None, state: State) -> None:
        old, self.record = self.record, record
        if previous is None:
            return
        if previous.slot != state.slot:
            self.append("Preset", f"{slot_label(previous.slot)} → {slot_label(state.slot)}")
        if previous.scene != state.scene:
            self.append("Escena", f"S{previous.scene} → S{state.scene}")
        if old is None or record is None or old == record:
            return
        for i, (before, after) in enumerate(zip(old, record, strict=True)):
            if before == after:
                continue
            label = f"Sin identificar · byte {i}"
            if i == 1 and max(before, after) <= 5:
                label = "Instrumento"
                before, after = before + 1, after + 1
            elif i == 37 and max(before, after) <= 10:
                label = "Brillo LCD"
            elif i == 38 and max(before, after) <= 4:
                label = "Brillo LED"
            elif i in OUTPUT_LABELS and max(before, after) <= 100:
                label = OUTPUT_LABELS[i]
            elif i in MUTE_LABELS and max(before, after) <= 1:
                self.append(MUTE_LABELS[i], "ON" if after else "OFF")
                continue
            self.append(label, f"{before} → {after}")


def check_device() -> None:
    # No abrir otros modelos NUX que comparten el fabricante. Evitar tasklist en espera.
    ports = list_ports()
    for key in ("nux_input", "nux_output"):
        if not re.search(r"\bMG[ _-]?50(?:[ _-]?Li)?\b", ports[key] or "", re.IGNORECASE):
            raise RuntimeError("MG-50Li no disponible")
    _check_ports()


class PresetCatalog:
    """Una pasada de solo lectura por conexión, compartida entre ventanas."""

    def __init__(self, index: SlotIndex) -> None:
        self.names: dict[str, str] = {}
        self.backup = dict(index.labels)
        self.pending = deque(range(297))
        self.failed: set[int] = set()
        self.published = -1

    def poll(self, pedal: Any, commands: Commands | None) -> dict[str, Any] | None:
        read = getattr(pedal, "read_preset_tail", None)
        if read is None:
            self.pending.clear()
        # Publicar el panel primero. Luego intercalar hasta tres consultas por ciclo.
        if self.published >= 0:
            for _ in range(3):
                if not self.pending or (commands and not commands.queue.empty()):
                    break
                i = self.pending.popleft()
                try:
                    tail = read(i)
                except (TimeoutError, RuntimeError):
                    if i not in self.failed:
                        self.pending.append(i)
                        self.failed.add(i)
                    break
                slot = slot_label(i)
                self.names[slot] = _slot_name(bytes(2 * CHUNK) + tail)
                self.backup.pop(slot, None)
        remaining = len(self.pending)
        if self.published >= 0 and (
            remaining == self.published or (remaining and self.published - remaining < 30)
        ):
            return None
        self.published = remaining
        return {"names": dict(self.names), "backup": dict(self.backup), "pending": remaining}


def frames(
    index: SlotIndex,
    interval: float = 0.08,
    pedal_factory: Any = _Pedal,
    *,
    stop: threading.Event | None = None,
    commands: Commands | None = None,
) -> Iterator[dict[str, Any]]:
    count = 0
    wait = stop.wait if stop is not None else time.sleep
    while True:
        try:
            check_device()
            previous = None
            revision = ""
            sent = 0.0
            with pedal_factory(timeout=0.6) as pedal:
                monitor = PanelMonitor()
                catalog = PresetCatalog(index)
                published = 0
                pedal.on_control = monitor.on_control
                while True:
                    start = time.monotonic()
                    state = observe(pedal)
                    if commands and previous is not None and not (stop and stop.is_set()):
                        state = commands.process(
                            pedal, state, revision if state == previous else ""
                        )
                    names = catalog.poll(pedal, commands) if commands else None
                    end = time.monotonic()
                    count += 1
                    monitor.sample(getattr(pedal, "last_settings", None), previous, state)
                    changed = state != previous or monitor.hint is not None
                    if names or changed or published != monitor.serial or end - sent >= 0.6:
                        data: dict[str, Any] = {}
                        if changed:
                            revision = secrets.token_hex(12)
                            old = (
                                previous.raw
                                if previous is not None and previous.slot == state.slot
                                else None
                            )
                            data = snapshot(state.raw, old, index)
                            data["match"] = "panel"
                            data["patch"]["slot"] = slot_label(state.slot)
                            data["activeScene"] = state.scene
                            data["instrument"] = state.instrument
                            data["levels"] = (
                                dict(zip(OUTPUTS, state.levels, strict=True))
                                if state.levels
                                else None
                            )
                            data["mutes"] = (
                                dict(zip(MUTES, state.mutes, strict=True))
                                if state.mutes is not None
                                else None
                            )
                            data["brightness"] = (
                                dict(zip(LIGHTS, state.brightness, strict=True))
                                if state.brightness
                                else None
                            )
                            data["control"] = commands is not None
                            data["revision"] = revision
                            if (
                                previous is not None
                                and previous.slot == state.slot
                                and previous.scene != state.scene
                            ):
                                data["change"] = {
                                    "label": "Escena MIDI"
                                    if monitor.hint == state.scene
                                    else "Escena"
                                }
                            elif (change := data.get("change")) and change.get("label"):
                                monitor.append(change.get("block", "Edición"), change["label"])
                            monitor.hint = None
                        if names:
                            data["catalog"] = names
                        if changed or published != monitor.serial:
                            data["activity"] = {
                                "session": monitor.session,
                                "rows": list(monitor.rows),
                            }
                            published = monitor.serial
                        yield {
                            **data,
                            "reads": count,
                            "ms": round((end - start) * 1000),
                            "online": True,
                        }
                        sent = end
                    previous = state
                    if wait(max(0.01, interval - (time.monotonic() - start))):
                        return
        except (RuntimeError, OSError, SystemError, ValueError) as exc:
            busy = "NUX Audio" in str(exc)
            yield {"online": False, "reason": "Puerto ocupado" if busy else "Sin respuesta MIDI"}
            if wait(1.5):
                return


class SharedReader:
    """Un lector MIDI para todas las ventanas, sin encolar datos obsoletos."""

    def __init__(self, index: SlotIndex, control: bool = False) -> None:
        self.index = index
        self.commands = Commands() if control else None
        self.changed = threading.Condition()
        self.stop = threading.Event()
        self.clients = 0
        self.running = False
        self.version = 0
        self.full: dict[str, Any] = {}
        self.event: dict[str, Any] = {}
        self.seen = time.monotonic()  # última petición HTTP, para el cierre por inactividad

    def _read(self) -> None:
        stream = frames(self.index, stop=self.stop, commands=self.commands)
        try:
            for event in stream:
                with self.changed:
                    if not self.clients:
                        break
                    self.version += 1
                    self.event = event
                    # Los latidos llevan el contador pero omiten las tres escenas.
                    # Una pérdida de señal invalida por completo la última lectura.
                    if not event["online"]:
                        self.full = event
                    elif "patch" in event:
                        keep = {"catalog": self.full["catalog"]} if "catalog" in self.full else {}
                        self.full = {**keep, **event}
                    else:
                        self.full = {**self.full, **event}
                    self.changed.notify_all()
        finally:
            try:
                stream.close()
            finally:
                with self.changed:
                    self.running = False
                    self.full = self.event = {}
                    self.changed.notify_all()

    def subscribe(self) -> Iterator[dict[str, Any]]:
        with self.changed:
            # Si vuelve a abrirse durante el cierre, esperar a que se libere MIDI.
            self.changed.wait_for(lambda: not self.running or not self.stop.is_set())
            self.clients += 1
            seen = -1 if self.full else self.version
            if not self.running:
                self.stop.clear()
                self.running = True
                threading.Thread(target=self._read, name="visor-midi", daemon=True).start()
        try:
            while True:
                with self.changed:
                    self.changed.wait_for(
                        lambda last=seen: self.version != last or not self.running
                    )
                    if not self.running:
                        return
                    # Una ventana nueva o lenta necesita el estado completo.
                    event = self.event if self.version == seen + 1 else self.full
                    seen = self.version
                yield event
        finally:
            with self.changed:
                self.clients -= 1
                if not self.clients:
                    self.stop.set()


def make_handler(
    index: SlotIndex, template: Path, control: bool = False
) -> type[BaseHTTPRequestHandler]:
    reader = SharedReader(index, control)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def do_POST(self) -> None:
            host = f"127.0.0.1:{self.server.server_address[1]}"
            if (
                reader.commands is None
                or self.path != "/control"
                or self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or self.headers.get("Sec-Fetch-Site") != "same-origin"
                or self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding")
            ):
                self.send_error(403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= 16384:
                    raise ValueError
                command = json.loads(self.rfile.read(length))
                with reader.changed:
                    online = reader.clients and reader.full.get("online")
                if not online:
                    result = {"ok": False, "message": "Sin conexión USB activa"}
                else:
                    result = reader.commands.submit(command)
            except (ValueError, TypeError, OverflowError):
                self.send_error(400)
                return
            body = json.dumps(result).encode("ascii")
            self.send_response(200 if result["ok"] else 409)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            reader.seen = time.monotonic()
            host = f"127.0.0.1:{self.server.server_address[1]}"
            if (
                self.headers.get("Host") != host
                or self.headers.get("Origin", f"http://{host}") != f"http://{host}"
            ):
                self.send_error(403)
                return
            if self.path == "/":
                # data-control permite al lanzador no reutilizar un servidor con otro modo.
                mode = "true" if reader.commands is not None else "false"
                html = template.read_text(encoding="utf-8").replace(
                    '<main id="mg50">',
                    f'<main id="mg50" data-live="true" data-control="{mode}">',
                    1,
                )
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'",
                )
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path != "/events":
                self.send_error(404)
                return
            if (
                self.headers.get("Sec-Fetch-Site") != "same-origin"
                or self.headers.get("Accept") != "text/event-stream"
            ):
                self.send_error(403)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

            def emit(frame: dict[str, Any]) -> None:
                self.wfile.write(
                    b"data: " + json.dumps(frame, separators=(",", ":")).encode("ascii") + b"\n\n"
                )
                self.wfile.flush()

            stream = reader.subscribe()
            try:
                for event in stream:
                    emit(event)
            except (BrokenPipeError, ConnectionError, OSError):
                pass
            finally:
                stream.close()

    Handler.reader = reader  # type: ignore[attr-defined]
    return Handler


class LocalServer(ThreadingHTTPServer):
    # En Windows SO_REUSEADDR deja que dos visores compartan el puerto y compitan por el MIDI.
    allow_reuse_address = False


def exit_when_idle(
    server: Any,
    reader: SharedReader,
    seconds: float,
    clock: Any = time.monotonic,
    sleep: Any = time.sleep,
) -> None:
    """Cerrar el servidor tras `seconds` sin ventanas conectadas. El MIDI ya quedó libre."""
    last = clock()
    while True:
        sleep(1.0)
        with reader.changed:
            busy = reader.clients > 0
        now = clock()
        # Una ventana que recién abre la página todavía no se suscribió a /events.
        last = max(last, reader.seen)
        if busy:
            last = now
        elif now - last >= seconds:
            server.shutdown()
            return


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--respaldo", type=Path, help="JSON completo para inferir el slot por contenido"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--control",
        action="store_true",
        help="Habilitar cambios en vivo por MIDI sin guardar en memoria",
    )
    parser.add_argument(
        "--salir-sin-clientes",
        type=float,
        metavar="SEGUNDOS",
        help="Terminar tras ese tiempo sin ninguna ventana conectada",
    )
    args = parser.parse_args()
    template = DIST / "MG-50Li.html"
    if not template.is_file():
        parser.error("Compilá el visor con npm run build.")
    index = SlotIndex(
        json.loads(args.respaldo.read_text(encoding="utf-8-sig")) if args.respaldo else None
    )
    handler = make_handler(index, template, args.control)
    with LocalServer(("127.0.0.1", args.port), handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        if args.salir_sin_clientes:
            threading.Thread(
                target=exit_when_idle,
                args=(server, handler.reader, args.salir_sin_clientes),  # type: ignore[attr-defined]
                name="visor-inactivo",
                daemon=True,
            ).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
