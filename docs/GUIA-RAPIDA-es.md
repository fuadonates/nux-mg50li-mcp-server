# Guía rápida del MCP de la MG-50Li

Qué pedirle a tu cliente MCP y qué herramienta usa. Todo por USB MIDI, con **NUX Audio
cerrado**. Las herramientas que dicen **guarda** escriben en la pedalera y el cliente MCP solo
las usa con tu OK. Las que cambian presets respaldan el slot antes y lo releen
después; las excepciones están anotadas abajo. El slot de prueba es
89C. Instalación y configuración del cliente MCP: [WINDOWS-es.md](WINDOWS-es.md).

## Leer y respaldar (no cambia nada)

| Pídele | Herramienta |
|---|---|
| "¿Qué tiene el preset 95B?" | `nux_pedal_read_preset` |
| "¿Qué preset está sonando?" | `nux_pedal_active_preset` |
| "Respalda todo" | `nux_pedal_backup_all` |
| "Respalda y dime qué cambió" | `nux_pedal_backup_compare` |
| "¿Qué cambió entre estos dos respaldos?" | `nux_pedal_diff_backups` |
| "Lista los respaldos de 89C" | `nux_pedal_list_backups` |
| "Exporta mis presets a archivos legibles" | `nux_pedal_export_presets` |
| "Actualiza la biblioteca de presets" | `nux_preset_library` |
| "¿Qué cambió esta semana en la pedalera?" (reporte día por día) | `nux_backup_report` |
| "¿Qué IRs de usuario tengo cargados?" | `nux_pedal_list_user_irs` |
| "¿Qué User Amps tengo cargados?" (solo nombres, sin escribir nada) | `nux_pedal_list_user_amps` |
| "Revisa mis presets: ¿alguno tiene el S/R prendido, bloques mudos o nombres repetidos?" | `nux_pedal_health` |
| "¿Qué modelos y perillas tiene el DLY?" | `nux_pedal_list_models` |
| "¿Qué presets usan Tape Echo, U61 o Muff Fuzz?" | `nux_find_presets` |
| "¿El catálogo de modelos y perillas calza con lo que hay guardado en mis respaldos?" | `nux_pedal_audit_catalog` |

`nux_find_presets` busca en los presets de los respaldos por texto libre (`query`),
bloque, modelo o IR de usuario, escena y estado encendido/apagado; devuelve cada preset
con los bloques y valores que coinciden. Solo lee archivos: no toca la pedalera.
| "Voy a actualizar el firmware, respalda todo" | `nux_pedal_firmware_prep` |
| "Ya actualicé, ¿qué se perdió?" | `nux_pedal_firmware_check` |

`nux_pedal_audit_catalog` (CLI: `uv run nux-mg50 audit-catalog`) audita el catálogo contra
los presets guardados en los respaldos completos más nuevos de `NUX_BACKUP_DIR` (o de
`--backup-file`), sin abrir MIDI ni tocar la pedalera. Revisa cada bloque de cada escena:
que el modelo exista en el catálogo de su bloque y que la cantidad de perillas declaradas
coincida con los parámetros con nombre que guarda el bloque. Devuelve un JSON o un informe
Markdown (`--json` para JSON) con hallazgos ubicados por archivo, slot, escena, bloque y
modelo, y un inventario de los modelos recién corregidos (`Die VH4`, `Vib King`,
`Fireman HBE`, `IMG TK Fal Rhythm`, `Blues Drv`, `Crunch`, `Touch Wah`, `U-Vibe`,
`Harmonist`, `S.C.F`) con cuántos bloques aparecen, cuántos calzan y cuántos no. Los bytes
que sobran después de las perillas con nombre (sección de potencia del AMP, bytes ocultos,
cola de DeepImage/IR, etc.) se cuentan como parámetros sin nombre solo a modo informativo,
no son hallazgos. Los DeepImage `PV 5150`, `XTC Blue` y `XTC Red` se informan como lectura
parcial conocida (`gain` y `volume`), no como desajuste. Opciones: `--first`, `--last`,
`--backup-file`, `--limit` (máximo de hallazgos listados) y `--json`.

## Crear y editar presets (guarda)

| Pídele | Herramienta |
|---|---|
| "Muéstrame cómo quedaría este preset" (sin escribir) | `nux_pedal_preview_preset` |
| "Escribe este preset en 99A" (solo slots vacíos) | `nux_pedal_write_preset` |
| "Sube el gain del AMP de 90A a 40" | `nux_pedal_set_params` |
| "Apaga el MOD de 93B" | `nux_pedal_set_block` |
| "Cambia el delay de 88C a Tape Echo" | `nux_pedal_set_model` |
| "Renombra 99B" | `nux_pedal_rename_preset` |
| "Copia 90A a 99C" (a un slot vacío) | `nux_pedal_copy_preset` |
| "Pon el EXP en el mix del reverb" | `nux_pedal_set_exp` |
| "Pon el CTRL en TAP" (o SCENE o un bloque) | `nux_pedal_set_ctrl` |
| "Deshaz el cambio en 89C" | `nux_pedal_restore_slot` |
| "Restaura todos mis presets desde este respaldo (después de un reset)" | `nux_pedal_restore_all` |

`nux_pedal_restore_all` repone de una vez los presets usados de un respaldo JSON completo
(por ejemplo el de antes de un reset de fábrica): primero devuelve el plan
(`dry_run=True`, por defecto) y con `dry_run=False` escribe solo los slots que difieren,
respalda lo que tenía cada uno y verifica. Los slots que ya coinciden, los vacíos del
respaldo y los que no están en él no se tocan. No restaura IRs de usuario ni ajustes
globales (el MIDI no puede leerlos); para los IRs usa el `.mg50AllPreset` exportado de
NUX Audio o carga los WAV de `irs\cargados` con `nux_pedal_load_user_ir`.

