# Protocolo USB-MIDI de la MG-50Li (firmware 1.1.1)

Sale de una captura USBPcap de NUX Audio hecha el 2026-12-11
(`respaldo\mapeo\usb_capture_01.pcap`). En esos 40 s NUX Audio abrió, leyó todo, cambió
GAIN de S1 en 89C y guardó 89C.

`nux-mg50 decode-capture <archivo.pcap>` resume una captura. Todo lo de abajo está
implementado en `src/nux_mg50_mcp/midi/mg50_protocol.py`. Solo `read-preset` y
`live-cc-test` abren los puertos MIDI; el resto solo arma y lee bytes.

## Lo esencial

- **La pedalera no habla sola:** solo responde a pedidos. En una escucha pasiva de 120 s
  no mandó nada.
- **SysEx:** `F0 00 21 7A 70 <cmd> <op> <payload> F7`. `op`: 00 pedido (read_request), 01 escritura (write),
  02 respuesta (data), 03 confirmación de escritura (ack).
- **Payload:** bytes de 8 bits empaquetados en bytes MIDI de 7 bits, empezando por el bit
  menos significativo (LSB primero). Ejemplo: siete bytes de valor 50 quedan como
  `32 64 48 11 23 46 0C 19`.
- **Identidad:** NUX Audio manda `F0 00 21 7A 00 F7` y la pedalera responde con la fecha
  `20260723` y la versión. Con `F0 00 21 7A 60 F7` responde `MG-50`.

## Presets (cmd 0B guardado, 0C edit buffer)

Payload desempaquetado:

| Bytes | Campo |
|---|---|
| 0 a 1 | índice del preset, u16 LE (0 = 01A ... 266 = 89C ... 296 = 99C) |
| 2 | escena, 0 a 2 |
| 3 | 0 |
| 4 a 7 | offset dentro de la escena, u32 LE: 0, 136 o 272 |
| 8 a 11 | tamaño de la escena, u32 LE: 343 (0 en el primer pedido) |
| 12 en adelante | hasta 136 bytes de la escena (solo en respuesta y escritura) |

Para listar los nombres basta con pedir el último trozo de S1 con 0B, operación
00, offset 272 y tamaño 343. Los bytes 46 a 69 de esos 71 bytes corresponden
al nombre (318 a 341 en la escena). Verificado en las 297 posiciones por USB
sin cambiar de preset. El visor intercala estas consultas con el sondeo del panel.

Cada escena completa se pide en 3 trozos (136 + 136 + 71 bytes), así que un preset son 9 mensajes.
Los 343 bytes de una escena son idénticos a los 343 bytes que el respaldo
`.mg50AllPreset` guarda en `80 + 343 × escena` del bloque del preset. Se verificó en 890
de 891 escenas; la que no coincidió difería solo en el S/R que se acababa de apagar. Por
eso el mismo lector de bloques (`docs/PRESET-MAP.md`) sirve para lo que llega por MIDI.

El byte de tipo de un bloque usa los 5 bits bajos para el tipo y los bits altos para la
instancia (`0x20` = segunda instancia). En S/R la pedalera devuelve en las capturas 01 y 04
el tipo 41 (`0x20 | 9`) con modelo 1 en los presets 18B/60B (PAX METOFGOD), como "S/R Ch 2":
bytes `[mode, send, return]` verificados en 89C (ver `PRESET-MAP.md`, sección S/R Ch 2).

Para guardar, NUX Audio manda los 9 trozos con `op` 01 y la pedalera confirma cada uno con
`op` 03. Las escrituras del 89C llevaban GAIN 52 en S1, que fue lo que se movió.

### Prueba de guardado: `slot-write-test`

`nux-mg50 slot-write-test 89C --value 40 --backup <nuevo.json>` (solo acepta 89C):

1. Lee el 89C guardado y lo escribe en `--backup` antes de mandar nada (no pisa un
   archivo existente).
2. Cambia solo GAIN de la escena 1 (busca el bloque AMP por tipo) y manda las 9
   escrituras (`op` 01), esperando el `op` 03 de cada una. Los mensajes son idénticos byte
   a byte a los 9 que mandó NUX Audio al guardar en la captura.
