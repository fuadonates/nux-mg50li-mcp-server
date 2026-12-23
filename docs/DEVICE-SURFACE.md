# Superficie de la MG-50Li

Hay dos superficies distintas y no cubren lo mismo:

## NUX Audio en macOS (controlador de Accesibilidad y `ToneSpec`)

Es la superficie del controlador de `driver.py` (`NuxAudioDriver`) y del esquema
`ToneSpec`, y sigue siendo el camino upstream para el `ToneSpec` completo. En Windows el
driver por defecto es `MidiDriver`: las tools heredadas (`nux_apply_*`, `nux_set_*`,
`nux_assign_stomp`, `nux_set_module`, `nux_set_control`) no escriben en la pedalera; a lo
sumo `nux_apply_tone` y `nux_apply_text` con `dry_run=true` devuelven el plan ordenado, y
sin `dry_run` fallan con `ProtocolNotVerified`. `nux_capabilities`, `nux_plan_tone` y
`nux-mg50 validate` validan contra el catálogo sin tocar nada en cualquier plataforma.

- routing: dos filas en serie, split paralelo A/B + merge y split A→OUT/B→XLR;
- S1/S2/S3, preset/nombre, volumen de preset ±12 dB de firmware 1.1.1 (`preset_volume_db`),
  tempo y asignaciones stomp;
- NG, CMP, EFX, AMP modeling y DeepImage (Image AMP), sección de potencia (`power amp`,
  `bias`/`cut`, `level`);
- IR mono/estéreo, micrófono/posición/distancia, cortes, nivel y pan;
- EQ de 6 bandas, Align y 10 bandas; delay, reverb, send/return, wah, modulación y P.L;
- ajustes globales: input trims, output mode, global EQ, display, brightness,
  parameter-follow, consola de salida/USB, MIDI y other;
- `preset_volume_db` viene de NUX Audio/firmware 1.1.1, **no del manual** (los manuales no
  mencionan Preset Volume ni ±12 dB; `PRES.` en la tabla de AMP es *presence*).

## USB-MIDI directo (Windows/CLI/tools `nux_pedal_*`)

El constructor USB-MIDI (`preset_builder.py`, `write-preset`/`preview-preset`) acepta
las claves de spec `slot`, `name`, `exp`, `exp2`, `ctrl`, `chain`, `branch_b`, `scenes` y
`preset_volume_db` (y `block`/`model`/`params`/`enabled` por bloque; cada escena admite
`off`, `on`, `params`, `models` y `preset_volume_db`). `preset_volume_db` es un entero de
-12 a 12 dB: el valor de arriba aplica a las tres escenas y el de cada escena lo pisa; se
escribe en el byte 342 de cada escena como `floor(50 + dB * 50 / 12)` (50 = 0 dB; verificado
en 89C el 2026-12-14: +3 → 62, +5 → 70, +6 → 75, byte 25 muestra -6 dB) y si se omite se
escribe 50. La lectura informa el dB entero redondeado por escena. **No** maneja: tempo,
stomp assignments ni las páginas de ajustes globales.

- Bloques por USB-MIDI: NG, CMP, EFX, AMP (modeling), IR, EQ, S/R, DLY, RVB, WAH, MOD,
  PL, DIV y MIX; `branch_b` soporta la rama B (copias `AMP2`, `IR2`...). WAH (tipo 10)
  y PL (tipo 12) son mapeos probables y emiten aviso.
- AMP modeling: el catálogo y el constructor exponen solo perillas de previo (en orden
  del manual y de bytes); `POWER AMP`, `BIAS`/`CUT` y el `LEVEL` de la sección de potencia
  no se editan por MIDI: el constructor copia esos bytes de la sección de potencia de un
  preset real de referencia.
- DeepImage (`IMG <nombre>`): solo lectura; `_writable_controls` rechaza escribir y
  `image_amp_controls` limita `PV 5150`, `XTC Blue` y `XTC Red` a `gain`/`volume` porque
  sus bytes no están confirmados.
- S/R Ch 2 (tipo 41 = `0x20 | 9`, modelo 1): escribible. La pedalera lo devuelve en los
  presets de fábrica 18B/60B "PAX METOFGOD" (deshabilitado, bytes `[1, 50, 50]`), conviviendo
  con un `S/R Ch 1` (tipo 9, modelo 0). `list_models`/`read_preset` lo muestran como
  `S/R Ch 2` con `mode`, `send 2`, `return 2`; en la pedalera real (89C, 2026-12-14) se
  verificó que el byte 0 es el modo (1 SERIAL / 0 BRANCH), el byte 1 el nivel SEND y el
  byte 2 el nivel RETURN (50 = 0 dB). NUX Audio muestra el bloque como S/R2 y las leyendas
  de perillas como SEND 1/RETURN 1. `CATALOG["S/R"]["models"]` y `MODELS["S/R"]` incluyen
  ambos modelos; el builder acepta `S/R Ch 2` solo en `branch_b` como continuación serial
  después de `S/R Ch 1` en `chain` (sin DIV/MIX), lo ubica en la posición 13 con flag de
  paralelo 0 y default mode=1; rechaza `S/R Ch 2` en fila A, solo, repetido o en ruteo
  paralelo. `set_params`/`set_model`/`set_block_enabled`/`set_exp`/`set_ctrl` y las tools en
  vivo aceptan etiquetas de segunda copia con sufijo `2` (`S/R2`, `AMP2`, `IR2`, `DLY2`...).
  La edición live por CC de `S/R2` en la posición 13 se rechaza (CC64 verificado solo 0..10).
  Encender `S/R2` en hardware no está verificado y el builder avisa si se intenta.