`nux_pedal_list_models` (y `nux-mg50 list-models`) lista en `AMP` los 28 amplificadores
de modelado y además los 44 amps DeepImage como `IMG <nombre>` (por ejemplo
`IMG Deluxe Rvb`, `IMG Mars Asto 50 HG`, `IMG AMG SVT Pro Bass`). Esas entradas son
**solo lectura**: muestran las perillas que se pueden leer en un preset, pero un spec
no las acepta y cualquier intento de escribirlas se rechaza. La tabla de parámetros del
manual oficial en inglés (PDF, "Firmware V1.0.8", págs. 15-17) lista 28 `AMP / MODELING`
y 44 `AMP / DEEPIMAGE`, que coinciden en cantidad y orden con el código; la página de
especificaciones del mismo manual (pág. 13) y la guía rápida en español (pág. 9) dicen 27
amps de modelado y 33 DeepImage, una contradicción del propio manual que el código
resuelve siguiendo la tabla de parámetros. El manual no da offsets de bytes: en los
DeepImage los bytes 2 y 3 siguen desconocidos (50 en los de fábrica). `IMG PV 5150` e
`IMG XTC Blue`/`IMG XTC Red` solo muestran `gain` y `volume`: el manual lista para
`PV 5150` (pág. 16) gain, volume, bass, middle, treble, pres. y depth (los bytes
observados no calzan con ese orden), y `XTC Blue`/`XTC Red` (pág. 17) gain, volume,
bass, middle y treble (el catálogo sigue esa tabla y el recorte a `gain`/`volume` de
`image_amp_controls` se mantiene porque los bytes no están confirmados). El manual
pág. 16 lista `FIREMAN HBE` DeepImage con middle y `TK FAL RHYTHM` con gain, volume,
bass y treble (sin middle); el catálogo sigue la tabla. Los User
Amps no están mapeados: el manual (págs. 11-12) describe `.image` (un perfil de amp o
pedal de preamp), `.deepimage` (2 a 6 `.image` para simular GAIN/VOLUME) y la importación
de NAM desde NUX IMAGE, y declara 30 User Amps (pág. 13; guía rápida pág. 9), pero no
documenta MIDI ni bytes. En los respaldos locales no hay ningún AMP con modelo >= 72 (el
máximo observado es 68).

`nux_pedal_list_models` también lista en `S/R` el modelo `S/R Ch 2` (escribible): la pedalera
devuelve ese bloque (tipo 41 = segunda instancia de S/R, modelo 1) en los presets de fábrica
18B y 60B "PAX METOFGOD", en las 3 escenas, deshabilitado y con los bytes `mode=1, send 2=50,
return 2=50` (capturas USB 01/04 y todos los respaldos completos coinciden). En una prueba en
89C (2026-12-14, con respaldo y relectura) se verificó el orden: byte 0 = `mode` (1 = SERIAL,
0 = BRANCH), byte 1 = perilla de envío (SEND) y byte 2 = perilla de retorno (RETURN), con 50 =
0 dB. En pantalla la cadena muestra el bloque como `S/R2`, la tarjeta de modelo dice `SEND` y
las leyendas dicen `SEND 1`/`RETURN 1` aunque el diagrama resalta `SEND 2`/`RETURN 2` en
SERIAL; el nombre canónico del código es `S/R Ch 2` con `mode`, `send 2`, `return 2`.

Para editar un preset guardado con dos S/R usá etiquetas de instancia: `S/R2` (o `AMP2`, `IR2`,
`DLY2`... para otras segundas copias) en `nux_pedal_set_params`, `nux_pedal_set_model`,
`nux_pedal_set_block`, `nux_pedal_set_exp`, `nux_pedal_set_ctrl` y las herramientas en vivo.
La etiqueta sin sufijo apunta a la primera copia y con `2` a la segunda. Por ejemplo en CLI:
`uv run nux-mg50 set-params 89C --expect-name "SR CH2 TEST" --set S/R2 "send 2" 45 --scenes 1 2 3`.
La edición **en vivo por CC** de `S/R2` en la posición 13 se rechaza (CC64 solo está verificado
para posiciones 0..10); usá `set_params`/`set-block` sobre el preset guardado, que respaldan y
verifican. En un spec para `write-preset`/`preview-preset`, `S/R Ch 2` va en `branch_b` como
continuación serial después de `S/R Ch 1` en `chain`, sin DIV/MIX (el builder lo ubica en la
posición 13 de la fila B, flag paralelo 0; modo por defecto 1 y niveles 50). `S/R Ch 2` en
fila A, solo, repetido o dentro de ruteo paralelo con DIV/MIX se rechaza. Encender `S/R2` no
está probado en hardware: el constructor emite un aviso si queda encendido. Se lee con
`nux_pedal_read_preset`, la biblioteca y `audit-catalog` (que ya no reporta `#1` como desconocido).

El volumen del preset de un preset **ya guardado** se cambia con `nux_pedal_set_params` usando
el bloque especial `PRESET`: `{"block": "PRESET", "param": "volume_db", "value": -3, "scenes":
[1, 2]}` (o el alias `preset_volume_db`). El valor es un entero de -12 a 12 dB; se escribe en
el byte 342 de cada escena indicada (las demás no se tocan), con respaldo previo, escritura y
relectura. Por CLI: `uv run nux-mg50 set-params 89C --expect-name "NOMBRE" --set PRESET volume_db -3 --scenes 1 2`.
Después, `nux_pedal_read_preset` informa `preset_volume_db` por escena, la biblioteca y las
exportaciones lo muestran, y `spec-drift` reporta una diferencia de volumen como "distinto"
(no la sincroniza `spec-sync`).

