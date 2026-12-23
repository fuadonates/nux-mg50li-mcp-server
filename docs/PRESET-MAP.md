# Mapa de bytes de un preset (.mg50AllPreset, firmware 1.1.1)

Cada preset es un bloque de 1169 bytes con la etiqueta `PRE_E`. Los offsets de abajo
son de la escena 1, contados desde el inicio del bloque. Cada escena guarda su propia
copia 343 bytes más adelante: escena 2 en offset + 343 y escena 3 en offset + 686.
Las tres están verificadas (en la escena 3, subir GAIN de 40 a 45 cambió solo el byte
823 = 137 + 686).

Verificado el 2026-12-11 con respaldos donde cada paso cambiaba una sola cosa
(slot 89C, copia de 01A "G-Max Clean", `diff-steps`, carpetas `respaldo\mapeo\paso00`
a `paso13`).

## Cadena de señal

Desde el offset 80 hay 16 posiciones de 18 bytes cada una (bytes 0 a 287 de la escena), en
el orden de la cadena que dibuja NUX Audio: fila de arriba = posiciones 0 a 7, la posición 8
no aparece en ninguno de los 258 presets usados del respaldo, y fila de abajo = 9 a 15. 218
presets de fábrica en serie siguen en la fila de abajo (01A: DLY en 9, RVB en 10). Los bytes
288 a 307 no son un bloque (hay valores 2 y mayores que 100); el builder los copia de la
plantilla, salvo el byte 288 (ver "Ruteo paralelo"). El builder escribe la fila de arriba
(hasta 8 bloques) y, con ruteo paralelo, la rama B en la fila de abajo.

| Byte de la posición | Campo |
|---|---|
| +0 | Bloque encendido (1) o apagado (0) |
| +1 | Tipo de bloque (0 = posición vacía) |
| +2 | Modelo, índice desde 0 dentro del tipo |
| +3 a +17 | Perillas y switches en el orden de NUX Audio, de 0 a 100 |

Offsets de cada posición: 80, 98, 116, 134, 152, 170, 188, 206, (224), 242, 260, 278, 296,
314, 332, 350.

Un tipo de bloque puede estar en cualquier posición: en el respaldo real, 120 de 258
presets usados tienen el AMP fuera de la posición 4 en alguna escena. Por eso el lector
busca cada bloque por su tipo y no por un offset fijo.

Tipos confirmados encendiendo o apagando cada bloque en 89C (cada paso cambió un solo
byte, el +0 de su posición):

| Tipo | Bloque | Posición en 89C, escena 1 |
|---|---|---|
| 1 | GATE | 80 |
| 2 | CMP | 98 |
| 11 | MOD | 116 |
| 4 | AMP | 134 |
| 6 | EQ | 152 |
| 9 | S/R | 170 |
| 5 | IR | 188 |
| 7 | DLY | 242 |
| 8 | RVB | 260 |

Los 5 bits bajos del tipo son el bloque y los bits altos parecen ser el número de
instancia (AMP1, AMP2...): 36 = 32 + 4 trae datos con forma de AMP y aparece junto a un
4 en la misma escena, 37 = 32 + 5 trae datos con forma de IR, 39 = 32 + 7 con forma de
DLY, y 67 y 71 usan 64. El lector separa `block` e `instance` con esa regla. Es una
inferencia por la forma de los datos, no se verificó en NUX Audio.

El tipo 3 es EFX: no está en 89C, pero NUX Audio muestra EFX1 en la posición 2 (offset 98)
del preset 91B, que tiene el tipo 3 en esa posición.

Sin confirmar en NUX Audio (mapeo probable, deducido de la forma de los datos en los
respaldos y de la tabla del manual; falta encender/apagar el bloque en NUX Audio):

| Tipo | Bloque probable | Evidencia |
|---|---|---|
| 10 | WAH | modelos 0 a 3; 0, 1 y 2 sin perillas (Clyde, Cry BB, V847) y 3 con 2 (Horse Wah); está en "G-Max Wet Wah" |
| 12 | P.L | un solo modelo con 2 perillas |

