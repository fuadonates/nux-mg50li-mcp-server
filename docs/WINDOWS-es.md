# MG-50Li en Windows

Este fork controla la NUX MG-50Li por USB MIDI directo, sin NUX Audio: lee y escribe
presets, ordena bancos, carga IRs de usuario, mide niveles y gate por REAMP, respalda
solo y arma setlists. Qué pedirle a tu cliente MCP y con qué herramienta:
[GUIA-RAPIDA-es.md](GUIA-RAPIDA-es.md). Protocolo verificado:
[PROTOCOL-MG50LI.md](PROTOCOL-MG50LI.md).

## 1. Instalar (una vez)

En PowerShell:

```powershell
winget install --id=astral-sh.uv -e
cd $HOME\dev\nux-mg50li
git clone https://github.com/fuadonates/nux-mg50li-mcp-server.git mcp
cd mcp
uv sync --extra midi --python 3.12
```

Python 3.12 es obligatorio: `python-rtmidi` solo publica binarios Windows hasta 3.12.

## 2. Comprobar el puerto MIDI

La pedalera tiene **dos puertos USB-C**: uno marcado para el módulo Bluetooth **NBT-1**
y otro **USB-C** para conectar a la computadora (audio/MIDI). Para el MCP usa el puerto
de la computadora, no el del NBT-1. El NBT-1 viene incluido para audio Bluetooth y la
app móvil, pero el MCP no controla el módulo Bluetooth ni la app móvil; además, NUX
Audio debe estar cerrado mientras el MCP usa los puertos MIDI.

Con la MG-50Li conectada por el USB-C de la computadora y **NUX Audio cerrado**:

```powershell
uv run nux-mg50 doctor
uv run nux-mg50 ports
uv run nux-mg50 listen --seconds 15   # mientras tanto, cambia de preset y pisa switches
```

## 3. Inspeccionar un respaldo de NUX Audio (solo lectura)

```powershell
uv run nux-mg50 inspect-file ..\respaldo\2026-12-10_fwV1.0.8_mg50AllPreset.mg50AllPreset > ..\notas\inspeccion_respaldo.json
```

## 3b. Leer el respaldo preset por preset (solo lectura)

```powershell
$R = "..\respaldo\2026-12-10_fwV1.0.8_mg50AllPreset.mg50AllPreset"
uv run nux-mg50 list-presets $R            # slots usados, nombre y hash
uv run nux-mg50 list-presets $R --all      # incluye los "USER'S EMPTY"
uv run nux-mg50 show-preset $R 01A         # bytes de un preset
uv run nux-mg50 diff-presets $R 01A 01B    # qué bytes cambian entre dos presets
uv run nux-mg50 diff-steps ..\respaldo\mapeo\paso00.mg50AllPreset ..\respaldo\mapeo\paso01.mg50AllPreset --slot 89C
uv run nux-mg50 export-presets $R ..\presets\json\2026-12-10   # carpeta nueva
```

Nada de esto toca la pedalera ni modifica el respaldo. `export-presets` se niega a
escribir en una carpeta que ya tenga archivos. Las etiquetas 01A..99C suponen que los
bloques están en orden 01A, 01B, 01C, 02A...; compara con la pantalla para confirmarlo.
Para mapear parámetros: exporta un respaldo, cambia UN valor en NUX Audio, exporta
otro y usa `diff-presets viejo 01A 01A --other nuevo`.

## 4. Capturar lo que NUX Audio le dice a la pedalera (investigación)

1. Instala Wireshark marcando **USBPcap** (pide reiniciar).
2. Abre Wireshark, elige la interfaz donde está la pedalera (en este PC es `USBPcap2`;
   `USBPcapCMD.exe --extcap-config --extcap-interface \\.\USBPcapN` lista los
   dispositivos de cada una) y empieza a grabar.
3. Abre NUX Audio y, anotando la hora aproximada de cada paso:
   1. espera a que termine de conectar (lectura inicial);
   2. selecciona el preset 01A, luego 01B;
   3. en 01B cambia GAIN del AMP de su valor a 50;
   4. apaga y prende el bloque DLY;
   5. cambia a escena S2;
   6. (opcional) guarda en un slot vacío que tú elijas, por ejemplo 99C.