### Specs de preset y claves desconocidas

Un spec de preset (el JSON que usan `write-preset` y `preview-preset`) admite las
claves `slot`, `name`, `exp`, `exp2`, `ctrl`, `chain`, `branch_b`, `scenes` y
`preset_volume_db`; cada bloque de `chain`/`branch_b` admite `block`, `model`, `params` y
`enabled`, y cada escena admite `off`, `on`, `params`, `models` y `preset_volume_db`. Una
clave desconocida no se acepta en silencio: `lint_spec` la advierte y `build_scenes` (y por
tanto `preview-preset` y `write-preset`) falla con un error claro.

`preset_volume_db` (volumen del preset, Perilla 2) es un número **entero de dB entre -12 y
12**; el constructor lo escribe en el byte 342 de la escena, que es **por escena**: el valor
de arriba aplica a las tres y `scenes["2"]["preset_volume_db"]` lo pisa para la escena 2 (lo
mismo para 1 y 3). Si no se indica, escribe 50 = 0 dB. Verificado en la pedalera el
2026-12-14 en 89C: +3 dB → byte 62, +5 dB → 70, +6 dB → 75, 0 dB → 50 y el byte 25 se
muestra como -6 dB; 0 → -12 dB y 100 → +12 dB. La conversión es
`raw = floor(50 + dB * 50 / 12)` y la lectura redondea `(raw - 50) * 12 / 50` a dB entero;
se rechazan valores con decimales o fuera de rango. Al leer un preset (`read_preset`), cada
escena informa `preset_volume_db`. `preset_volume_db` **no viene del manual**: el manual
inglés no menciona Preset Volume ni ±12 dB (es una función de firmware 1.1.1 vista en NUX
Audio); `PRES.` en la tabla de AMP es *presence*, no volumen de preset.

Bloques `WAH` (tipo 10) y `PL` / `P.L` (tipo 12): se leen, buscan y construyen con los
modelos y perillas del catálogo/manual (`Horse Wah`: `contour` 0..100 y `range` 1..6;
`Octave-Shift`: `mode` 0..1; `P.L`: `min` 0..50 y `max` 51..100). El id de tipo 10/12 es
solo un **mapeo probable** deducido por la forma de los datos: la lectura y el constructor
lo muestran con un aviso y no se confirmó en NUX Audio, así que no guardes cambios en
presets del usuario basándote en él sin esa comprobación. El manual pág. 19 escribe
`HOSE WAH`, `OCTAE-SHIFT` y `CT-2`; se aceptan como alias de `Horse Wah`, `Octave-Shift`
y `CE-2` sin cambiar índices ni bytes. También son alias `Digital Delay` → `Digi Delay`,
`P.L` → `PL` y las grafías de IR del manual (`F12+V-Type`, `FIRE412+Fane`,
`MBLSAR+AlnicoRub`, `FPrice112+Ten30`, `FDeluxe112+AlnicoBL`), que no alteran el mapeo
de cabinas.

Contraste con el manual y superficies:

- El manual pág. 6 dice "99 preset slots" y la pág. 13 (y la guía en español pág. 9)
  declara 150 de fábrica + 147 de usuario = 297: son 99 bancos x A/B/C (`01A`..`99C`,
  297 posiciones), tal como cubre la lista MIDI de la pág. 10; el manual no documenta la
  partición exacta por bancos.
- La tabla de parámetros dice "Firmware V1.0.8" (pág. 14), la captura de Sistema muestra
  v2.3.02 (pág. 10) y el repo verifica firmware 1.1.1 por USB-MIDI. La coincidencia de
  nombres y orden se comprobó en los presets 90A-91B y bloques documentados, no en las
  28+44 filas completas.
- `nux_capabilities`, `nux_plan_tone` y el ToneSpec completo son la superficie macOS
  (NUX Audio por Accesibilidad): ahí existen power amp/bias/cut/level, preset volume,
  tempo, stomp y las páginas de ajustes globales. El constructor USB-MIDI no maneja esos
  campos (copia los bytes de potencia del respaldo de referencia) y `nux_pedal_set_global`
  solo manda los CC de la lista MIDI oficial, sin releer el estado.
- Output Mode: verificado en NUX Audio 1.1.7 (Settings, 2026-12-14) muestra estas 9
  opciones: `Studio Direct(Line/Phones)` (sin espacio antes del paréntesis),
  `Combo 1x12 Return`, `Combo 1x12 Input`, `Combo 2x12 Return`, `Combo 2x12 Input`,
  `Stack 4x12 Return`, `Stack 4x12 Input`, `Bass Amp`, `Bass Amp (No Tweeter)`. El catálogo
  usa esa grafía canónica; la variante con espacio `Studio Direct (Line/Phones)` se acepta
  como alias (`OUTPUT_MODE_ALIASES`).
- Global EQ: verificado en NUX Audio 1.1.7 muestra 7 bandas (`100`, `200`, `500`, `1.2K`,
  `2.6K`, `6.4K`, `10K`) más HPF (`20Hz`..`1kHz`), LPF (`5Hz`..`20KHz`, ambos con OFF) y
  LEVEL; la UI usa `200` (no `220`). El catálogo coincide con la UI; el texto del manual
  "10-band" no coincide con su pantalla y no se inventa una octava banda.

## Ordenar bancos (guarda)

| Pídele | Herramienta |
|---|---|
| "Mueve 99C a 80A" | `nux_pedal_move_preset` |
| "Intercambia 85A y 85B" | `nux_pedal_swap_presets` |
| "Vacía 99C" | `nux_pedal_clear_slot` |
| "Pon estos presets seguidos desde 80A, en orden de canciones" | `nux_pedal_arrange_setlist` |