3. Relee el slot y verifica que quedó igual a lo escrito.
4. Siempre vuelve a escribir el original y lo verifica, aunque un paso falle. Si aun así
   falla, `nux-mg50 slot-restore 89C --from <respaldo.json>` vuelve a escribir el respaldo.

`_Pedal` rechaza cualquier escritura que no sea al índice habilitado para esa prueba.

## Cambios en vivo

Mover una perilla no usa SysEx, sino Control Change por el canal 16 (`BF`). Al tocar GAIN
NUX Audio mandó `BF 40 03` (CC 64 = 3, probablemente elige el bloque AMP) y después
`BF 45 <valor>` (CC 69) con cada valor.

### Prueba en vivo: `live-cc-test`

`nux-mg50 live-cc-test 89C --value 40` (solo acepta 89C, el slot de prueba):

1. Lee el 89C guardado (cmd 0B) y el edit buffer (cmd 0C). Si no son iguales, se detiene:
   la pedalera no está en 89C o tiene cambios sin guardar.
2. Manda `BF 40 03` y `BF 45 <valor>`, lo mismo que NUX Audio al mover GAIN.
3. Relee el edit buffer y reporta qué bytes cambiaron.
4. Si cambió un solo byte, devuelve el valor original por el mismo CC y verifica.
5. Relee el 89C guardado para confirmar que no cambió.

Nunca manda una escritura SysEx (`op` 01): solo pedidos de lectura y esos dos CC. La
escritura del edit buffer por SysEx (cmd 0C, `op` 01) no aparece en la captura, así que
sigue sin probarse.

## Otros comandos vistos, sin decodificar

| cmd | Veces | Probable |
|---|---|---|
| 03 | 2 | preset actual |
| 04, 14, 15 | 2 | estado y ajustes globales |
| 57 | 240 | IRs de usuario (ver abajo) |
| 58 | 60 | nombres de User Amps (`USER AMP 01`, ver abajo) |
| 78 | 2 | tabla de tamaños |

## Controles CTRL/EXP en la escena (verificado 2026-12-12, captura 02)

Bytes 308..317 de cada escena:

| Byte | Fila en NUX Audio (CTRL/EXP) | Contenido |
|------|------------------------------|-----------|
| 308..310 | 1, EXP integrado | tipo de bloque, modelo, perilla (15,0,0 = nada) |
| 311..313 | 2, EXP externo | igual que 308..310 |
| 314, 315 | 3, CTRL externo | dos destinos |
| 316 | 4, footswitch CTRL | un destino |
| 317 | sin usar visto | 15 |

Destino: byte de tipo del bloque (DLY1 = 7, RVB1 = 8, con bits de instancia), 15 = nada,
16 = TAP, 17 = SCENE. NUX Audio lo cambia en vivo con CC97 = byte - 308 y CC98 = valor
(canal 16).

### Asignación temporal del pulsador CTRL (2026-12-17)

En la captura 02, NUX Audio mandó `BF 61 08` y unos 12 ms después
`BF 62 10` para TAP o `BF 62 11` para SCENE. El visor admite solo esos dos
pares completos, sin habilitar CC97 o CC98 aislados. La prueba física en S1
partió de tres escenas con TAP y sin ediciones. Al asignar SCENE cambió solo
el byte 316 de S1, de 16 a 17. Al volver a TAP coincidieron las tres escenas
del buffer con el respaldo y se verificó que el preset guardado seguía intacto.
La comprobación independiente de S2 y S3 se hizo con MIDI simulado.

## Posición y escena del panel (capturas 01 y 04, comprobación física del 2026-12-16)

La consulta fija de NUX Audio `F0 00 21 7A 70 15 00 F7` devuelve
`F0 00 21 7A 70 15 02`, ocho bytes MIDI y `F7`. Sobre esos ocho bytes,
sin aplicar `unpack7`, el índice de preset es `p[1] | (p[2] << 7)` (0 a 296)
y la escena es `p[3] + 1`. Por ejemplo, `02 23 02 00 00 00 00 00` indica
98A S1. Se descartan longitudes, índices y escenas fuera de rango.