4. Detén la captura y guárdala como `..\respaldo\capturas\2026-12-xx_nuxaudio.pcapng`.
5. Decodifica:

```powershell
uv run nux-mg50 analyze-capture ..\respaldo\capturas\2026-12-xx_nuxaudio.pcapng > ..\notas\captura.json
```

## 5. Conectar a un cliente MCP

Ejemplo de configuración JSON estándar para clientes MCP stdio:

```json
{
  "mcpServers": {
    "nux-mg50": {
      "command": "uv",
      "args": ["--directory", "C:\\dev\\nux-mg50li\\mcp",
               "run", "--python", "3.12", "nux-mg50-mcp"],
      "env": {
        "NUX_DRIVER": "midi",
        "NUX_BACKUP_DIR": "C:\\dev\\nux-mg50li\\respaldo\\mcp",
        "NUX_REFERENCE_BACKUP": "C:\\ruta\\a\\tu\\respaldo.mg50AllPreset"
      }
    }
  }
}
```

Reinicia tu cliente MCP cada vez que actualices el código. La lista de
herramientas, con ejemplos de qué pedir, está en [GUIA-RAPIDA-es.md](GUIA-RAPIDA-es.md).

`NUX_REFERENCE_BACKUP` es un `.mg50AllPreset` exportado de NUX Audio: de ahí se copian
los bytes que el manual no documenta al escribir presets nuevos. El spec de un preset
acepta además `ctrl` (TAP, SCENE, NONE o un bloque, para el CTRL de la pedalera o los
externos), `exp2` (pedal de expresión externo, formato inferido), otro modelo por
escena (`"models"` dentro de una escena), el bloque S/R (`mode` 0 branch o 1 serial,
send y return con 50 = 0 dB) y ruteo paralelo (`DIV` y `MIX` en la cadena y la rama B
en `branch_b`). Ejemplos reales en `presets/specs`.

## Reglas de seguridad

- NUX Audio cerrado mientras el MCP usa el puerto MIDI (las herramientas se niegan si
  está abierto).
- Cada escritura de un preset guarda antes lo que tenía el slot en `NUX_BACKUP_DIR` y
  relee después para verificar. Excepciones: los globales (la pedalera no confirma) y
  los IRs de usuario (solo se guarda el nombre del IR anterior). `nux_pedal_list_backups` y `nux_pedal_restore_slot` la deshacen.
- Los presets nuevos solo se escriben en slots vacíos. Cambiar o borrar uno ocupado
  exige su nombre exacto (`expect_name`) y tu confirmación, salvo
  `nux_pedal_restore_slot`, que respalda lo que había antes de escribir.
- Configura tu cliente MCP para pedir permiso antes de cada herramienta que escribe.
- Pruebas en el slot 89C.
- REAPER: `reaper/nux_marcadores_a_midi.lua` convierte marcadores como "90A", "90A S2"
  o "S3" en cambios de preset y escena en una pista "NUX MIDI" (instrucciones al
  inicio del archivo).

## Setlist por canción

Para cada canción das el preset y qué escena va en cada parte (intro, verso, coro).
`nux_setlist_plan` devuelve cómo llegar desde la canción anterior (UP/DOWN y switch),
qué apaga o cambia cada escena y avisos (nombre distinto, slot vacío, slot de prueba).
`nux_setlist_sheet` además escribe una hoja imprimible `setlist.html` (A4; se imprime
o se guarda como PDF desde el navegador) `setlist.md` y `setlist.json` en una carpeta nueva `setlist_...` dentro de
`NUX_BACKUP_DIR\setlists`.
Solo leen archivos: los respaldos completos (lo que tiene la pedalera) o, si no hay,
los specs del repo. Ejemplo: `examples/setlist-ejemplo.json`. Por consola:

```powershell
uv run nux-mg50 setlist examples\setlist-ejemplo.json --sheet
```

Si quieres que los presets del setlist queden en slots seguidos, pasa la lista
`arrange_presets` del plan a `nux_pedal_arrange_setlist` (primero en `dry_run`).

## Revisar la salud de los presets