El lector y el builder usan la misma tabla de bloques
(`device_catalog.BLOCKS`; `backup.BLOCK_TYPES` y `preset_builder.BLOCK_TYPE` la
reexportan). Los tipos 10 y 12 se leen como `WAH` y `P.L` con un aviso de "mapeo
probable: verificado solo por forma de datos"; no se confirmó su id ni el nombre/escala
de las perillas en NUX Audio. No guardar cambios en presets del usuario basándose en
este mapeo sin esa confirmación.

## Ruteo paralelo (DIV y MIX), verificado el 2026-12-13

| Tipo | Bloque | Bytes |
|---|---|---|
| 13 | DIV (separa la señal en A y B) | modo (siempre 2), A level, B level (100 = sin cambio) |
| 14 | MIX (une A y B) | A level, A pan, B level, B pan (pan 50 = centro) |

Visto en 34 presets de fábrica (por ejemplo 07C Joko Ambi) y probado en 89C por REAMP
(respaldos `test_div_89C_01.json`, `test_div_89C_02.json` y `test_jcac_89C_01.json`):

- DIV y MIX van en la fila de arriba. La rama A son los bloques entre DIV y MIX en esa fila
  (puede quedar vacía: señal limpia). La rama B es la fila de abajo completa (posiciones 9
  a 15); su columna no cambia el sonido.
- Prueba con AMP antes del DIV, rama A vacía e IR solo en la fila de abajo: DIV A 100 / B 0
  midió -8,2 LUFS, igual que el AMP solo en serie; DIV A 0 / B 100 midió -6,2, igual que
  AMP + IR en serie; A 100 / B 100 sumó ambas (-4,5).
- Byte 288 de la escena: 2 en las 116 escenas de fábrica con DIV y 0 en las 619 sin DIV. El
  builder lo pone en 2 con DIV y en 0 sin DIV.
- Primer byte del DIV: con 0 en vez de 2 la salida quedó muda. El builder lo deja fijo en 2.
- Un bloque repetido en la rama B (segundo AMP, IR, DLY...) lleva el tipo + 32 (instancia 2),
  como en 07C (AMP 4 arriba y 36 abajo). El preset 2 AMP + 2 IR de prueba sonó bien.
- Sin verificar: EXP o CTRL apuntando a DIV o MIX, y la rama B en otras columnas. En el
  respaldo del 2026-12-13 ningún preset de fábrica asigna EXP ni CTRL a DIV o MIX; solo
  89C TEST JC AC (escrito por nosotros) tiene EXP = `13 0 2` (DIV, control 2 = nivel B). Se
  comprueba con `nux_pedal_watch_exp` (mover el pedal) y `nux_pedal_measure_parallel` (CC14
  60/61/62 y CC15/CC16 de la tabla oficial, por REAMP).

## S/R Ch 2: segundo bloque S/R (escribible)

- Tipo 9, modelo 0: `S/R Ch 1` (perillas `mode`, `send 1`, `return 1`), el único que el
  constructor acepta y escribe.
- Tipo 41 (`0x20 | 9`, bit de instancia 2), modelo 1: `S/R Ch 2`. La pedalera lo devuelve
  en los presets de fábrica 18B y 60B "PAX METOFGOD", en las 3 escenas, deshabilitado y
  con bytes `[on=0, type=41, model=1, 1, 50, 50, 0...]`; convive con un `S/R Ch 1`
  (tipo 9, modelo 0) en la posición 4, también deshabilitado y con `[0, 50, 50, 0...]`.
  Las 3 escenas son idénticas byte a byte entre 18B y 60B, en las capturas USB 01 y 04
  (leídas por SysEx) y en los 12 respaldos completos; también aparecen en los
  `.mg50AllPreset` de firmware V1.0.8 y de antes del reset (allí en 18B y 58B).
- El binario de NUX Audio 1.1.7 contiene las cadenas `S/R CH 1`, `S/R CH 2`,
  `S/R Knob1`, `S/R Knob2`, `S/R Knob3`, `S/R1 ON/OFF` y `S/R2 ON/OFF`.