La selección física S2 → S3 → S1 emitió `BF 5D 01`, `BF 5D 02` y
`BF 5D 00`. El cuarto byte del estado tomó los valores 1, 2 y 0.
El visor comprueba posición y escena antes y después de leer el buffer
0C. Así también detecta una selección que no altera los bytes del preset.
El evento CC93 por sí solo no confirma una orden ni inicia otro envío.

## Edición en vivo por CC, canal 16 (captura 02; probado sin NUX Audio el 2026-12-12)

- CC84 = número de preset - 1 (01..99 → 0..98) y CC85 = A/B/C (0..2): cambia el preset.
- CC93 = escena (0..2). CC92 = bloque seleccionado en la pantalla de NUX Audio.
- CC64 = posición del bloque en la cadena (0..10 verificado; la cadena tiene 16), luego CC68 + i = perilla i (byte 3 + i
  del bloque) o CC65 = encendido (1) / apagado (0). Solo cambia la escena activa del
  edit buffer; nada se guarda (89C guardado quedó idéntico).
- Probado: CC84=89 + CC85=0 carga 90A, así que se llega a todos los slots (Program Change
  solo llega a 43B). CC3=2 no cambió la escena en esa prueba; usar CC93.

## Selección de instrumento y brillo por USB (comprobación física del 2026-12-16)

La consulta exacta `F0 00 21 7A 70 14 00 F7` observada en las capturas de inicio
devuelve 76 bytes. Tras quitar los siete de cabecera y el F7 final, `unpack7`
produce 59 bytes. El índice 1 indica el instrumento activo (0 a 5).
El índice 37 contiene el brillo LCD (0 a 10) y el 38 el
de los pulsadores (0 a 4). Los índices empiezan en cero.

| Ajuste | Envío MIDI en canal 1 | Respuesta CC observada en canal 16 | Prueba con relectura |
|---|---|---|---|
| INPUT TRIM | CC6, instrumento menos uno | CC86 = 0, CC87 = índice | INST.2 a INST.6, regresando a INST.1 tras cada prueba |
| LCD | CC6, 20 + nivel | CC86 = 50, CC87 = nivel | 10 → 9 → 10 |
| Pulsadores | CC6, 31 + nivel | CC86 = 51, CC87 = nivel | 2 → 3 → 2 |

El envío de CC6 para el LCD en canal 16 no modificó el registro. En canal 1
cambió únicamente el byte esperado en cada paso y se recuperó el registro
original. El visor comprueba el resultado con una nueva consulta 14/00.
Al seleccionar el instrumento, solo se modificó el índice 1. Al volver a INST.1
coincidieron el registro completo y las tres escenas de edición. Esta operación
selecciona un ajuste existente. No escribe su nivel en dB.

### Niveles de consola (2026-12-17)

La consulta 14/00 incluye tres valores absolutos de 0 a 100. Con una sola
salida por vez se verificó que cambió únicamente el byte señalado. Tras cada
restauración coincidieron los 59 bytes originales. También se verificaron
la posición y las tres escenas del buffer de edición.

| Salida | Índice desde cero | Envío en canal 1 | Respuesta en canal 16 | Ensayo |
|---|---|---|---|---|
| PHONES | 20 | CC7 | CC86 = 32, CC87 = nivel | 5 → 4 → 5 |
| OUTPUT | 22 | CC8 | CC86 = 34, CC87 = nivel | 100 → 99 → 100 |
| XLR | 24 | CC9 | CC86 = 36, CC87 = nivel | 100 → 99 → 100 |

El visor vuelve a leer el registro para comprobar los tres niveles y silencios.
Las entradas USB quedan sin interpretar.

### Silencios de consola (2026-12-17)

CC6 en canal 1 alterna una única salida. La relectura de 14/00 da 0 para
audio habilitado y 1 para silencio. Cada ida y vuelta cambió un único byte
y recuperó el registro completo, la posición y las tres escenas.