`nux-mg50 health` (solo lectura, de los respaldos completos; no toca la pedalera) revisa
cada slot usado y avisa lo que puede fallar en vivo: S/R encendido sin loop, EFX o
bloques encendidos que no dejan pasar señal, volumen de AMP/IR en extremos, escenas
sin bloque o sin AMP ni IR, CTRL/EXP apuntando a un bloque que no está, nombres
repetidos y presets idénticos salvo el nombre. Con `--first`/`--last` limita el rango y
con `--backup-file` elige un respaldo de `NUX_BACKUP_DIR`; `--json` imprime el detalle.
Pide `nux-mg50 backup-report` o `nux_pedal_backup_compare` antes para tener datos frescos.

## Buscar presets

`nux-mg50 find muff` (o `--model "Tape Echo"`, `--block DLY --scene 2 --state on`,
`--model U61`, `--slots 83A-99C`) busca en los presets de los respaldos completos por
texto, bloque, modelo o IR de usuario, escena y estado. Devuelve cada preset con los
bloques y valores que coinciden (por ejemplo, todos los presets que usan U61). Solo lee
archivos; no toca la pedalera. Desde MCP: `nux_find_presets`.

## Comparar el tono con una grabación

`nux-mg50 tone-compare referencia.wav --slot 91A --scene 1` (extra `levels`) pasa la
referencia y el preset (por REAMP, o `--recorded-file grabacion.wav` si ya grabaste el
preset) por las bandas del EQ de 6 bandas y una medida de dinámica. Devuelve la
diferencia por banda, consejos y, si la escena tiene EQ de 6 bandas, movimientos
aproximados para probar con `nux_pedal_live_param` antes de guardar con
`nux_pedal_set_params`. No guarda nada. `--reference-start` y `--reference-seconds`
eligen una parte de la referencia; `--di-file` usa tu toma seca para el REAMP.
`nux-mg50 tone-rank referencia.wav --top 5` ordena los clips ya grabados con
`nux_pedal_audition` (`NUX_BACKUP_DIR/audicion`) por su cercanía a la misma
referencia: `score_db` es la raíz del error cuadrático medio de las seis bandas (más
bajo = más cerca). Filtra con `--slots` y `--scenes`; los clips se comparan entre sí
cuando los grabaste con la misma señal seca.

## Nivelar el volumen entre presets

1. Instala el extra: `uv sync --extra midi --extra levels`.
2. Pon la pedalera en modo REAMP (perilla 4, perilla grande, SEL REAMP) y cierra NUX Audio y REAPER.
3. Pide a tu cliente MCP, por ejemplo: "nivela 85A y 85B a -20 LUFS" (un slot por llamada; continúa con los demás). La herramienta `nux_pedal_match_levels` pasa una toma de guitarra seca (tu WAV a 48 kHz o un riff sintético) por cada preset y escena, mide la sonoridad y ajusta primero el volumen del pedal de drive encendido, luego el LEVEL del IR y luego el master del amp hasta dejarla en el objetivo. Los cambios son en vivo y no se guardan.
4. El cliente MCP te muestra las propuestas; con tu OK las guarda con `nux_pedal_set_params` (con respaldo).
5. Al terminar vuelve la pedalera a modo NORMAL.

Objetivos sugeridos: ritmo -20 LUFS, limpio -21, lead -18, pads -22.
La herramienta acepta `targets` por escena (por ejemplo `{"1": -20, "2": -21,
"3": -18}`); las escenas que no estén en el mapa usan `target_lufs`.

En lote desde la consola: `uv run nux-mg50 level 83A-99C` (admite slots sueltos o rangos,
`--scenes`, `--target`, `--targets`, `--tolerance`, `--di-file`). Corre `match_levels` slot por slot,
mide y ajusta en vivo sin guardar, y deja en `NUX_BACKUP_DIR\nivelacion` un reporte
`nivelacion_<fecha>.md` y un `historial.json` con la evolución de LUFS por slot y escena.
Con `--apply` guarda las propuestas con `nux_pedal_set_params` (respaldo y verificación
por slot); revísalas antes con el reporte. Con `--out` elegís otra carpeta.
`--targets` acepta un JSON o un archivo JSON con objetivos por slot/escena, por ejemplo
`--targets '{"91C": {"1": -20, "2": -21, "3": -18}, "92A": -21}'` (o `{"91C:2": -21}`);
un número aplica a las tres escenas y las escenas no indicadas mantienen `--target`.