## Setlist por canción (no toca la pedalera)

| Pídele | Herramienta |
|---|---|
| "Arma el setlist del ensayo: Alison con 97C, intro S1, coro S2..." | `nux_setlist_plan` |
| "Hazme la hoja imprimible del setlist" | `nux_setlist_sheet` |

Para cada canción das el preset y la escena de cada parte. El cliente MCP devuelve cómo
llegar desde la canción anterior (UP/DOWN y switch), qué apaga o cambia cada escena
y avisos (nombre distinto, slot vacío, slot de prueba). La hoja queda en
`NUX_BACKUP_DIR\setlists\setlist_...\setlist.html`: ábrela y usa Imprimir o
"Guardar como PDF". Ejemplo de entrada: [examples/setlist-ejemplo.json](../examples/setlist-ejemplo.json).

## Biblioteca de presets y reporte diario (no tocan la pedalera)

- **Biblioteca**: `nux_preset_library` deja un archivo legible por preset en
  `presets/biblioteca/` del repo (cadena, valores por escena, CTRL, EXP y los bytes
  para reconstruirlo), un índice `README.md` y `HISTORIAL.md` con qué cambió en cada
  pasada. Los archivos no llevan fecha: si nada cambió, git no muestra nada. La
  historia queda en git por PR: pídele a tu cliente MCP "actualiza la biblioteca" para leer los
  respaldos, la regenera y abre el PR. En el PC conviene apuntar `NUX_LIBRARY_DIR` a
  una carpeta fuera del checkout del MCP, para no dejarle cambios sin commit.
- **Reporte diario**: el respaldo automático rehace `reporte_respaldos.html` (y `.md`)
  en `NUX_BACKUP_DIR` cada vez que respalda: por día, cada respaldo con lo que cambió
  slot por slot y cada escritura hecha desde el MCP. `nux_backup_report` lo rehace a
  pedido.

## Grabar el setlist en REAPER (no toca la pedalera)

| Pídele | Herramienta |
|---|---|
| "Arma el proyecto de REAPER para este setlist" | `nux_reaper_project` |

Usa el mismo setlist; cada parte puede llevar `"bars"` (compases, 8 por defecto).
Crea una carpeta nueva en `Music\REAPER` (o `NUX_REAPER_DIR`) con el `.RPP`: las
pistas de la plantilla (la guardada por `reaper/nux_preparar_plantilla.lua` si existe,
con plugins y salida MIDI), el tempo de cada canción, 2 compases de cuenta antes de
cada una, una región por canción y por parte, y marcadores `97C S1` y `S2`. En REAPER,
con NUX Audio cerrado, corre una vez `reaper/nux_marcadores_a_midi.lua` y los
marcadores quedan como cambios de preset y escena en la pista NUX MIDI.

## Escuchar en vivo (no guarda)

| Pídele | Herramienta |
|---|---|
| "Cambia a 91C" | `nux_pedal_select_preset` |
| "Pasa a la escena 2" | `nux_pedal_live_scene` |
| "Sube el feedback del delay para escucharlo" | `nux_pedal_live_param` |
| "Apaga el fuzz un momento" | `nux_pedal_live_block` |

## Medir con REAMP (no guarda; propone cambios)

| Pídele | Herramienta |
|---|---|
| "Nivela 85A a -20 LUFS" | `nux_pedal_match_levels` |
| "Calibra el noise gate de 94C" | `nux_pedal_calibrate_gate` |
| "Mide las dos ramas del paralelo de 89C" | `nux_pedal_measure_parallel` |
| "Mira qué hace el EXP mientras lo muevo" | `nux_pedal_watch_exp` |
| "Graba 95B y 96A para escucharlos sin tocar" | `nux_pedal_audition` |
| "Compara el tono de 91A con esta grabación de referencia" | `nux_pedal_compare_tone` |
| "¿Cuál de mis presets se parece más a esta grabación?" | `nux_pedal_rank_tone` |

La pedalera tiene que estar en modo REAMP y el MCP instalado con
`uv sync --extra midi --extra levels`. Un slot por pedido (la audición acepta dos).
`nux_pedal_match_levels` acepta `targets` por escena (por ejemplo
`{"1": -20, "2": -21, "3": -18}`: base -20, limpio/verso -21, lead/coro -18,
pads/ambient -22 LUFS, tolerancia ±1 dB); las escenas que no estén en el mapa usan
`target_lufs`.
`nux_pedal_compare_tone` reduce la referencia y el preset (por REAMP o con un WAV
grabado del preset, `recorded_file`) a las seis bandas del EQ de 6 bandas de la
pedalera y a una medida de dinámica; devuelve la diferencia por banda, consejos y,
si la escena tiene EQ de 6 bandas, movimientos aproximados para probar en vivo
antes de guardar. No guarda nada.
`nux_pedal_rank_tone` ordena los clips que ya grabaste con `nux_pedal_audition`
(en `NUX_BACKUP_DIR/audicion`) según su cercanía a una grabación de referencia y
devuelve los más parecidos con su `score_db` (más bajo = más cerca), la diferencia
por banda y la dinámica. Se puede filtrar por slots o escenas; los clips se comparan
entre sí cuando los grabaste con la misma señal seca.

Para nivelar varios presets de una vez desde la consola: `nux-mg50 level 83A-99C`
(o la lista de slots que quieras, con `--scenes 1 2` si no querés las tres). Mide y
ajusta en vivo uno por uno, no guarda nada y deja en `NUX_BACKUP_DIR/nivelacion` un
reporte Markdown por corrida y un `historial.json` con la evolución de LUFS por slot
y escena; con `--apply` guarda las propuestas con `nux_pedal_set_params` (respaldo y
verificación por slot).
Los objetivos por escena se pasan con `--targets`, como JSON o archivo JSON, por
ejemplo `uv run nux-mg50 level 83A-99C --targets '{"91C": {"1": -20, "2": -21, "3": -18}, "92A": -21}'`
(también acepta pares como `{"91C:2": -21}`); un número aplica a las tres escenas y
las escenas no indicadas usan `--target` (por defecto -20).