- **Verificado en la pedalera el 2026-12-14 (89C):** se copió PAX METOFGOD a 89C
  renombrado `SR CH2 TEST` (ambos S/R deshabilitados) y se varió un byte por vez con
  respaldo y relectura, mirando NUX Audio 1.1.7:
  - byte 0 = `mode`: `1 → 0` movió el selector de **SERIAL a BRANCH**; con BRANCH la
    perilla de retorno se muestra atenuada.
  - byte 1 = primer nivel (**SEND**): `50 → 45` movió solo la primera perilla; la segunda
    quedó igual.
  - byte 2 = segundo nivel (**RETURN**): `50 → 45` movió solo la segunda perilla; la primera
    quedó igual. `50` es el centro (0 dB); `45` mueve la perilla por debajo de 0.
  - En pantalla la cadena muestra el bloque como **S/R2**; al seleccionarlo, la tarjeta de
    modelo dice **SEND** (no «S/R CH 2») y las leyendas de las perillas dicen
    **SEND 1 / RETURN 1**, mientras que el diagrama resalta **SEND 2 / RETURN 2** cuando el
    modo es SERIAL. El binario sí contiene `S/R CH 2`; se mantiene ese nombre canónico para
    el modelo y `mode`, `send 2`, `return 2` para las perillas.
  - 89C se restauró a `GZ DREAM DOBLE` y se verificó contra el respaldo previo
    (`srch2_pre_89C_20261214-121652.json`). El bloque S/R Ch 2 nunca se encendió.
- `CATALOG["S/R"]["models"]["S/R Ch 2"]` y `preset_builder.MODELS["S/R"][1]` lo declaran
  escribible con `mode` (0..1) y `send 2`/`return 2` (crudos 0..100); `_writable_controls`
  ya no lo rechaza, `readable_chain`/`list_models` lo muestran sin marca de solo lectura y
  `audit-catalog` lo acepta como modelo normal (la auditoría del respaldo real da 0
  hallazgos).
- En el builder `S/R Ch 2` va en `branch_b` como continuación serial, sin DIV/MIX:
  `chain` lleva `S/R Ch 1` en fila A y `branch_b` =
  `[{"block": "S/R", "model": "S/R Ch 2", "enabled": false}]`. Se emite en la posición 13
  (fila B, celda 12) con tipo 41, modelo 1 y flag de paralelo 0; si no se da `mode` usa 1
  (serial, el valor observado) y `send 2`/`return 2` 50. Solo se acepta ese pairing:
  `S/R Ch 2` solo o en fila A, un segundo `S/R Ch 1`, dos S/R en fila A o un segundo S/R
  dentro de ruteo paralelo con DIV/MIX se rechazan. Si `S/R2` queda encendido en alguna
  escena, `build_scenes` agrega el aviso de que encenderlo no fue probado en hardware (la
  advertencia general de S/R conectado sin loop también se mantiene).
- Las herramientas de preset guardado aceptan etiquetas de instancia: la etiqueta base
  (`AMP`, `IR`, `S/R`, `DLY`...) apunta a la primera copia (`type == BLOCK_TYPE`) y el
  sufijo `2` (`AMP2`, `IR2`, `S/R2`, `DLY2`...) a la segunda (`type | 0x20`). Se aplica en
  `set_params`, `set_model`, `set_block_enabled`, `set_exp`, `set_ctrl`, `live_set_param` y
  `live_set_block`. `IR2` es el segundo bloque IR, no un IR de usuario. La edición **live por
  CC** de un `S/R2` en la posición 13 se rechaza porque CC64 solo está verificado para las
  posiciones 0..10: para cambiar `S/R2` usá las herramientas de preset guardado
  (`set_params`/`set_block_enabled`), que respaldan, escriben y releen para verificar.
  El volumen del preset de un preset guardado se cambia con `set_params` usando el bloque
  especial `PRESET`: `{"block": "PRESET", "param": "volume_db", "value": -3, "scenes": [1, 2]}`
  (entero -12..12 dB, escribe el byte 342 solo en las escenas indicadas, con respaldo y
  relectura). `read_preset`, la biblioteca y las exportaciones informan
  `preset_volume_db` por escena; `spec-drift` reporta una diferencia de volumen como
  "distinto" y `spec-sync` no la aplica.
- Límites: no se observaron `type 9 model 1` ni `type 41 model 0`; encender `S/R2` en
  hardware no está probado (solo se editan sus bytes con la advertencia).

## AMP