Después de nivelar o calibrar el gate, las specs de `presets/specs` pueden quedar
desalineadas solo en las perillas tuned. `nux-mg50 spec-sync [slots]` muestra el plan
(dry-run) y con `--apply` aplica esos valores a los JSON de las specs (solo archivos,
nunca la pedalera), conservando formato y orden. Las specs `distinto` o duplicadas del
mismo slot se omiten salvo `--include-distinct` / `--include-duplicates`. La misma
operación está en la tool MCP `nux_pedal_spec_sync` (`apply=True` para escribir).

## Calibrar el noise gate

Con la pedalera en REAMP, pide por ejemplo "calibra el gate de 90A". `nux_pedal_calibrate_gate` pasa ruido de pastilla (zumbido de 50 Hz y soplido, de humbucker `hb` o single coil `sc`) y un acorde que se apaga solo. Mide cuánto ruido queda en el silencio y cuánto de la cola del acorde corta el gate comparado con el gate apagado, y busca en vivo el SENS más bajo que deja el silencio bajo -65 dBFS; si el SENS guardado ya deja el silencio bajo -65 dBFS sin cortar la cola, lo deja como está. Si el preset ya es silencioso sin gate y el gate corta la cola, propone bajar SENS. No guarda nada: las propuestas se aplican con `nux_pedal_set_params` tras tu OK.

## Cargar IRs de usuario

Con NUX Audio cerrado, pide por ejemplo "carga `irs\cargados\mi_caja.wav` en U63 con nombre
MI CAJA". `nux_pedal_load_user_ir` necesita un WAV de 48 kHz (PCM 16/24/32 bit o float) y
usa sus primeras 2048 muestras, como NUX Audio. Ese formato y las primeras 2048 muestras
se tomaron de la captura 04 y de `midi/user_ir.py`; los manuales oficiales no publican el
formato WAV de los IRs de usuario (solo declaran 60 IRs de fábrica y 60 de usuario: manual
en inglés pág. 13, guía rápida en español pág. 9; la tabla de parámetros, págs. 17-18,
lista 41 IRs de fábrica con nombre frente a 42 nombres en el catálogo del código).
Un slot con IR solo se reemplaza si pasas
`expect_name` con su nombre actual; el impulso anterior no se puede leer por MIDI, así que
solo se guarda su nombre (`ir_U63_*.json` en la carpeta de respaldos). `nux_pedal_list_user_irs`
muestra qué slots U61..U120 están ocupados. Después elige el IR en el bloque IR del preset.
Antes de cargar, `uv run nux-mg50 ir-info archivo.wav` revisa el WAV sin abrir MIDI
(tasa, canales, muestras usadas, ms y pico) con la misma validación que la carga.
Para capturas `.nam` (que se importan desde NUX IMAGE), `uv run nux-mg50 nam-info archivo.nam`
(o una carpeta con `--recursive`) valida sin abrir MIDI que sea A2-Lite a 48 kHz.
En MCP usa `nux_ir_info` o `nux_nam_info` con una lista `paths` y, si quieres
incluir subcarpetas, `recursive: true`. Ambas consultas son de solo lectura.
Los 30 User Amps se listan por nombre con `nux_pedal_list_user_amps` (o
`uv run nux-mg50 list-user-amps`): solo lectura de los nombres; sus parámetros no se
interpretan ni se escriben. El manual declara 30 User Amps (pág. 13; guía rápida pág. 9) y
describe `.image`, `.deepimage` (2 a 6 `.image`) y NAM mediante NUX IMAGE (págs. 11-12),
pero no documenta comandos MIDI ni bytes para leerlos o cargarlos.

En un spec, un IR de usuario se pide como modelo `"U61"` a `"U120"` (en el preset se guarda
como gabinete 60 a 119, igual que los presets de fábrica 14B y 15A). Cada escena puede usar
otro gabinete con `"models"`, como hacen 56 presets de fábrica. Ejemplo:
`presets/specs/89C_test_ac30_ir.json` (S1 gabinete interno AC30+AlnicoBlue, S2 U61, S3 U63)
para comparar a oído cambiando de escena.

## Probar el ruteo paralelo (DIV y MIX)

