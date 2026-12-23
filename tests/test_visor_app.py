"""Lanzador de escritorio del visor e ícono. Sin MIDI, Edge ni accesos directos reales."""

import importlib
import re
import shutil
import struct
import subprocess
import zlib
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


@pytest.fixture
def icono(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return importlib.import_module("visor_icono")


def _pixels(blob: bytes) -> tuple[int, bytes]:
    assert blob[:8] == b"\x89PNG\r\n\x1a\n"
    width, height, depth, kind = struct.unpack(">IIBB", blob[16:26])
    assert (width, depth, kind) == (height, 8, 6)
    pos, data = 8, b""
    while pos < len(blob):
        (length,) = struct.unpack(">I", blob[pos : pos + 4])
        if blob[pos + 4 : pos + 8] == b"IDAT":
            data += blob[pos + 8 : pos + 8 + length]
        pos += 12 + length
    return width, zlib.decompress(data)


def test_ico_tiene_todos_los_tamanos_y_coincide_con_el_generador(icono):
    blob = (ROOT / "visor-3d" / "app" / "mg50li.ico").read_bytes()
    reserved, kind, count = struct.unpack("<HHH", blob[:6])
    assert (reserved, kind, count) == (0, 1, len(icono.SIZES))
    sizes = []
    for i in range(count):
        side, _, _, _, planes, bits, length, offset = struct.unpack(
            "<BBBBHHII", blob[6 + 16 * i : 22 + 16 * i]
        )
        width, pixels = _pixels(blob[offset : offset + length])
        assert (side or 256, planes, bits) == (width, 1, 32)
        sizes.append(width)
        if width <= 32:
            # Comparar píxeles y no bytes: zlib puede comprimir distinto según la plataforma.
            assert pixels == icono.render(width)
    assert tuple(sizes) == icono.SIZES


def test_favicon_coincide_con_el_ico(icono):
    width, pixels = _pixels((ROOT / "visor-3d" / "app" / "icono.png").read_bytes())
    assert width == icono.FAVICON
    assert pixels == icono.render(icono.FAVICON)


def test_lanzador_solo_local_con_control_y_solo_lectura_opcional():
    text = (SCRIPTS / "visor_app.ps1").read_text(encoding="utf-8-sig")
    assert "http://127.0.0.1:" in text
    assert "0.0.0.0" not in text
    lines = [s for line in text.splitlines() if "--control" in (s := line.strip()) and s[0] != "#"]
    assert lines == ['if ($Control) { $argumentos += "--control" }']
    assert "$Control = -not $SoloLectura" in text
    # Ni escritura ni guardado: solo el visor de lectura y el simulador.
    assert not re.search(r"nux_pedal_|set_global|write-preset|nux_mg50_mcp\.cli", text)


def test_instalador_apunta_al_lanzador_con_el_icono():
    text = (SCRIPTS / "instalar_visor_app.ps1").read_text(encoding="utf-8-sig")
    assert '"visor_app.ps1"' in text
    assert 'visor-3d\\app\\mg50li.ico"' in text
    assert "-WindowStyle Hidden" in text
    assert "--control" not in text and "-Control" not in text


@pytest.fixture
def live(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return importlib.import_module("visor_vivo")


def test_el_servidor_termina_sin_ventanas_y_espera_mientras_hay_alguna(live):
    reader = live.SharedReader(live.SlotIndex())
    reader.seen = 0.0
    now = [0.0]
    stopped = []
    server = SimpleNamespace(shutdown=lambda: stopped.append(now[0]))

    def sleep(_seconds):
        now[0] += 1.0
        reader.clients = 1 if 3 <= now[0] < 10 else 0
        if now[0] == 20:
            reader.seen = now[0]  # el lanzador consulta la página antes de abrir la ventana

    live.exit_when_idle(server, reader, 30, clock=lambda: now[0], sleep=sleep)
    assert stopped == [50.0]


def test_un_segundo_servidor_no_comparte_el_puerto(live):
    with (
        live.LocalServer(("127.0.0.1", 0), live.BaseHTTPRequestHandler) as first,
        pytest.raises(OSError),
    ):
        live.LocalServer(("127.0.0.1", first.server_port), live.BaseHTTPRequestHandler)


@pytest.mark.parametrize("control", [False, True])
def test_la_pagina_declara_el_modo_de_control(live, tmp_path, control):
    template = tmp_path / "MG-50Li.html"
    template.write_text('<main id="mg50"></main>', encoding="utf-8")
    handler = live.make_handler(live.SlotIndex(), template, control)
    page = SimpleNamespace(
        path="/",
        headers={"Host": "127.0.0.1:8765"},
        server=SimpleNamespace(server_address=("127.0.0.1", 8765)),
        wfile=BytesIO(),
        send_response=lambda code: None,
        send_header=lambda *args: None,
        end_headers=lambda: None,
    )
    handler.do_GET(page)
    mode = "true" if control else "false"
    assert f'data-live="true" data-control="{mode}"' in page.wfile.getvalue().decode()


@pytest.mark.parametrize("name", ["visor_app.ps1", "instalar_visor_app.ps1"])
def test_scripts_de_powershell_sin_errores_de_sintaxis(name):
    # En Windows importa Windows PowerShell 5.1, el que usan los accesos directos.
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if shell is None:
        pytest.skip("PowerShell no está instalado")
    path = str(SCRIPTS / name).replace("'", "''")
    command = (
        "$e = $null; [System.Management.Automation.Language.Parser]::ParseFile("
        f"'{path}', [ref]$null, [ref]$e) | Out-Null; $e.Count"
    )
    done = subprocess.run(
        [shell, "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert done.stdout.strip() == "0"