| Salida | Índice en 14/00 | Valor CC6 | Respuesta en canal 16 |
|---|---:|---:|---|
| PHONES | 21 | 40 | CC86 = 33, CC87 = 1 y luego 0 |
| OUTPUT | 23 | 41 | CC86 = 35, CC87 = 1 y luego 0 |
| XLR | 25 | 42 | CC86 = 37, CC87 = 1 y luego 0 |

El cliente solicita el estado deseado. El lector verifica la revisión y relee
la consola antes de alternar. Si ya coincide, no emite CC6. Ante un timeout
solo se repite la lectura, nunca el mensaje de cambio.

El monitor del visor compara muestras consecutivas válidas del registro 14/00.
No publica el registro completo ni genera comandos. Muestra por separado los
pares CC86 y CC87 consecutivos en canal 16 recibidos en hasta 350 ms. Este
intervalo es un filtro del visor. La coincidencia temporal de una pareja y un
cambio de byte no demuestra su correspondencia ni autoriza usarla para escribir.

## Tabla MIDI oficial (NUX Audio, menú "..." > Midi List)

- Program Change: 01A~42C, 43A~84C y 85A~99C, 0..125 / 0..125 / 0..44 (no dice cómo se
  elige el banco; canal 1 sin banco llega a 43B).
- CC3 = escena 0..2. CC6 = sistema (INPUT TRIM 0..5, LCD 20..30, brillo footswitch 31..35,
  Bluetooth 36, Tuner 37, mute PHONES 40, OUTPUT 41, XLR 42). CC7/8/9 = volumen
  PHONES/OUTPUT/XLR, CC11 = loop (0..100).
- CC14 = bloques on/off (par ON, impar OFF): COMP1 2, COMP2 4, GATE1..4 6..12, EFX1..4
  14..20, AMP1/2 22/24, IR1/2 26/28, EQ1..4 30..36, S/R1/2 38/40, MOD1/2 42/44,
  DLY1..3 46..50, RVB1/2 52/54, PL1/2 56/58; DIV-A 60, DIV-B 61, DIV-BOTH 62.
- CC15/16 = DIV A/B level, CC17/18 = MIX A level/pan, CC19/20 = MIX B level/pan.

## IRs de usuario (cmd 57 y 75, captura 04 del 2026-12-13)

NUX Audio cargó un WAV de 48 kHz y 24 bit en U62 (`respaldo\mapeo\usb_capture_04_ir.pcap`,
la pedalera estaba en `USBPcap2`). Lo implementa `midi/user_ir.py`.

Contraste con los manuales oficiales: el manual en inglés (pág. 13) y la guía rápida en
español (pág. 9) declaran 60 IRs Cyber de fábrica y 60 IRs de usuario (L/R), con muestreo
de 48 kHz/32 bit y USB 24-bit/48 kHz, lo que coincide con los 60 slots implementados. Los
manuales no documentan el formato WAV de los IRs de usuario, la normalización, la
nomenclatura U61..U120 ni los 120 registros de nombre que NUX Audio leyó en la captura
04; la tabla de parámetros (págs. 17-18) lista 41 IRs de fábrica con nombre frente a 60
declarados y 42 nombres en `CATALOG["IR"]["slots"]`.

- Hay 60 IRs de usuario: slots 0..59, que NUX Audio muestra como U61..U120. En un preset
  el número de modelo del bloque IR es `60 + slot` (el CC en vivo que eligió U62 mandó 61).
- cmd 57, payload empaquetado en 7 bit con cabecera de 12 bytes:
  `u8 slot, u8 0, u16 parte, u32 offset, u32 tamaño total`.
  - Parte 1: la respuesta al impulso, 8192 bytes = 2048 float32 little endian, en trozos
    de 136 bytes (60 trozos y uno final de 32).
  - Parte 3: escribe el registro de nombre (36 bytes: `u32 1` si hay IR, 0 si está vacío,
    y el nombre de hasta 32 bytes rellenado con ceros; NUX Audio lo cortó a 16 letras).
  - Parte 4: lee el registro de nombre. Al conectar, NUX Audio lee los 120 ids en orden
    intercalado `n, n+60` (`0, 60, 1, 61, ..., 59, 119`) y la respuesta trae total 36
    (los 36 bytes del registro de nombre).
  - Cada escritura (op 01) se confirma con op 03 y la misma cabecera.