| Offset (AMP en posición 4) | Campo | Evidencia |
|---|---|---|
| 136 | Modelo, índice desde 0 (número en NUX Audio menos 1) | Jazz Clean (1) = 0, Deluxe Rvb (2) = 1, SLO 100 (14) = 13 |
| 137 en adelante | Perillas en el orden de NUX Audio | Jazz Clean: INPUTS, BRIGHT, GAIN (139); Deluxe Rvb: INPUTS, GAIN (138), BASS, TREBLE |

Al cambiar el modelo de AMP, NUX Audio reinicia las perillas al valor por defecto del
modelo nuevo y cambia el IR asociado (bytes 145 a 147, 191 y 198 cambiaron junto con el
modelo; 191 y 198 caen en el bloque IR de la posición 7).

## Archivo de un preset (.mg50Preset)

NUX Audio exporta cada preset como un archivo de 1485 bytes:

| Bytes | Contenido |
|---|---|
| 0 a 15 | `NUXGeneralData`, 00, 02 |
| 16 a 19 | largo total del archivo (u32, little endian) |
| 20 a 35 | 16 bytes distintos en cada archivo; no son el MD5 de ninguna parte del archivo |
| 36 a 67 | `NMG-50` y metadatos; en 64 la cantidad de secciones (2 = preset + INFO) |
| 68 a 1236 | el bloque del preset, idéntico byte a byte al del respaldo completo |
| 1237 al final | sección INFO con el JSON de versión |

Prueba del 2026-12-11: un archivo hecho copiando la cabecera de otro export y cambiando
el bloque (nombre y S/R) dejó a NUX Audio cargando sin terminar al importarlo, y el slot
no cambió. Lo más probable es que los bytes 20 a 35 verifiquen el contenido con una
clave que no conocemos, así que escribir presets por archivo queda descartado por ahora.

## Otros

| Offset | Campo |
|---|---|
| 398 | Nombre del preset en ASCII, terminado en 0, repetido en 741 y 1084 |

Amps DeepImage: el byte de modelo 28 a 71 sigue el orden de la tabla del manual
(V1.0.8, "AMP / DEEPIMAGE"), en `backup.IMAGE_AMP_ORDER`; se muestran como "IMG nombre".
Confirmado con nombres de presets de fábrica (60 en "LT Astoria" = Mars Asto 50 HG, 63 en
"LT Doomor" = Ora Dual Dark CHB, 68 en el preset de bajo "Lo Octo" = AMG SVT Pro Bass).
Bytes: 0 gain, 1 volume, 2 y 3 desconocidos (50 en todos los de fábrica), perillas de tono
desde el 4. El manual no da offsets de bytes, solo nombres y orden de perillas.
Perillas de `FIREMAN HBE` (DeepImage): el manual pág. 16 lista gain, volume, bass, middle
y treble; `TK FAL RHYTHM` lista gain, volume, bass y treble (sin middle). El catálogo
sigue la tabla impresa. (Una revisión interna previa atribuyó middle a `TK FAL RHYTHM`;
el render de la página 16 confirma que no lo tiene y que `FIREMAN HBE` sí.)

Contraste con los manuales oficiales (PDF en inglés `NUX_MG50Li_UserManual_English.pdf` y
guía rápida en español `NUX_MG50Li_QuickStartGuide_Spanish.pdf`):