`nux_pedal_audition` deja un WAV por escena y `audicion.html` (un reproductor por clip,
con su nivel en LUFS) en `NUX_BACKUP_DIR/audicion`. Solo cambia de preset y escena, como
un footswitch; no guarda nada. Con `di_file` usa tu propia toma seca (WAV 48 kHz).

## Specs contra la pedalera (lee archivos; spec-sync escribe specs)

| Pídele | Herramienta |
|---|---|
| "¿Las specs siguen iguales a lo que tiene la pedalera?" | `nux_pedal_spec_drift` |
| "Pasa a las specs los ajustes de nivel/gate de la pedalera" | `nux_pedal_spec_sync` |

Compara cada spec de `presets/specs` con el respaldo completo más nuevo: "igual", "solo
ajustes de nivel o gate" (perillas que se nivelaron después; conviene pasarlas a la spec)
o "distinto", con la lista de diferencias. Corre antes `nux_pedal_backup_compare` para
tener datos frescos. Desde la terminal: `uv run nux-mg50 spec-drift 95B 96A`.
`nux_pedal_spec_sync` aplica esos ajustes "tuned" (EFX level/output/volume/vol, IR
level, AMP master, NG sens) a los JSON de `presets/specs`, solo archivos y nunca la
pedalera, conservando formato y orden y cambiando únicamente esas claves. Es dry-run
por defecto (muestra el plan con los valores anteriores y nuevos); con `apply=True`
reescribe las specs elegibles y verifica que ya no queden diferencias tuned. No toca
las specs con cambios "distinto" ni las duplicadas del mismo slot salvo
`include_distinct=True` o `include_duplicates=True`. Desde la terminal:
`uv run nux-mg50 spec-sync [slots]` (plan), con `--apply`, `--include-distinct` y
`--include-duplicates`.

## Globales e IRs

| Pídele | Herramienta |
|---|---|
| "Baja el volumen de audífonos a 40" / "prende o apaga el afinador" (alterna) / "mutea XLR" / "prende COMP1" | `nux_pedal_set_global` |
| "Carga este WAV como IR en U64" (guarda) | `nux_pedal_load_user_ir` |

`nux_pedal_set_global` informa el CC enviado. Mira la pantalla para verificarlo.
Acepta controles con valor (`phones_volume`, `output_volume`, `xlr_volume`,
`loop_volume`, `input_trim`, `lcd_brightness`, `footswitch_brightness`) y comandos fijos
sin valor de la lista MIDI oficial (manual pág. 10): `tuner`, `bluetooth` (CC6=36),
`mute_phones`/`mute_output`/`mute_xlr` (CC6=40/41/42) y `comp1_on` (CC14=2). Todos se
envían una vez. Van por canal 1, como los verificó el visor 3D, `input_trim`, el brillo,
los volúmenes de PHONES, OUTPUT y XLR y sus `mute_*`. El resto (`loop_volume`, `tuner`,
`bluetooth` y `comp1_on`) sigue por canal 16 y no está probado en la pedalera.
Los `mute_*` aceptan `1` (silenciar), `0` (activar el audio) o ningún valor (alternar).
Leen el estado antes, mandan como máximo un cambio y lo releen sin reenviarlo. Si ya
estaba como pedís, o si no pudieron leer el estado, no envían nada. Si la relectura no lo
confirma, `muted` vuelve `null`: mirá la pedalera antes de repetir.
El visor 3D relee los dos ajustes de brillo, el instrumento activo y los niveles y
silencios de PHONES, OUTPUT y XLR.
`input_trim` selecciona un instrumento de 0 a 5 (INST.1 a INST.6). Los comandos
que alternan un estado no se pueden fijar a on/off.
**El impulso real de un IR de usuario no se puede respaldar ni leer por MIDI**: NUX
Audio no lo expone por ese medio y el MCP solo puede leer y guardar el nombre del slot.
El registro `ir_*.json` de una carga guarda el nombre anterior y la ruta del WAV nuevo,
no el audio; conserva tus WAV fuente aparte (por ejemplo en `irs\cargados`) y usa el
export `.mg50AllPreset` de NUX Audio para respaldar los impulsos. Por eso
`nux_pedal_load_user_ir` no puede respaldar el impulso anterior y reemplazar un IR
ocupado pide su nombre exacto. Antes de cargar un WAV puedes revisarlo sin abrir MIDI
con `uv run nux-mg50 ir-info archivo.wav`, que muestra tasa de muestreo, canales,
muestras usadas (hasta 2048), milisegundos y pico, y falla con el mismo error que la
carga si el archivo no sirve (por ejemplo si no es de 48 kHz o sus primeras 2048
muestras son silencio). También acepta varios archivos o una carpeta (con `--recursive`
incluye subcarpetas): revisa cada WAV con la misma validación, sigue aunque alguno falle y
devuelve un JSON con `ok`, el resumen (`total`, `ok_count`, `error_count`) y un ítem
por archivo; el código de salida es 1 si hubo errores. Cada ítem trae `warnings`: avisa si
el WAV tiene más de un canal (se usa solo el primero), si tiene más de 2048 frames (se usan
solo los primeros 2048, 42,7 ms) o si tiene menos de 2048 (se rellena con ceros hasta 2048
para la pedalera). Nunca abre MIDI.
Para capturas NAM (que se cargan desde NUX IMAGE en los User Amps), `uv run nux-mg50 nam-info archivo.nam` (o una carpeta, con `--recursive`) revisa sin abrir MIDI si el archivo es A2-Lite (`SlimmableContainer`), su frecuencia (48 kHz), loudness, ESR de validación y si conviene dejar el bloque IR encendido (`on`), apagado (`off`) o revisarlo (`check`).

