# Desarrollo de NUX MG-50Li MCP

Respondé en español. Revisá `git status -sb` y los cambios locales antes de editar.
Mantené la terminología y el idioma del archivo que estés cambiando.

## Control de versiones

Para cada cambio independiente partí de `main` actualizada y creá una rama
`astra/<descripcion-breve>`. Revisá el diff, ejecutá las pruebas pertinentes y
hacé commits acotados. Publicá la rama en `origin` y abrí un PR hacia `main`.
Fusioná con un commit de merge para conservar la historia. Verificá la rama
remota y actualizá la copia de desarrollo con avance rápido antes de continuar.
Si la CI no llega a ejecutarse, documentá el motivo y qué se verificó localmente.

## Entorno de desarrollo

Desde la raíz del clon, en PowerShell, estas dos líneas preparan el entorno
aislado. En particular, evitá reutilizar un `UV_PROJECT_ENVIRONMENT` global.

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv"
uv sync --locked --python 3.12 --extra dev --extra levels
```

- Prueba puntual de comunicación MCP sin hardware con
  `uv run --no-sync pytest tests/test_server.py`. Para el servidor de desarrollo
  usá `NUX_DRIVER=mock` solo en su proceso. La CLI elige algunos drivers por sistema
  operativo y el modo mock no cubre todos sus subcomandos.
- Ejecutá `uv run --no-sync pytest -rs` sin fijar `NUX_DRIVER=mock` para toda la
  suite. Hay pruebas de escritura que inyectan un puerto MIDI simulado.
  Revisá los casos omitidos por falta de Lua o de capturas externas.
- Verificá `uv run --no-sync ruff check .` y `uv run --no-sync ruff format --check .`.
  Para replicar la CI de Python 3.11 y 3.12 y construir el paquete, usá
  `uv run --no-project python scripts/ci_local.py`. El puente Swift se verifica en macOS.

## Dónde cambiar cada cosa

- `src/nux_mg50_mcp/server.py` registra las herramientas MCP por stdio.
  `cli.py` expone la consola. Al cambiar argumentos o resultados revisá las dos
  entradas, `tests/test_cli_parity.py`, `tests/test_server.py` y la guía rápida.
- Para USB MIDI en Windows, empezá por `docs/WINDOWS-es.md` y `docs/ARCHITECTURE.md`.
  El transporte está en `midi/mg50_protocol.py`, la lectura en `midi/backup.py`,
  la construcción en `midi/preset_builder.py` y las operaciones en `midi/pedal_tools.py`.
  Consultá `docs/PROTOCOL-MG50LI.md` y `docs/PRESET-MAP.md` antes de tocar bytes.
- Distinguí `ToneSpec` del editor de macOS de las especificaciones MIDI en
  `presets/specs/`. Probá cambios en S1, S2 y S3 con datos sintéticos o capturas
  verificadas. Respaldá cada cambio de protocolo con su prueba de regresión.
- Para REAPER mantené los scripts en `reaper/` y sus simulaciones en `tests/reaper/`.
  Mantené el soporte de Python 3.11 y respetá la configuración de `pyproject.toml`.

## Pedalera y datos locales

El desarrollo habitual usa los extras `dev` y `levels` sin MIDI físico.
Para tareas de hardware seguí `docs/WINDOWS-es.md` y `CONTRIBUTING.md`.
Conservá la vista previa, el nombre exacto del slot ocupado, el respaldo previo
y la relectura de las tres escenas. Comprobá el destino y la autorización para
guardar. Los globales no tienen confirmación de lectura y un respaldo MIDI de IR
solo conserva el nombre. Mantené fuera de Git las capturas, exportaciones
personales, firmware, IR comerciales y credenciales.