- La tabla "Parameter Table for Built-in Effects of MG-50Li (Firmware V1.0.8)" del manual
  en inglés (págs. 15-17) lista 28 filas `AMP / MODELING` y 44 filas `AMP / DEEPIMAGE`, en
  el mismo orden y cantidad que `backup.AMP_ORDER` (28) e `backup.IMAGE_AMP_ORDER` (44).
  La página de especificaciones del mismo manual (pág. 13, "27 White-box Modeling Amps, 33
  DeepImage Amps, 30 User Amps") y la guía rápida en español (pág. 9, "27 de Modelado
  White-box, 33 Deepimage, 30 de Usuario") contradicen la tabla de parámetros y al código.
  El código sigue la tabla de parámetros (28 y 44); la contradicción del manual queda
  anotada y no cambia el mapeo de bytes.
- Perillas de `IMG PV 5150` (manual pág. 16): la tabla lista gain, volume, bass, middle,
  treble, pres. y depth; el código solo muestra `gain` y `volume` porque los bytes
  observados en la pedalera no calzan con ese orden. Perillas de `IMG XTC Blue` e
  `IMG XTC Red` (manual pág. 17): la tabla lista gain, volume, bass, middle y treble; el
  catálogo interno (`CATALOG["AMP_IMAGE"]`) sigue esa tabla de cinco perillas, pero
  `image_amp_controls` las deja solo en `gain` y `volume` porque sus bytes no están
  confirmados. No se inventan más perillas ni se habilita escritura.
- Ajustes globales y otras discrepancias con el manual:
  - Output Mode: **verificado en NUX Audio 1.1.7 (Settings, 2026-12-14)**: 9 opciones
    `Studio Direct(Line/Phones)` (sin espacio antes del paréntesis), `Combo 1x12 Return`,
    `Combo 1x12 Input`, `Combo 2x12 Return`, `Combo 2x12 Input`, `Stack 4x12 Return`,
    `Stack 4x12 Input`, `Bass Amp`, `Bass Amp (No Tweeter)`. El catálogo usa esas grafías;
    `Studio Direct (Line/Phones)` con espacio es alias (`OUTPUT_MODE_ALIASES`). Las
    antiguas `Combo Front/Rear` y `Stack Front/Rear` no están en el manual y se retiraron.
  - Global EQ: **verificado en NUX Audio 1.1.7**: 7 bandas `100`, `200`, `500`, `1.2K`,
    `2.6K`, `6.4K`, `10K` + HPF (20Hz–1kHz, OFF), LPF (5Hz–20KHz, OFF) y LEVEL. La UI usa
    `200`, no `220`; coincide con el catálogo. El texto del manual "10-band" no coincide
    con su pantalla; no se inventa una octava banda.
  - `PRES.` en la tabla/panel de AMP es *presence*, no volumen de preset. El manual no
    menciona `preset_volume_db` ni ±12 dB: eso viene de firmware 1.1.1 / NUX Audio y de
    las notas del repo. El byte 342 (local, 0-based) de cada escena es el volumen del
    preset: 50 = 0 dB, rango 0..100 ↔ -12..+12 dB. Verificado en 89C el 2026-12-14 con
    NUX Audio 1.1.7: +3 dB → 62, +5 dB → 70, +6 dB → 75; el byte 25 se muestra como
    -6 dB. Es por escena: cambiar el volumen en S1 con el preset 89C y guardar cambió solo
    el byte 342 de la escena 1. Conversión de escritura:
    `raw = floor(50 + dB * 50 / 12)`; lectura: redondear `(raw - 50) * 12 / 50` a dB entero.
  - `language` en `other` no está en la lista de la pág. 10 (S3, TAP, PHONES, PATCH
    ROLLING, PATCH TAIL); se conserva por compatibilidad con versiones posteriores.
  - 99 "preset slots" (pág. 6) vs 150 de fábrica + 147 de usuario = 297 (pág. 13 y guía
    en español pág. 9): son 99 bancos x A/B/C, 297 posiciones; la partición por bancos no está documentada en el manual.
  - "Firmware V1.0.8" (cabecera de la tabla, pág. 14) y "Firmware: v2.3.02" (captura de
    Sistema, pág. 10) conviven en el manual; el protocolo de este repo está verificado
    con firmware 1.1.1 y la coincidencia de nombres/orden se comprobó en 90A-91B y los
    bloques documentados, no en las 28+44 filas completas.
  - POWER AMP/BIAS/CUT/LEVEL de los amps modeling existen en la tabla del manual; el
    constructor USB-MIDI no los expone (copia esos bytes de la sección de potencia de un
    preset de referencia) y los acepta solo la validación `ToneSpec` de macOS.
- El manual (págs. 11-12) describe `.image` como un perfil único de un amp o pedal de
  preamp, `.deepimage` como la combinación de 2 a 6 archivos `.image` para simular los
  controles de GAIN o VOLUME, y la importación de archivos NAM (Neural Amp Modeler) desde
  NUX IMAGE. La especificación (pág. 13; guía rápida pág. 9) declara 30 User Amps, pero
  los manuales no documentan comandos MIDI, nombres de slots, bytes de parámetros ni
  respaldo. `nux_pedal_list_models` y `list-models` incluyen los 44 modelos DeepImage como
  `IMG <nombre>` con sus perillas legibles, pero son solo lectura: no se aceptan en un spec
  y `_writable_controls` rechaza escribir DeepImage. Los amps de usuario (.image o NAM
  cargados) no están mapeados: por MIDI solo se leen sus nombres de 32 bytes (cmd 58,
  `nux_pedal_list_user_amps`); sus parámetros y el número de modelo del bloque AMP no
  están mapeados. En los respaldos locales no hay ningún AMP con modelo >= 72 (el máximo
  observado es 68, `IMG AMG SVT Pro Bass`).

Pendiente: nombres de modelos y perillas de los bloques que no son AMP y los tipos sin
identificar. Solo se verificó presetV 3 (firmware 1.1.1).

## Construir presets desde un diseño (`write-preset`)

`src/nux_mg50_mcp/midi/preset_builder.py` arma las 3 escenas desde un JSON legible
(ejemplos en `presets/specs/`). Lo verificado:

- El orden de modelos y de perillas es el de la tabla del manual (V1.0.8, págs. 14 a 20).
  Coincide con todos los modelos de 90A a 91B, y el JSON `90B_catedral_rebuild.json`
  reconstruye 90B byte a byte.
- IR: el byte de modelo es 0 y la primera perilla es el gabinete: índice en
  `device_catalog.CATALOG["IR"]["slots"]` (60 posiciones, 0 a 59; el manual solo lista
  41 filas de fábrica con nombre en sus págs. 17-18).
  Las posiciones `None` no tienen nombre en el manual: se leen como `#N` y un spec no las
  acepta por nombre. En el último respaldo aparecen los cabs 27, 28 y 43 (`AVE Friedboy
  V30`, `AVE Jeezus Pierce`, `AMP SV212`). Los IRs de usuario son los cabs 60 a 119
  (`U61`..`U120`). Bytes del IR: gabinete, mic, posición, LEVEL, LOW CUT, HIGH CUT, PAN.
  El manual en inglés (pág. 13) y la guía rápida en español (pág. 9) declaran 60 IRs Cyber
  de fábrica y 60 IRs de usuario (L/R), con muestreo de 48 kHz/32 bit y USB 24-bit/48 kHz;
  la tabla de parámetros (págs. 17-18) lista 41 filas con nombre de IR de fábrica (Guitar,
  Bass y Acoustic, con MONO/STEREO, POSITION, MIC o PICKUP, LEVEL, LOW CUT, HIGH CUT y
  PAN), mientras `CATALOG["IR"]["slots"]` tiene 42 nombres en 60 posiciones y 18 huecos
  `None` (separa `Fire412+M75` y `Hiwa412+Fane` donde el manual muestra una sola fila
  `FIRE412+Fane`). Las grafías del manual `F12+V-Type`, `FIRE412+Fane`,
  `MBLSAR+AlnicoRub`, `FPrice112+Ten30` y `FDeluxe112+AlnicoBL` se aceptan como alias de
  `F112+V-Type`, `Fire412+M75`, `MBLStar+AlnicoRub`, `FPrince112+Ten30` y
  `FDeluxe112+AlnicoBlue` sin cambiar el índice de cabina. Los manuales no documentan la
  nomenclatura `U61`..`U120`, el formato
  WAV de usuario (48 kHz PCM 16/24/32 o float32, primeras 2048 muestras invertidas y
  normalizadas a pico 0.20586422) ni el respaldo por MIDI: el formato y la captura 04
  están en `midi/user_ir.py` y `docs/PROTOCOL-MG50LI.md` (un solo WAV observado, 48
  kHz/24 bit; el manual confirma 60 IRs de usuario, no los 120 registros de nombre que
  NUX Audio leyó en la captura 04, posible L/R o banco duplicado sin confirmar).
- MOD y DLY llevan un byte oculto con valor 6 después de sus perillas.
- WAH (tipo 10, mapeo probable): modelos Clyde, Cry BB y V847 sin perillas; Horse Wah con
  `contour` (0..100) y `range` (1..6); Octave-Shift con `mode` (0..1, up/down). P.L
  (tipo 12, mapeo probable): modelo `P.L` con `min` (0..50) y `max` (51..100). El
  constructor avisa que el mapeo es probable y valida los rangos; el id de tipo 10/12
  sigue sin confirmarse en NUX Audio. Alias del manual aceptados sin cambiar modelos ni
  bytes: `HOSE WAH` -> `Horse Wah`, `OCTAE-SHIFT` -> `Octave-Shift`; en MOD `CT-2` ->
  `CE-2` (índice 1) y en DLY `Digital Delay` -> `Digi Delay` (índice 1); `PL` y `P.L`
  son alias del bloque. En EFX `Blues Drv` = level/tone/gain y `Crunch` =
  volume/tone/gain; Touch Wah usa `up/down` (alias `direction`); MOD usa `cho/ch/fl`,
  `ch/vib` y `minor/major` (alias `mode`).
- Ruteo paralelo: `{"block": "DIV"}` y `{"block": "MIX"}` en `chain` y la rama B en
  `branch_b` (hasta 7 bloques). En las escenas, la copia de un bloque que ya está en la fila
  de arriba se llama `AMP2`, `IR2`, etc. Ejemplos: `presets/specs/99C_jc_ac_doble.json` y
  `presets/specs/99C_fuzz_paralelo.json`. El chequeo previo avisa si una rama tiene AMP sin
  IR después.
- Después de la cadena: EXP en el byte 308 de la escena (tipo de bloque, modelo, perilla),
  nombre en 318 (hasta 16 caracteres). El resto (CTRL = TAP) se copia de una plantilla.
- Lo que el manual no nombra o el constructor USB-MIDI no expone (sección de potencia del
  amp: POWER AMP/BIAS/CUT/LEVEL, bytes ocultos) se copia del patrón más común del mismo
  modelo en un respaldo.

`nux-mg50 write-preset SPEC.json --reference RESPALDO --dry-run` solo arma y muestra. Sin
`--dry-run` escribe, pero solo en un slot que la pedalera reporte como `USER'S EMPTY`,
guarda antes lo que había en `--backup` y relee para verificar.

El spec admite las claves `slot`, `name`, `exp`, `exp2`, `ctrl`, `chain`, `branch_b`,
`scenes` y `preset_volume_db` (y en cada bloque `block`, `model`, `params`, `enabled`; en
los cambios por escena `off`, `on`, `params`, `models` y `preset_volume_db`). Las claves
desconocidas se rechazan en `build_scenes` (por tanto también en `preview-preset` y
`write-preset`) y `lint_spec` las advierte, en vez de ignorarlas en silencio.
`preset_volume_db` es un entero de -12 a 12 dB: el valor de arriba aplica a las tres
escenas y el de una escena lo pisa; si no se indica, el constructor escribe 50 (0 dB).
El rango y la conversión son los verificados en 89C (ver arriba): `raw = floor(50 + dB * 50
/ 12)`, y al leer cada escena informa `preset_volume_db` redondeado a dB entero. Se rechazan
decimales, booleanos, textos y valores fuera de -12..12. `preset_volume_db` no viene del
manual (que no lo menciona): es firmware 1.1.1 / NUX Audio, y `PRES.` en la tabla de AMP es
*presence*.

## Sincronizar specs tras nivelar o calibrar el gate (`spec-sync`)

`nux-mg50 spec-sync [slots]` (tool MCP `nux_pedal_spec_sync`) lee lo que `spec-drift`
detecta como "solo ajustes de nivel o gate" (EFX `level`/`output`/`volume`/`vol`, IR
`level`, AMP `master`, NG `sens`) y lleva esos valores de la pedalera a los JSON de
`presets/specs`, solo archivos y nunca a la pedalera. Por defecto es un plan (dry-run)
con los cambios `de -> a`; con `--apply` reescribe cada spec elegible añadiendo
overrides por escena bajo `scenes.<n>.params.<bloque>`, conservando el formato, los
saltos de línea y el orden de las claves existentes, y comprueba que la spec reconstruida
ya no tenga diferencias tuned. Las specs con cambios "distinto" y las duplicadas del
mismo slot se omiten salvo `--include-distinct` / `--include-duplicates` (y aun con la
bandera solo se cambian las claves tuned, no las otras diferencias). No requiere pedalera.