- `nux_pedal_measure_parallel`: con la pedalera en REAMP, mide un preset paralelo tal como
  está guardado y luego con los CC de la tabla MIDI oficial: CC14 = 60 solo rama A, 61 solo
  rama B, 62 ambas; CC15/CC16 = nivel A/B del DIV. Dice si la pedalera los sigue. Todo es en
  vivo: al final recarga el preset guardado.
- `nux_pedal_watch_exp`: lee el edit buffer durante unos segundos mientras mueves el pedal
  EXP de talón a punta y muestra los valores que toma el control asignado (por ejemplo DIV
  nivel B en 89C TEST JC AC). Si no cambia nada, la prueba queda a oído.

## Probar el script de REAPER

Probado en REAPER 7.86 el 2026-12-13: los cambios de preset y escena llegan a tiempo.

1. Cierra NUX Audio. Una sola vez en REAPER (Ctrl+P):
   - Audio > MIDI Outputs: doble clic en "NUX MG-50 MIDI OUT", marca "Enable output to
     this device" y "Do not send reset messages".
   - Audio > Playback: en "Reset MIDI CC/Pitch on" desmarca playback start, playback stop
     y playback loop/skip. Si quedan marcados, REAPER manda CC84 y CC85 en 0 al dar play
     o al parar y la pedalera salta a 01A.
2. Crea una pista "NUX MIDI" con salida MIDI por hardware a la NUX, todos los canales
   (botón de ruteo, "MIDI Hardware Output").
3. Marcadores de prueba: `85A` en 2 s, `89C S2` en 5 s, `S3` en 8 s. Ejecuta el script
   (Actions > Show action list > New action > Load ReaScript, selecciónalo y Run).
4. Reproduce: la pedalera debe ir a 85A, luego a 89C S2 y luego a S3. Con REAPER abierto
   el MCP igual puede leer la pedalera (`nux_pedal_active_preset`).

El script se prueba sin REAPER en `tests/test_reaper_script.py`, con una API de REAPER
simulada en Lua (necesita `lua5.4`; CI lo instala).

## Respaldo automático al conectar la pedalera

`nux-mg50 auto-backup` hace un respaldo completo (solo lectura, unos 7 s) y deja en la
carpeta de respaldos `cambios_<fecha>.md` con lo que cambió desde el respaldo completo
anterior, slot por slot y escena por escena (por ejemplo `escena 1, NG sens: 20 -> 30`).
Con `--watch` se queda vigilando: respalda una vez cada vez que la pedalera aparece por USB
y, si NUX Audio tiene tomado el puerto, lo reintenta cada 15 s. Nunca escribe en la
pedalera. Lo que hace queda en `auto_respaldo.log`. Después de cada respaldo rehace
`reporte_respaldos.html` (y `.md`): día por día, cada respaldo con lo que cambió y cada
escritura hecha desde el MCP. Ábrelo con doble clic; `nux-mg50 backup-report` lo rehace
a pedido.

Tras actualizar el código del MCP, reinicia la tarea para que el vigilante use el
código nuevo: `Stop-ScheduledTask "NUX MG-50Li respaldo automatico"` y luego
`Start-ScheduledTask "NUX MG-50Li respaldo automatico"`.

Para que arranque solo al iniciar sesión (sin administrador):

```powershell
cd C:\dev\nux-mg50li\mcp
powershell -ExecutionPolicy Bypass -File scripts\instalar_respaldo_auto.ps1
```

Para quitarlo: el mismo comando con `-Quitar`. Usa el venv del MCP tal cual (`uv run
--no-sync`). Si el cliente MCP está usando la pedalera justo en el momento en que la conectas,
uno de los dos puede encontrar el puerto ocupado; el vigilante lo reintenta solo.

## Antes y después de actualizar el firmware

La actualización de firmware borra presets, globales e IRs de usuario. El script hace el
respaldo primero y no abre el actualizador si el respaldo falla o queda incompleto:

```powershell
cd C:\dev\nux-mg50li\mcp
powershell -ExecutionPolicy Bypass -File scripts\actualizar_firmware.ps1
```