- El impulso son las primeras 2048 muestras del WAV (42,7 ms), **al revés**, por
  0,20586422. El WAV tenía pico 1,0; el MCP normaliza el pico a ese valor y así reproduce
  lo que mandó NUX Audio (95 % de los floats idénticos, el resto a un paso de float32).
  Con un solo archivo no se sabe si NUX Audio normaliza el pico o usa una constante.
- cmd 75 (bytes crudos, sin empaquetar) enmarca la carga, cada uno con su ack:
  `00 00 5B 64 0A` antes, `00 00 5B 64 14 <slot> 01` y `00 00 5B 64 0B` después. El del
  medio se infiere como "el slot tiene IR nuevo": solo se vio con slot 1.
- No se vio lectura del impulso: no se puede respaldar el IR anterior, solo su nombre.

## User Amps (cmd 58, capturas 01 y 04)

Capturas `usb_capture_01.pcap` (60 lecturas, dos pasadas sobre slots 0..29) y
`usb_capture_04_ir.pcap` (30 lecturas, una pasada). Lo implementa `midi/user_amp.py`.
Es solo lectura de nombres: no hay ninguna escritura (`op` 01) de cmd 58 observada.

El manual en inglés (págs. 11-12) describe `.image`, `.deepimage` (combinación de 2 a 6
`.image` para simular GAIN/VOLUME) y la importación de NAM desde NUX IMAGE; la
especificación (pág. 13; guía rápida en español pág. 9) declara 30 User Amps, que coincide
con los 30 slots. Los manuales no documentan comandos MIDI, nombres de slots, bytes de
parámetros ni respaldo de User Amps; todo lo de cmd 58 sale de las capturas.

- Hay 30 User Amps: slots 0..29. El payload desempaquetado empieza con una cabecera de
  12 bytes: `u8 0, u8 slot, u16 parte, u32 offset, u32 tamaño total` (el slot va en el
  byte 1; la cabecera es distinta de la de cmd 57, que lleva el id en el byte 0).
- La parte 4 lee el nombre. El pedido es `00 <slot> 04 00 00 00 00 00 00 00 00 00`
  (slot 0..29 en el byte 1) y la respuesta es `00 <slot> 04 00 00 00 00 00 80 00 00 00`
  (tamaño total 128) seguida de un registro de 128 bytes.
- El registro empieza con el nombre ASCII en 32 bytes rellenos con ceros
  (`USER AMP 01` .. `USER AMP 30` por defecto). Los 96 bytes restantes son parámetros y
  fueron idénticos en los 30 slots y en ambas capturas (estado por defecto/vacío): no se
  interpretan ni se asigna un modelo de AMP a cada slot.
- `nux-mg50 list-user-amps`, `nux_pedal_list_user_amps` y `nux-mg50 firmware-prep`
  (inventario con `amps.json`) usan este lector. Siguen bloqueadas la carga y la
  escritura de User Amps por MIDI.

## Lectura en vivo del panel (sesión guiada, 21/12/2026)

Prueba de solo lectura en 89C: se leyó cada 100 ms el panel, el buffer de edición y el
registro 14/00 mientras se tocaba la pedalera.

| Control de la pedalera | Dónde cambia | Notas |
|---|---|---|
| Perilla 1 en el inicio (volumen del preset) | byte 342 de la escena activa | 50 = 0 dB; solo cambia la escena en uso |
| TAP (tempo) | byte 291 de las tres escenas | el valor es el BPM (73 = 073 en pantalla) |
| Perilla 3 en el inicio (XLR) | índice 24 del registro 14/00 | 0..100 |
| Perilla 4 en el inicio (auriculares) | índice 20 del registro 14/00 | 0..100 |
| Perilla 2 en el inicio | nada | no tiene función en esa pantalla |
| Cambio de escena | byte 3 del panel | 0..2 |

Ninguna orden en vivo conocida cambia el byte 342 ni el 291: el visor los muestra pero
no los envía.