- Volumen del preset en presets guardados: `nux_pedal_set_params` acepta
  `{"block": "PRESET", "param": "volume_db", "value": -3, "scenes": [1, 2]}` (o el alias
  `preset_volume_db`): entero -12..12 dB, escribe el byte 342 solo en esas escenas, respalda y
  verifica. `nux_pedal_read_preset` informa `preset_volume_db` por escena; la biblioteca y las
  exportaciones lo muestran; `spec-drift` lo reporta como diferencia "distinto" y `spec-sync`
  no lo modifica.
- IR: el constructor usa `cab, mic, position, level, low cut, high cut, pan`; los campos
  `mode` (mono/estéreo), `distance`, cabs L/R y `PICKUP` del catálogo/`ToneSpec` no están
  implementados por USB-MIDI. 60 IRs de fábrica (41 nombres en la tabla del manual, 42 en
  el catálogo con `Hiwa412+Fane` extra) y 60 de usuario (`U61`..`U120`).
- `set_global` envía por USB MIDI las órdenes de la lista oficial para
  `phones_volume`, `output_volume`, `xlr_volume`, `loop_volume`,
  `input_trim`, `lcd_brightness`, `footswitch_brightness` y los comandos fijos `tuner`,
  `bluetooth`, `mute_phones`, `mute_output`, `mute_xlr`, `comp1_on`. INPUT TRIM, brillo,
  volúmenes y silencios de PHONES, OUTPUT y XLR salen por canal 1 (verificado con el
  visor); `loop_volume`, `tuner`, `bluetooth` y `comp1_on` siguen por canal 16 sin
  probar. `set_global` no relee el resultado. El visor también
  permite seleccionar y releer el instrumento de INPUT TRIM, ajustar y releer el
  brillo del LCD y de los pulsadores, y controlar y confirmar los niveles y
  silencios de PHONES, OUTPUT y XLR mediante USB.
- Output Mode: **verificado en NUX Audio 1.1.7 (Settings, 2026-12-14)**: la UI muestra las
  9 opciones `Studio Direct(Line/Phones)` (sin espacio antes del paréntesis),
  `Combo 1x12 Return`, `Combo 1x12 Input`, `Combo 2x12 Return`, `Combo 2x12 Input`,
  `Stack 4x12 Return`, `Stack 4x12 Input`, `Bass Amp`, `Bass Amp (No Tweeter)`. El catálogo
  usa esas grafías; `Studio Direct (Line/Phones)` con espacio es alias
  (`OUTPUT_MODE_ALIASES`). Las antiguas `Combo Front/Rear` y `Stack Front/Rear` no existen
  en el manual ni en la UI y quedaron retiradas.
- Global EQ: **verificado en NUX Audio 1.1.7**: 7 bandas `100`, `200`, `500`, `1.2K`,
  `2.6K`, `6.4K`, `10K` + HPF (20Hz–1kHz, OFF), LPF (5Hz–20KHz, OFF) y LEVEL. La UI usa
  `200`, no `220`; el catálogo coincide. El texto del manual "10-band" no coincide con la
  pantalla (7 bandas + HPF + LPF + LEVEL).
- Global EQ: claves `enabled, hpf, 100, 200, 500, 1.2k, 2.6k, 6.4k, 10k, level, lpf,
  lpf_enabled`. El manual (pág. 8) dice "10-band" pero su captura muestra 7 bandas +
  HPF/LPF/LEVEL y etiqueta `220`; el driver/catálogo locales usan `200`. La discrepancia
  queda documentada en `PRESET-MAP.md` y sin inventar una octava banda; confirmar el
  nombre real en NUX Audio antes de cambiarlo.
- `other` incluye `language`, que no está en la lista del manual (pág. 10: S3, TAP,
  PHONES, PATCH ROLLING, PATCH TAIL); viene de una versión posterior de NUX Audio.

Cada escena explícita puede definir su propio `routing`, `modules`, `tempo_bpm` y estado
stomp en `ToneSpec` (superficie macOS). El catálogo se consulta con `nux_capabilities()`
y `nux_capabilities("AMP")`; los nombres desconocidos se aceptan con aviso de
compatibilidad hacia adelante.