1. `nux-mg50 firmware-prep` (solo lectura): respaldo completo 01A..99C, nombres de los IRs
   U61..U120 y de los 30 User Amps, y una carpeta `respaldo\mcp\firmware\antes_<fecha>\`
   con la copia, `irs.json`, `amps.json`, `estado.json` y `LEEME.md`.
2. Te pide lo que el MIDI no lee: exportar el `.mg50AllPreset` desde NUX Audio a esa
   carpeta (guarda los impulsos de los IRs) y fotos de GLOBAL SETTING. Escribe `LISTO`.
3. Abre `NUX Device Updater.exe` (lo busca en `Documentos\nux-mg-50li\firmware`, o pásalo
   con `-Updater`). El modo DFU se pone a mano: A + B al encender.

Después: Factory Reset, calibrar EXP y `scripts\actualizar_firmware.ps1 -Revisar`
(`nux-mg50 firmware-check`), que hace un respaldo nuevo y dice qué slots cambiaron, cuáles
de tus presets se perdieron y qué IRs faltan. Reponer es aparte y siempre con tu OK. Desde
tu cliente MCP: `nux_pedal_firmware_prep` y `nux_pedal_firmware_check`.

Para reponer todos los presets de una vez desde un respaldo JSON completo (el de
`firmware-prep` o cualquier `full_...json` de `NUX_BACKUP_DIR`), con la pedalera conectada
y NUX Audio cerrado: `uv run nux-mg50 restore-all --from <archivo.json>` muestra el plan sin
escribir; `--apply` escribe solo los slots que difieren, respalda antes lo que tenía cada
uno y verifica cada escritura. Los slots que ya coinciden, los vacíos del respaldo y los que
no están en él no se tocan. No restaura IRs de usuario ni ajustes globales: recárgalos desde
el `.mg50AllPreset` de NUX Audio o a mano (`irs\cargados` + `nux_pedal_load_user_ir`).

## Grabar en REAPER con la pedalera como interfaz

`reaper/plantilla_grabacion_mg50li.RPP` (48 kHz, ASIO NUX, buffer 128):

| Pista | Entrada | Notas |
| --- | --- | --- |
| GTR PROCESADA | IN 1/2 estéreo | armada, sin monitoreo de REAPER (escuchas la pedalera) |
| GTR DI | IN 3 mono | seca, para reamp; no va al master |
| REAMP | IN 1/2 estéreo | con la pedalera en USB REAMP |
| BATERIA | MIDI | MT Power Drum Kit 2 |
| REVERB BUS | envíos de 1 y 3 a -12 dB | Valhalla Supermassive al 100 % wet |
| NUX MIDI | salida MIDI a la pedalera | para `nux_marcadores_a_midi.lua` |

Una sola vez: abre el `.RPP`, cierra NUX Audio y corre `reaper/nux_preparar_plantilla.lua`
(Actions > Show action list > New action > Load ReaScript). Inserta los dos plugins,
deja el Mix de Supermassive al 100 %, apunta NUX MIDI al puerto de la pedalera y guarda
la plantilla como `MG-50Li grabacion.RPP` en ProjectTemplates. Para que todo proyecto
nuevo parta de ella: Preferences > Project > Default project template. Después de correr
el script, el proyecto abierto es la plantilla misma: ciérralo y abre uno nuevo. Con
REAPER abierto y la salida MIDI de la pedalera activa, el MCP sigue leyendo y cambiando
presets (probado el 2026-12-13), pero no le des play en REAPER mientras el MCP escribe en
la pedalera. Los proyectos van en `Music\REAPER`, fuera de OneDrive (Preferences > Paths).

## CI local (sin GitHub Actions)

GitHub Actions de esta cuenta está bloqueado por facturación. `scripts/ci_local.py` corre
lo mismo que el workflow (ruff, formato, pytest, compileall y build, con Python 3.11 y
3.12) en el PC o en el entorno de CI, sin minutos de GitHub:

```powershell
uv run --no-project python scripts\ci_local.py              # revisar
uv run --no-project python scripts\ci_local.py --publicar   # y marcar el commit en GitHub
uv run --no-project python scripts\ci_local.py --instalar-hook  # antes de cada git push
```

`--publicar` deja el estado `ci-local` (verde o rojo) en el commit, visible en el PR igual
que un check de Actions. Solo publica si no hay cambios sin commit y el commit ya está en
GitHub. El job del puente de macOS no se puede correr aquí.