Desde MCP, `nux_nam_info` y `nux_ir_info` hacen las mismas comprobaciones sin abrir
MIDI ni cargar archivos. Para revisar una captura usa `{"paths":["clean.nam"]}`.
Para una biblioteca de IR usa `{"paths":["irs"],"recursive":true}`. Un archivo válido
devuelve sus metadatos. Con carpetas o varias rutas, revisa `ok`, `summary` y `files`
para distinguir archivos válidos y errores. Un ESR ausente figura como `null`.

`nux_pedal_list_user_amps` lee por MIDI el nombre ASCII de los 30 User Amps (`USER AMP
01`..`USER AMP 30` o los nombres cargados): es solo lectura y no interpreta los 96 bytes
de parámetros de cada registro ni asigna modelos de AMP a los slots. El manual solo
confirma que hay 30 User Amps y describe los formatos `.image`, `.deepimage` y NAM de NUX
IMAGE (págs. 11-12); no documenta cómo leerlos o escribirlos por MIDI.
Los IRs de fábrica salen de las 60 posiciones de `device_catalog.CATALOG["IR"]["slots"]`
(0 a 59, 42 con nombre y 18 huecos `None`): `nux_pedal_list_models` ofrece los que tienen
nombre (por ejemplo `AVE Friedboy V30`, `AVE Jeezus Pierce` y `AMP SV212`) y un spec los
acepta por nombre. Las posiciones sin nombre (`None`) se leen como `#N` y no se pueden
elegir por nombre. Los manuales declaran 60 IRs Cyber de fábrica y 60 IRs de usuario
(manual pág. 13; guía rápida pág. 9), pero la tabla de parámetros del manual (págs. 17-18)
solo lista 41 filas de fábrica con nombre; el catálogo del código tiene 42 nombres
porque separa `Fire412+M75` y `Hiwa412+Fane` donde el manual muestra una sola fila
`FIRE412+Fane`. Los IRs de usuario del código son `U61`..`U120` (60 slots, 0..59); los
manuales no usan esa nomenclatura y no publican el formato WAV que aplica `midi/user_ir.py`
(48 kHz, PCM 16/24/32 bit o float32, primeras 2048 muestras invertidas y normalizadas a
pico 0.20586422): eso sale de la captura 04 y de un solo WAV observado (48 kHz/24 bit).
La captura 04 leyó 120 registros de nombre de NUX Audio (slots 0..119), sin resolver si
son L/R o un banco duplicado; se mantienen 60 slots hasta confirmarlo.

## Archivos de NUX Audio y diagnóstico (no cambia nada)

| Pídele | Herramienta |
|---|---|
| "¿Ves la pedalera?" | `nux_list_midi_ports`, `nux_doctor` |
| "Escucha lo que manda la pedalera 10 s" | `nux_midi_monitor` |
| "Decodifica esta captura de USBPcap" | `nux_analyze_usb_capture` |
| "¿Qué es este archivo .mg50AllPreset?" | `nux_inspect_preset_file` |
| "Lista los presets de este respaldo de NUX Audio" | `nux_list_backup_presets` |
| "Muéstrame 01A de ese respaldo" | `nux_show_backup_preset` |
| "Diferencias entre 01A y 01B del respaldo" | `nux_diff_backup_presets` |
| "Qué cambió en 89C paso a paso" | `nux_diff_backup_steps` |
| "Exporta el respaldo a JSON" | `nux_export_backup_json` |

## Herramientas heredadas de macOS (NUX Audio por Accesibilidad)

Vienen del proyecto original y solo funcionan en macOS con NUX Audio abierto. En
Windows no se usan: `nux_snapshot`, `nux_capabilities`, `nux_plan_tone`,
`nux_apply_tone`, `nux_apply_text`, `nux_set_scene`, `nux_set_preset`,
`nux_set_tempo`, `nux_set_stomp`, `nux_assign_stomp`, `nux_set_module`,
`nux_set_control`. `nux_capabilities` y `nux_plan_tone` sí sirven para validar
contra el catálogo sin tocar nada.

## Consola (PowerShell, dentro de la carpeta del MCP)

| Comando | Qué hace |
|---|---|
| `uv run nux-mg50 ports` | Lista puertos MIDI |
| `uv run nux-mg50 doctor` | Revisa que el driver esté listo |
| `uv run nux-mg50 read-preset 95B` | Lee un preset de la pedalera |
| `uv run nux-mg50 auto-backup` | Respaldo completo y `cambios_*.md` (`--watch` lo deja vigilando) |
| `uv run nux-mg50 list-user-amps` | Lista los nombres de los 30 User Amps (solo lectura por MIDI) |
| `uv run nux-mg50 firmware-prep` | Antes del firmware: respaldo completo, lista de IRs y User Amps, y `LEEME.md` (mejor: `scripts\actualizar_firmware.ps1`) |
| `uv run nux-mg50 firmware-check` | Después del firmware: qué presets e IRs se perdieron (`--from` elige la carpeta) |
| `uv run nux-mg50 setlist ensayo.json --sheet` | Hoja imprimible del setlist (sin `--sheet` lo muestra en pantalla) |
| `uv run nux-mg50 reaper-project ensayo.json` | Proyecto de REAPER del setlist (`--out` carpeta, `--template` otro .RPP) |
| `uv run nux-mg50 library` | Biblioteca de presets en `presets/biblioteca` (`--first`, `--last`, `--backup-file`, `--out`) |
| `uv run nux-mg50 spec-drift` | Specs contra el respaldo más nuevo (slots opcionales, ej. `95B`) |
| `uv run nux-mg50 spec-sync [slots]` | Plan de actualización de las specs con los ajustes tuned del respaldo más nuevo (solo archivos, nunca la pedalera); con `--apply` reescribe respetando formato y orden; `--include-distinct`, `--include-duplicates` |
| `uv run nux-mg50 backup-report` | Rehace `reporte_respaldos.html` y `.md` en `NUX_BACKUP_DIR` |
| `uv run nux-mg50 health` | Revisa los presets de los respaldos: S/R prendido, bloques mudos, volúmenes extremos, CTRL/EXP rotos, nombres repetidos y copias (`--first`, `--last`, `--backup-file`, `--json`) |
| `uv run nux-mg50 audit-catalog` | Audita el catálogo contra los presets de los respaldos (solo archivos, sin MIDI): modelos desconocidos, perillas declaradas vs parámetros guardados, inventario de modelos recién corregidos (`--first`, `--last`, `--backup-file`, `--limit`, `--json`) |
| `uv run nux-mg50 find muff` | Busca en los presets de los backups por texto, bloque, modelo o IR, estado o escena (`--block`, `--model`, `--state on/off`, `--scene`, `--slots 83A-99C`, `--limit`) |
| `uv run nux-mg50 tone-compare referencia.wav --slot 91A --scene 1` | Compara el tono de un preset (REAMP, o `--recorded-file` sin pedalera) con una grabación: diferencia por banda y propuesta de EQ |
| `uv run nux-mg50 tone-rank referencia.wav --top 5` | Ordena los clips de `NUX_BACKUP_DIR/audicion` por parecido con la grabación (`--slots`, `--scenes`, `--folder`) |
| `uv run nux-mg50 restore-all --from full_01A-99C_....json` | Plan de restauración desde un respaldo completo; con `--apply` escribe los slots distintos (`--slots`, `--first`, `--last`) |
| `uv run nux-mg50 level 83A-99C` | Nivela slot por slot por REAMP y guarda el reporte y el historial de LUFS en `NUX_BACKUP_DIR/nivelacion`; con `--apply` guarda las propuestas (respalda y verifica). `--target`, `--targets` (JSON o archivo con objetivos por slot/escena, ej. `'{"91C": {"1": -20, "2": -21, "3": -18}}'`), `--tolerance`, `--scenes`, `--di-file` |
| `uv run nux-mg50 list-models [bloque]` | Lista modelos y perillas (NG, CMP, EFX, AMP, IR, EQ, DLY, RVB, S/R, WAH, MOD, PL, DIV, MIX) para armar un spec; no toca la pedalera |
| `uv run nux-mg50 preview-preset spec.json` | Arma y muestra el preset y sus avisos sin tocar la pedalera (usa `NUX_REFERENCE_BACKUP`) |
| `uv run nux-mg50 set-params 90A --expect-name "ECO" --set DLY f.back 30 --scenes 1 2` | Cambia perillas de un preset guardado (`--set BLOCK PARAM VALUE` repetible, `--changes archivo.json`); respalda y verifica. Acepta etiquetas de segunda copia (`AMP2`, `IR2`, `S/R2`...) y el bloque especial `PRESET` con `param` `volume_db` (-12..12 dB entero, por escena), p. ej. `--set PRESET volume_db -3 --scenes 1 2` |
| `uv run nux-mg50 set-exp 90A DLY f.back --expect-name "ECO"` | Asigna el pedal EXP de un preset guardado a una perilla; respalda y verifica |
| `uv run nux-mg50 set-ctrl 90A TAP --expect-name "ECO"` | Cambia qué hace CTRL (`--which footswitch/external1/external2`); respalda y verifica |
| `uv run nux-mg50 set-model 90A DLY "Tape Echo" --expect-name "ECO" --param time=58 --scenes 2` | Cambia el modelo de un bloque manteniendo su lugar y estado; respalda y verifica |
| `uv run nux-mg50 rename 90A "NUEVO" --expect-name "ECO"` | Renombra un preset guardado (hasta 16 caracteres ASCII); respalda y verifica |
| `uv run nux-mg50 copy 90A 99C --name "COPIA"` | Copia un preset a un slot vacío; respalda y verifica |
| `uv run nux-mg50 move 90A 99C --expect-name "ECO"` | Mueve un preset a un slot vacío y vacía el origen; respalda ambos |
| `uv run nux-mg50 swap 85A 85B --expect-a "A" --expect-b "B"` | Intercambia dos presets; respalda ambos y verifica |
| `uv run nux-mg50 clear 99C --expect-name "ECO"` | Vacía un slot (`USER'S EMPTY`); respalda antes y verifica |
| `uv run nux-mg50 arrange-setlist orden.json --start 85A` | Plan de ordenamiento de presets en slots consecutivos; con `--apply` escribe respaldando y verificando |
| `uv run nux-mg50 active-preset` | Dice qué preset guardado está sonando comparando el buffer con los respaldos completos |
| `uv run nux-mg50 select-preset 91C` | Cambia el preset que suena (solo en vivo, no guarda) |
| `uv run nux-mg50 live-scene 2` | Cambia la escena del preset que suena (no guarda) |
| `uv run nux-mg50 live-param DLY f.back 55` | Prueba una perilla en vivo en la escena activa (no guarda) |
| `uv run nux-mg50 live-block EFX off` | Apaga o prende un bloque en vivo en la escena activa (no guarda) |
| `uv run nux-mg50 backup-all --first 01A --last 99C` | Respaldo completo (solo lecturas) a un JSON con fecha; `--first`/`--last` limitan el rango |
| `uv run nux-mg50 backup-compare` | Respaldo completo más la lista de slots que cambiaron desde el anterior |
| `uv run nux-mg50 diff-backups A.json B.json` | Compara dos respaldos de `NUX_BACKUP_DIR` (nombres de archivo) |
| `uv run nux-mg50 list-backups [slot]` | Lista los respaldos de las herramientas de escritura, del más nuevo al más viejo |
| `uv run nux-mg50 restore-slot 89C --from restore_89C_....json` | Devuelve un slot a un respaldo de `NUX_BACKUP_DIR` (respalda el contenido actual antes) |
| `uv run nux-mg50 list-user-irs` | Lista los IRs de usuario `U61..U120` cargados y vacíos (solo lectura) |
| `uv run nux-mg50 ir-info archivo.wav` / `uv run nux-mg50 ir-info carpeta --recursive` | Revisa uno o varios WAV (o una carpeta) para IR sin abrir MIDI ni tocar la pedalera: tasa, canales, muestras usadas, ms y pico (misma validación que la carga); en lote sigue ante archivos inválidos, resume ok/errores y sale con código 1 si hubo alguno |
| `uv run nux-mg50 nam-info archivo.nam` / `uv run nux-mg50 nam-info carpeta --recursive` | Revisa capturas `.nam` sin abrir MIDI: compatibilidad A2-Lite (`SlimmableContainer`), 48 kHz, loudness, `validation_esr` y recomendación del bloque IR (`on`/`off`/`check`); en lote sigue ante inválidos y sale con código 1 si hubo errores |
| `uv run nux-mg50 load-user-ir wav U62 "MI CAJA"` | Carga un WAV de 48 kHz en un IR de usuario (`--expect-name` para reemplazar uno ocupado) |
| `uv run nux-mg50 set-global output_volume 40` | Cambia un ajuste global por CC (`phones_volume`, `output_volume`, `xlr_volume`, `loop_volume`, `input_trim`, `lcd_brightness`, `footswitch_brightness`) o manda un comando fijo sin valor (`tuner`, `bluetooth`, `mute_phones`, `mute_output`, `mute_xlr`, `comp1_on`); mira la pantalla porque no se relee |
| `uv run nux-mg50 write-preset spec.json --reference respaldo.mg50AllPreset --dry-run` | Arma un preset sin escribir. Para escribirlo en un slot vacío, quita `--dry-run` y agrega `--backup b.json` |
| `uv run nux-mg50 set-block 90A AMP on --expect-name "GZ MURO FUZZ" --backup b.json` | Prende o apaga un bloque en las 3 escenas |
| `uv run nux-mg50 slot-restore 89C --from b.json` | Devuelve un slot a un respaldo JSON de ese slot (de write-preset, set-block o slot-write-test). Para respaldos completos usa `nux_pedal_restore_slot` |
| `uv run nux-mg50 list-presets respaldo.mg50AllPreset` | Presets de un respaldo de NUX Audio |
| `uv run nux-mg50 show-preset respaldo.mg50AllPreset 01A` | Bytes de un preset |
| `uv run nux-mg50 diff-presets respaldo.mg50AllPreset 01A 01B` | Diferencia entre dos presets |
| `uv run nux-mg50 diff-steps paso00 paso01 --slot 89C` | Un slot a lo largo de varios respaldos |
| `uv run nux-mg50 export-presets respaldo.mg50AllPreset carpeta` | Respaldo a JSON |
| `uv run nux-mg50 inspect-file archivo` | Qué contiene un archivo de NUX Audio |
| `uv run nux-mg50 listen --seconds 10` | Escucha lo que manda la pedalera |
| `uv run nux-mg50 analyze-capture captura.pcapng` | Decodifica una captura USB |
| `uv run nux-mg50 decode-capture captura.pcapng` | Presets leídos o escritos en una captura |
| `uv run nux-mg50 live-cc-test 89C --value 50` | Prueba de edición en vivo (solo 89C) |
| `uv run nux-mg50 slot-write-test 89C --value 50 --backup b.json` | Prueba de guardado (solo 89C) |
| `uv run nux-mg50 validate tono.json` | Valida un ToneSpec sin tocar nada |
| `uv run nux-mg50 apply tono.json --dry-run` | Muestra cómo se aplicaría un ToneSpec (aplicarlo es solo en macOS) |
| `uv run nux-mg50 snapshot` | Controles visibles de NUX Audio (macOS) |
| `uv run nux-mg50 request-access` | Permiso de Accesibilidad (macOS) |
| `uv run nux-mg50 midi-monitor` | Monitor CoreMIDI (macOS) |

## Variables de entorno

| Variable | Para qué |
|---|---|
| `NUX_DRIVER` | `midi` en Windows (por defecto fuera de macOS), `mock` para pruebas |
| `NUX_BACKUP_DIR` | Carpeta de respaldos, exportaciones y setlists |
| `NUX_REFERENCE_BACKUP` | Un `.mg50AllPreset` de NUX Audio, para escribir presets nuevos |
| `NUX_MIDI_PORT` | Nombre del puerto MIDI, si no se detecta la pedalera sola |
| `NUX_SPECS_DIR` | Carpeta de specs de presets (por defecto `presets/specs` del repo) |
| `NUX_LIBRARY_DIR` | Carpeta de la biblioteca de presets (por defecto `presets/biblioteca` del repo) |
| `NUX_REAPER_DIR` | Dónde crear los proyectos de REAPER (por defecto `Music\REAPER`) |
| `NUX_REAPER_TEMPLATE` | `.RPP` base para los proyectos (por defecto la plantilla guardada en REAPER, si no la del repo) |
