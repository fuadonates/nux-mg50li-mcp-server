# NUX MG-50Li: mapeo completo (firmware V1.1.1)

Referencia única de todo lo que la pedalera hace, cruzando manual inglés (21 págs, tabla de efectos V1.0.8), guía rápida en español (9 págs), notas de V1.1.1, NUX Audio V1.1.7, reseñas y lo verificado en tu pedalera por USB-MIDI. Actualizado al 2026-12-19 (repo del MCP hasta el PR 73).

## Cómo leer las marcas

| Marca | Significa |
|---|---|
| **[V]** | Verificado en tu pedalera (USB-MIDI, REAMP, NUX Audio o tú en pantalla) |
| **[M pX]** | Lo dice el manual inglés, página X del PDF. **[ES pX]** guía en español |
| **[N]** | Notas oficiales de versión V1.1.1 |
| **[R]** | Reseña o tienda (MusicRadar, Andertons), no oficial |
| **[!]** | Contradicción entre fuentes |
| **[?]** | Sin confirmar |

Columna **MCP** (servidor de tu PC, USB-MIDI, Windows):
**Sí** = lo controla y relee. **Parcial** = lo controla con límites. **Envía** = manda el comando sin poder releerlo. **Lectura** = solo lee. **No** = se hace en la pedalera, NUX Audio o NUX IMAGE. Las herramientas `nux_set_*` del driver de macOS (vía NUX Audio) no cuentan aquí porque no corren en tu Windows.

---

## 1. Especificaciones [M p13, ES p9]

| Dato | Valor |
|---|---|
| Procesamiento | Digital, 48 kHz, coma flotante 32 bit, AD/DA 24 bit [ES p1] |
| Latencia | Mínimo 3 ms |
| Presets | 297 = 99 bancos x A/B/C. 150 de fábrica + 147 de usuario [!] (el manual pág. 6 dice "99 preset slots": son bancos) |
| Bloques | Hasta 14 bloques a la vez. Tipos que nombra el manual: NG, CMP, EFX, AMP, EQ, S/R, IR, DLY, RVB, WAH, MOD, PL (12; con DIV y MIX del paralelo son 14) |
| Cadena | Serie, Paralela, Dividida (Split). 2 amps y hasta 4 IR (L/R) |
| IR | Cyber IR L/R estéreo con mic, posición y distancia. 60 de fábrica + 60 de usuario |
| Amps | 27 modelado "white-box" + 33 DeepImage + 30 de usuario [!] (la tabla del propio manual lista 28 y 44: ver sección 17) |
| USB | USB-C: audio 24 bit/48 kHz, MIDI (editor), firmware |
| Bluetooth | Módulo NBT-1 incluido, control por app (y audio BT [ES p2]) |
| Expresión | Pedal EXP integrado + jack para EXP externo o NMP-2 Lite |
| Bypass | Buffered |
| Impedancias | Input/Return 1 MΩ, Aux 10 kΩ, Output L/R 1 kΩ, XLR 440 Ω, Send 1 kΩ, Phones 10 Ω |
| Rango dinámico | 110 dB |
| Alimentación | 12 V DC 1,5 A centro negativo, consumo < 1400 mA |
| Batería | Litio interna recargable, unas 5 h por carga [R]. Ni el manual inglés ni la tabla de specs la mencionan; la guía en español sí [!] |
| Tamaño y peso | 393 x 210 x 72 mm, 2,8 kg |
| Pantalla | LCD color 5", legible al sol |
| En la caja | Guía rápida, cable USB, cable de conversión MIDI, fuente, sticker, NBT-1, funda |

## 2. Entradas y salidas [ES p2, M p4]

| Jack | Uso | MCP |
|---|---|---|
| INPUT | Guitarra o bajo, mono, 1 MΩ | No aplica |
| AUX IN (3,5 mm) | Reproductor de música | No |
| SEND/RETURN 1 y 2 | Dos loops de efectos. También como SEND/RETURN L/R para un efecto estéreo | Bloque S/R (sección 7) |
| OUTPUT L/MONO y R | Ampli o mesa. Mono: solo L/MONO | Volumen y mute (sección 12) |
| XLR L/R (DI) | PA o interfaz. Switch GND LIFT (normal OFF, LIFT si hay zumbido) y perilla DI OUT LEVEL | Volumen y mute |
| PHONES (3,5 mm) | Audífonos. Sigue a OUTPUT o XLR (GLOBAL > OTHER) | Volumen y mute |
| EXP | Pedal de expresión o footswitch externo (NMP-2 Lite) | EXP2 y CTRL externo (sección 9) |
| MIDI IN / MIDI OUT | Controlador MIDI. Usa el "cable de conversión MIDI" incluido (jack mini, no DIN de 5 pines [?]) | No probado |
| USB-C (NBT-1) | Solo para el módulo Bluetooth | No |
| USB-C (PC) | Audio, MIDI, firmware. **Tu MCP usa este** [V] | Base de todo |
| Power + switch | 12 V y encendido. Gancho para asegurar el cable | No |

## 3. Panel y controles [M p3, ES p2] [V]

| Control | Toque | Mantener / girar |
|---|---|---|
| Botón Edit (lápiz) | Editar el bloque | Cambiar categoría y modelo [V visor PR 67] |
| Botón Back | Atrás | Volver a inicio |
| Botón Save | | Mantener brevemente: guardar |
| Botón Global (engranaje) | Menú GLOBAL | |
| Perilla grande EDIT/PARA | Entrar a la cadena, encender/apagar bloque, cambiar página | Girar: banco en inicio; navegar GLOBAL [V Fuad 2026-12-10] |
| MASTER | Volumen general | |
| SEL + Perillas 1 a 4 | Ajustan parámetros en edición; atajos en inicio (sección 5) | Presionar y girar en edición de cadena |
| Footswitches DOWN / UP | Banco | Juntos: ver sección 4 |
| A / B / C | Preset, escena o stomp según modo | |
| CTRL | Función asignada | Mantener: afinador |
| Pedal EXP | Expresión | Pisar a fondo: activa/desactiva |
| Vúmetros IN/OUT | Nivel de entrada y salida | |

Serigrafía entre DOWN y UP: "STOMP / HOLD FOR LOOPER" [M p6, ampliada].

## 4. Modos de uso [M p6]

| Modo | Cómo entrar | Qué hace A/B/C | MCP |
|---|---|---|---|
| PRESET (por defecto) | | DOWN/UP cambian banco (el número parpadea), A/B/C elige | **Sí**: `nux_pedal_select_preset` (CC84/85, cualquier slot) [V] |
| SCENE | DOWN+UP a la vez **una vez** [M p6] | S1/S2/S3 del preset (S3 viene desactivada) | **Sí**: `nux_pedal_live_scene` (CC93) [V] |
| STOMP | DOWN+UP **dos veces** o presionar SEL [M p6] | Bloques on/off. Un switch puede manejar varios bloques. Perilla 1 = UNASSIGN, Perilla 2 = LATCH (cambia solo mientras mantienes) | **No** (asignar stomps no está en USB) |
| LOOPER | Mantener DOWN+UP 1 s | A = grabar/reproducir/overdub, B = parar, mantener B = borrar, C = salir | **Envía** volumen del loop (CC11). Grabar y reproducir: **No** |
| TUNER | Mantener CTRL | | **Envía**: CC6=37 alterna, sin relectura |

**[!] DOWN+UP una vez:** la pág. 6 dice SCENE; la pág. 5, la guía en español y la serigrafía dicen STOMP. 3 de 4 fuentes dicen STOMP. Prueba de 10 segundos en la pedalera (sección 17).

**Looper** [M p6]: 30 s estéreo. Opciones en pantalla: N.R. (graba al pisar), A.R. (graba al detectar señal), PRE (antes de la cadena, seco), POST (al final, con efectos), VOLUME. La app móvil también lo maneja [R].

**Afinador** [M p7]: SEL = salida ON/OFF (mute), Perilla 1 = modo Chromatic, G-STD, G-CPS, BASS; Perilla 2 = afinación bajada b/bb (solo Guitar/Bass); Perilla 4 = A4 de 430 a 450 Hz. [?] Salir: CTRL o Back.

## 5. Atajos desde la pantalla de inicio [M p5, ES p5]

| Presionar | Abre |
|---|---|
| Perilla 1 | CTRL/EXP del preset actual |
| Perilla 2 | IMAGE (perfilado con NUX IMAGE abierto). En V1.1.1 la Perilla 2 maneja el volumen del preset ±12 dB [N] [?] (no está claro si reemplaza el atajo) |
| Perilla 3 | INPUT TRIM (6 ajustes por instrumento) |
| Perilla 4 | OUTPUT CONSOLE (volúmenes y USB) |
| SEL | Modo STOMP |
| EDIT/PARA | Edición de cadena |

En edición de cadena [M p5]: presionar y girar SEL = estilo (Single, Parallel, Split); Perillas 1 y 2 = módulo y modelo; Perilla 3 = mover el bloque; Perilla 4 = copiar y pegar ajustes del bloque.

## 6. Cadena y ruteo

| Dato | Detalle | MCP |
|---|---|---|
| Posiciones | 16 por escena: fila de arriba 0 a 7, fila de abajo 9 a 15 (la 8 no se usa) [V] | |
| Serie | Una fila | **Sí** [V] |
| Paralelo (Parallel) | DIV separa A y B, MIX las une. Rama A entre DIV y MIX, rama B = fila de abajo. DIV: A level, B level. MIX: A level/pan, B level/pan [V REAMP 89C] | **Sí** (`branch_b`) [V] |
| Split | A sale por OUTPUT y B por XLR [M p5] | **No** (solo driver macOS) |
| Segunda copia de bloque | AMP2, IR2, DLY2... (tipo + 32) [V] | **Sí** |
| EXP o CTRL sobre DIV | Deja mudo el paralelo [V]. No usar | Avisa |
| Volumen de preset | ±12 dB por escena (V1.1.1) [N] [V byte 342] | **Sí** (`set_params PRESET volume_db`) |

## 7. Bloques y modelos con parámetros

Orden y perillas de la tabla del manual (V1.0.8, págs. 14 a 20) con nombres de V1.1.1. Todo lo que dice "Sí" se escribe en presets guardados con respaldo y relectura [V].

### NG (Noise Gate), 4 instancias. MCP: **Sí**
| Modelo | Parámetros |
|---|---|
| Noise Gate | SENS, DECAY |
| Hum Noise | FREQ (50/60 Hz), HARMO (odd/even), MODE (slight/severe) |

Calibración automática por REAMP: `nux_pedal_calibrate_gate` [V].

### CMP (compresor), 2 instancias. MCP: **Sí**
| Modelo | Parámetros |
|---|---|
| Rose Comp | SUSTAIN, LEVEL |
| K Comp | SUSTAIN, LEVEL, CLIPPING |
| Studio Comp | THR, RATIO, GAIN, RELEASE |

### EFX (drive, boost, fuzz, octava), 4 instancias. MCP: **Sí**
| Modelo | Parámetros |
|---|---|
| Distortion+ | OUTPUT, SENSITIVITY |
| RC Boost, AC Boost | GAIN, VOL, BASS, TREBLE |
| Dist One, Turbo OD, OD/Dist | LEVEL, TONE, DRIVE |
| T Screamer, Red Dirt, Screamer | DRIVE, TONE, LEVEL |
| Blues Drv | LEVEL, TONE, GAIN |
| Crunch | VOLUME, TONE, GAIN |
| Morning Drv, Full-OD HP, Full-OD LP | VOLUME, DRIVE, TONE |
| British OD | DRIVE, TONE, VOLUME |
| Eat Dist | DISTORTION, FILTER, VOLUME |
| Muff Fuzz | VOLUME, TONE, SUSTAIN |
| Katana | BOOST (on/off), VOLUME |
| Red Fuzz | GAIN, TONE, OUTPUT |
| ST Singer | VOLUME, GAIN, FILTER |
| Touch Wah | TYPE (cry, vx, full, talk), DECAY, SENS, UP/DOWN, LEVEL |
| Nob ODR | DRIVE, LEVEL, SPECTRUM |
| Crazy Pro OD | VOLUME, DRIVE, BASS, TREBLE |
| Horseman OD | GAIN, TREBLE, OUTPUT |
| Riv Blueflog Stack / Combo | LEVEL, GAIN, TONE |
| 80s' Dist | LEVEL, TONE, DIST |
| 90s' Heavy Dist | LEVEL, BASS, TREBLE, DIST |
| Oct Bassline | DRY, RANGE, SUB |
| Mono Octave | SUB, DRY, UP |

30 modelos. El orden exacto de bytes por modelo está en `preset_builder.MODELS["EFX"]`.

### AMP de modelado (28 en la lista), 2 instancias. MCP: **Sí**
| Modelos | Parámetros |
|---|---|
| Jazz Clean, Twin Rvb | INPUTS (1/2), BRIGHT, GAIN, BASS, MIDDLE, TREBLE |
| Deluxe Rvb, Mr.Z38, Princetone, Match D30 | INPUTS, GAIN, BASS, TREBLE |
| Vib King | INPUTS, GAIN, BASS, MIDDLE, TREBLE |
| Bassmate | INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, PRES. |
| Tweedy | INPUTS (inst/mic 1/2), INST, MIC, TONE |
| Hiwire | INPUTS, NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, MASTER, PRES. |
| Cali Crunch | INPUTS, VOL1, VOL2, BASS, MIDDLE, TREBLE, MASTER, PRES. |
| Class A15 | INPUTS, GAIN |
| Class A30 | INPUTS, GAIN, BASS, TREBLE |
| Plexi 100W, Plexi 45, 1987 X 50W, Brit Blues | INPUTS (bri./nor. 1/2), NORMAL, BRIGHT, BASS, MIDDLE, TREBLE, PRES. |
| Brit 800 | INPUTS, GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES. |
| SLO 100, Brit 2000, Uber Higain, Vivo | GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES., DEEP |
| Die VH4 | GAIN, BASS, MIDDLE, TREBLE, PRES., DEEP |
| Fireman HBE, Dual Rect | GAIN, MASTER, BASS, MIDDLE, TREBLE, PRES. |
| Budda | GAIN, BASS, TREBLE |
| Lionstar | DRIVE, VOICE, GAIN, BASS, MIDDLE, TREBLE, MASTER, PRES. |
| Stageman | GAIN, BASS, MIDDLE, TREBLE |

**Etapa de potencia** (por amp): Solid State (LEVEL), EL84 (CUT, LEVEL), EL34, 6V6, 6L6 (BIAS, LEVEL). MCP: **No editable** (el builder la copia de un preset real del mismo modelo).
Al cambiar de amp, NUX resetea perillas y cambia el IR asociado si PARA. FOLLOW > "Amp connects default IR" está en ON [M p9] [V].

### AMP DeepImage (44 en la tabla). MCP: **Lectura**
Deluxe Rvb, Class A30, Fireman HBE, PV 5150, Blues Jr Ltd, Super Cham Cln/Lead, Twin Custom15, Hot Road Dlx Nor/Drive, Mars JV410 Cln/Crunch, Match DC30, MB Triple Rect Raw/Vintage/Modern, MB Cali 50 Nor, Ora Rock 50th Lead, TK Fal Rhythm/Lead, TK Gal60 Rhythm/Lead, T-R Exo15, T-R GMaster50 Cln/Lead, T-R DraganLtd OD, T-R Studio Plus Cln, Claymore MkIII Cln/Juicy/Crush, Deezl VH4 HG, Mars VS 8100 HG, Mars Asto 50 HG, MB RA-100 HG, Ora Dual Dark CHA/CHB, Randl Satan HG/HG Fat, Riv Knuckle Tre&Tre, AGL DB700 Bass, AMG SVT Pro Bass, MB Walk Bass, XTC Blue, XTC Red.
Parámetros: GAIN, VOLUME + BASS, (MIDDLE), TREBLE; PV 5150 agrega PRES., DEPTH; bajos agregan MID FREQ. El MCP los lee como "IMG nombre" y rechaza escribirlos [V].

### AMP de usuario (30 slots: .image, .deepimage, NAM). MCP: **Lectura** (solo nombres) [V]

### IR (Cyber IR), 2 instancias L/R. MCP: **Sí**
Parámetros: CAB, MIC, POSICIÓN, LEVEL, LOW CUT, HIGH CUT, PAN. Mics: B52, C414, C3000, DYN421, R121, R122, S57, U87. Posición: cone edge, cone, cap edge, cap. Distancia: 0", 2", 4", 6", 8". Modo mono o estéreo (L-IR y R-IR).
Gabinetes de fábrica: M1960+V30, FBluesDeville112, M425+G12C, M1960+G12M, M1974+G12M, Budda112+AlnicoBlue, MBMK2+EV12, AC15+AlnicoSilver, AC30+AlnicoBlue, F112+V-Type, Die412+V30, MBOS412+V30, Fire412+M75, Hiwa412+Fane, JC120, MBLStar+AlnicoRub, Match412+G12H30, Dr. Z212+G12M, M1960+G1250, MSilverJubilee+G12T, FPrince112+Ten30, SLO412+G12M, FSuperRvb410+CTS, FDeluxe112+AlnicoBlue, FTwinRvb+JenC12K, BOG412+V-Type, F112+EMIGA-SC64, AVE Friedboy V30, AVE Jeezus Pierce, AVE Fuzz Chain, AVE OD Chain, bajo (AGL DB810, AMP SV810, MKB 410, TRC 410, AMP SV410, Bassguy 410, Eden 410, AMP SV212) y acústica (G HBird, G J-15, M D45). 42 con nombre de 60 declarados [!].
IR de usuario U61 a U120 (sección 11).

### EQ, 4 instancias. MCP: **Sí**
| Modelo | Parámetros |
|---|---|
| 6-Band EQ | 100, 220, 500, 1.2k, 2.6k, 6.4k (±15 dB), LEVEL |
| Align EQ | HPF (50/80/160), 110, 340, 660, 1300, 2600, 5000, VOLUME |
| 10-Band EQ | VOL, 31.25, 62.5, 125, 250, 500, 1k, 2k, 4k, 8k, 16k (±12 dB), GAIN |

### S/R (loop de efectos), 2 instancias. MCP: **Sí**
S/R Ch 1 y S/R Ch 2: MODE (branch/serial), SEND, RETURN (50 = 0 dB) [V PRs 52]. **Ojo: S/R encendido sin loop conectado corta el sonido.**

### WAH. MCP: **Parcial** (tipo 10 probable, no confirmado en NUX Audio)
Clyde, Cry BB, V847 (sin perillas, van al EXP), Horse Wah (CONTOUR, RANGE 1 a 6), Octave-Shift (MODE up/down).

### MOD, 2 instancias. MCP: **Sí**
| Modelo | Parámetros |
|---|---|
| CE-1 | INTEN., DEPTH, RATE |
| CE-2 (el manual dice CT-2) | RATE, DEPTH |
| ST.Chorus | INTEN., WIDTH, RATE |
| Vibrator, Tremolo | RATE, DEPTH |
| Detune | SHIFT-L, MIX, SHIFT-R |
| Flanger | LEVEL, RATE, WIDTH, F.BACK |
| Phaser 90 | SPEED |
| Phaser 100 | INTENSITY, SPEED |
| S.C.F | SPEED, WIDTH, CHO/CH/FL, INTEN. |
| U-Vibe | SPEED, VOLUME, INTEN., CH/VIB |
| Rotary | BALANCE, SPEED |
| Harmonist | KEY, MINOR/MAJOR (corregido en V1.1.1 [N]), HARMO, BLEND |
| SCH-1 | RATE, DEPTH, TONE |
| Pan | RATE, DEPTH, WAVEFORM, MIX |

### DLY, 3 instancias. MCP: **Sí**
| Modelo | Parámetros |
|---|---|
| Analog Delay | REPEAT (tiempo), ECHO (feedback), INTEN. (nivel) [V] |
| Digi Delay | E.LEVEL, F.BACK, D.TIME |
| Modulation | TIME, LEVEL, MOD, REPEAT |
| Tape Echo | TIME, LEVEL, REPEAT |
| Reverse | TIME, MIX, F.BACK |
| Pan Delay | TIME, REPEAT, D.LEVEL |
| Phi Delay | MIX, REPEATS, TIME |
| Stereo Delay | L.LEVEL, L.REPEAT, L.TIME, R.LEVEL, R.REPEAT, R.TIME |

Con TAP llega a 2000 ms (30 BPM) en V1.1.1 [N].

### RVB, 2 instancias. MCP: **Sí**
| Modelo | Parámetros |
|---|---|
| Room | DECAY, TONE, LEVEL |
| Hall | DECAY, PRE.D, LIVELINESS, LEVEL |
| Plate, Spring | DECAY, LEVEL |
| Shimmer | MIX, DECAY, SHIM |
| Damp | MIX, DEPTH |

### PL (Pedal de volumen), 2 instancias. MCP: **Parcial** (tipo 12 probable)
P.L: MIN (0 a 50), MAX (51 a 100). Con EXP en talón mutea (fue la causa del "silencio" en algunos presets) [V].

## 8. Escenas

| Dato | Detalle | MCP |
|---|---|---|
| Qué guardan | Cadena completa con valores propios, no solo on/off [V] | **Sí** (spec `scenes`) |
| Cuántas | S1, S2, S3. S3 se activa en GLOBAL > OTHER [M p10] | |
| Cambiar | Modo SCENE, CTRL o EXP asignado a SCENE [M p6] | **Sí** (CC93 en vivo) [V] |
| TAP/SCENE | En V1.1.1 se aplica a S1, S2 y S3 a la vez [N] | |
| Volumen | Cada escena puede tener su volumen ±12 dB [V] | **Sí** |

## 9. CTRL y EXP (Perilla 1 desde inicio) [V]

| Fila en NUX Audio | Control | Destinos | MCP |
|---|---|---|---|
| 1 | EXP integrado | Un parámetro de un bloque (bloque, modelo, perilla), por escena | **Sí** (`nux_pedal_set_exp`) |
| 2 | EXP externo (jack EXP) | Igual que fila 1 | **Parcial** (spec `exp2`: formato inferido, nunca visto en un preset real) |
| 3 | CTRL externo (NMP-2 Lite) | Dos destinos: bloque, TAP o SCENE | **Sí** (`set_ctrl` external1/2) |
| 4 | Footswitch CTRL | Bloque, TAP o SCENE | **Sí** (`set_ctrl`, visor en vivo PR 70) |

Pisar el EXP integrado a fondo lo activa o desactiva [M p3]. Calibración: GLOBAL > EXP IND. > CTRL (mín) > CTRL (máx) > Save [M p8]. V1.1.1 agrega la pestaña Exp Setup en NUX Audio y mejoras en STOMP LATCH y EXP/CTRL [N]. Mirar el EXP en vivo: `nux_pedal_watch_exp` [V].

## 10. Tempo y TAP

| Dato | Detalle | MCP |
|---|---|---|
| TAP | Footswitch CTRL o CTRL externo asignado a TAP [V] | **Sí** (asignar) |
| Alcance | Por preset o global (GLOBAL > OTHER > TAP) [M p10]. Tuyo: Global [V] | **No** |
| Rango | 40 a 240 BPM en NUX Audio; delay hasta 2000 ms (30 BPM) [N] | |
| BPM guardado | | **No** por USB (solo driver macOS) |

## 11. IR de usuario, IMAGE, DeepImage y NAM

| Función | Detalle | MCP |
|---|---|---|
| IR de usuario | 60 slots, U61 a U120 en NUX Audio. El pedal guarda 2048 muestras float a 48 kHz (42,7 ms). Tuyos: U61, U62, U63 = AC30 (Origin Effects) [V] | **Sí** cargar y listar nombres. No puede leer el WAV de vuelta |
| .image | Perfil de un amp o pedal con NUX IMAGE. Conexión: SEND 1 al amp (vía load box) o pedal, vuelta a RETURN 1; volumen del PC al máximo; GO; Export [ES p6-7, M p11] | **No** |
| .deepimage | Combina 2 a 6 .image nombrados xxxx_0, _20, _40, _60, _80, _100 para simular GAIN/VOLUME. Estilo Amplifier o Stomp Box; EQ F'65, V'Diamond, M'British, High Gain, Bass [M p12] | **No** |
| NAM | V1.1.1 carga A2-Lite nativo [N] [V]. Pestaña NAM de NUX IMAGE: nombre, Volume, Reference Vol [M p12] | **No** (carga). Lectura de nombres |
| Cargar o borrar | Pestaña Device de NUX IMAGE: Load into device, Delete from device [M p12] | **No** |
| Activar perfilado | Perilla 2 desde inicio con NUX IMAGE abierto [M p5] | **No** |

## 12. USB audio, consola y REAMP [M p7, p9] [V]

| Función | Detalle | MCP |
|---|---|---|
| Canales de grabación | USB IN 1/2 = señal con efectos (estéreo), USB IN 3/4 = seca | |
| Reproducción | Audio del PC sale por OUTPUT/PHONES; en V1.1.1 también por XLR [N] | |
| OUTPUT CONSOLE (Perilla 4) | 5 perillas: PHONES, OUTPUT, XLR, USB IN 1/2, USB IN 3/4. Presionar = MUTE | PHONES, OUTPUT, XLR: **Sí** nivel y mute con relectura [V PRs 71-73]. USB IN 1/2 y 3/4: **No** |
| USB Audio Settings (perilla grande en la consola) | SEL = USB NORMAL / REAMP; Perilla 1 = balance INPUT/PLAYBACK; Perilla 2 = canal de entrada seca (DRY IN); Perilla 3 = LOOPBACK on/off | **No** (se cambia en la pedalera) |
| REAMP | USB OUT 1/2 entra a la cadena y vuelve por USB IN 1/2 [V]. Volver a USB NORMAL después | Lo usan `match_levels`, `audition`, `calibrate_gate`, `compare_tone` |
| Driver | ASIO NUX V5.72 en Windows. REAPER 48k/128 [V] | |

## 13. Menú GLOBAL completo (engranaje) [M p8 a p10]

Cuadrícula 4 x 3, se navega con la perilla grande EDIT/PARA [V].

| Ítem | Opciones | Tuyo hoy | MCP |
|---|---|---|---|
| INPUT TRIM | 6 ajustes (INST.1 a INST.6) con nivel en dB cada uno | | Elegir instrumento: **Sí** (CC6 0..5, relee) [V]. Nivel en dB: **No** |
| OUTPUT MODE | Studio Direct (Line/Phones), Combo 1x12 Return, Combo 1x12 Input, Combo 2x12 Return, Combo 2x12 Input, Stack 4x12 Return, Stack 4x12 Input, Bass Amp, Bass Amp (No Tweeter) | Studio Direct | **No** |
| GLOBAL EQ | On/off, HPF, bandas (pantalla: 100, 220, 500, 1.2k, 2.6k, 6.4k, 10k), LEVEL, LPF on/off [!] (texto dice 10 bandas, pantalla muestra 7) | Plana | **No** |
| EXP IND. | "EXP INDEPENDENT W PATCH" (el WAH no cambia al cambiar preset; corregido en V1.1.1 [N]) y calibración | | **No** |
| DISPLAY | Modo de nombre del preset en inicio; pantalla de arranque (imagen propia subida desde NUX Audio) | | **No** |
| BRIGHTNESS | LCD 0 a 10, luces de footswitch 0 a 4 | | **Sí** con relectura [V PR 67] |
| PARA. FOLLOW | Conservar parámetros al cambiar de modelo; "Amp connects default IR" (ON = el IR sigue al amp; OFF = queda en F001) | | **No** |
| CONSOLE | Igual que la Perilla 4 (sección 12) | | Parcial |
| BLUETOOTH | NBT-1 on/off | | **Envía** (CC6=36 alterna, sin relectura) |
| MIDI SETTING | Canal, MIDI IN on/off, MIDI OUT on/off, rango de PC (01A-42C, 43A-84C, 85A-99C) | | **No** |
| SYSTEM | FACTORY RESET, SYSTEM INSPECTION (prueba E/S, pantalla y botones; salir con C + CTRL), versión de firmware | V1.1.1 | **No** (solo lee versión al conectar) |
| OTHER | S3 (SCENE) on/off, TAP preset/global, PHONES sigue a OUTPUT o XLR, PATCH ROLLING CW/CCW, PATCH TAIL on/off (V1.1.1) | Tap Global, Phones XLR, Rolling CCW, Patch Tail ON | **No** |

## 14. MIDI

**Program Change** [M p9-10]: 3 grupos según MIDI SETTING: PC 0 a 125 = 01A a 42C, PC 0 a 125 = 43A a 84C, PC 0 a 44 = 85A a 99C. [V] canal 1 sin banco llega a 43B; CC0/CC32 no eligen grupo.

**CC oficiales** (NUX Audio > "..." > Midi List) [V]:

| CC | Función | Rango |
|---|---|---|
| 3 | Escena | 0 a 2 (en la prueba no cambió: usar CC93) |
| 6 | INPUT TRIM 0..5, LCD 20..30, footswitch 31..35, Bluetooth 36, Tuner 37, mute PHONES 40, OUTPUT 41, XLR 42 | |
| 7 / 8 / 9 | Volumen PHONES / OUTPUT / XLR | 0 a 100 |
| 11 | Volumen del loop | 0 a 100 |
| 14 | Bloques on (par) / off (impar): COMP1 2, COMP2 4, GATE1..4 6..12, EFX1..4 14..20, AMP1/2 22/24, IR1/2 26/28, EQ1..4 30..36, S/R1/2 38/40, MOD1/2 42/44, DLY1..3 46..50, RVB1/2 52/54, PL1/2 56/58, DIV-A 60, DIV-B 61, DIV-BOTH 62 | |
| 15 / 16 | DIV A / B level | 0 a 100 |
| 17..20 | MIX A level, A pan, B level, B pan | 0 a 100 |

**CC no documentados, canal 16** (descubiertos por captura) [V]: CC84 = banco - 1 y CC85 = A/B/C (llega a cualquier slot); CC93 = escena; CC64 = posición en la cadena + CC68+i = perilla i, CC65 = on/off (solo edit buffer, no guarda); CC97/98 = destino de CTRL; CC86/87 = la pedalera avisa cambios de globales.

**SysEx** [V]: `F0 00 21 7A 70 ...`. Leer y escribir presets (9 trozos), edit buffer, IRs de usuario (cmd 57), nombres de User Amps (cmd 58), estado global (cmd 14), posición y escena (cmd 15). Detalle en `docs/PROTOCOL-MG50LI.md` del repo.

## 15. Bluetooth y apps

| Función | Detalle | MCP |
|---|---|---|
| NBT-1 | Va en el USB-C dedicado. Audio por Bluetooth y control por app [ES p2] | No |
| NUX Audio (Windows/Mac) | Editor completo: cadena, escenas, CTRL/EXP, Exp Setup (V1.1.1), import/export de presets (.mg50Preset y .mg50AllPreset), IR de usuario, imagen de arranque, Midi List. No tiene Factory Reset [V] | El MCP la reemplaza para casi todo lo de presets |
| NUX Audio app (iOS/Android) | Edición, looper, respaldo en la nube y compartir presets (V1.1.1) [N] | No |
| NUX IMAGE (PC) | .image, .deepimage, NAM, carga y borrado de amps de usuario | No |

Import de un .mg50Preset modificado falla (cabecera con 16 bytes de verificación desconocida) [V]. Por eso el MCP escribe por MIDI.

## 16. Firmware, reset y mantenimiento

| Proceso | Cómo | MCP |
|---|---|---|
| Ver versión | GLOBAL > SYSTEM | Lee al conectar |
| Actualizar | Mantener A + B al encender hasta "Device Firmware Update"; NUX Device Updater; 20 a 25 min. **Borra todo** [V] | `firmware_prep` y `firmware_check` (preparan y verifican; no flashean) |
| Factory Reset | GLOBAL > SYSTEM > FACTORY RESET > YES. Borra presets, globales e IRs de usuario [V 2026-12-11] | No |
| System Inspection | GLOBAL > SYSTEM; salir con C + CTRL | No |
| Respaldo | NUX Audio Export (.mg50AllPreset, incluye IR, no globales) o MCP `backup_all` (presets en JSON, IR solo nombres) | **Sí** |

V1.1.1 trajo [N]: NAM A2-Lite, nube, mejoras STOMP LATCH/EXP/CTRL/TAP/SCENE, bancos de fábrica 41 y 42, Perilla 2 = volumen ±12 dB, delay hasta 2000 ms, TAP/SCENE para las 3 escenas, Patch Tail, USB por XLR, y arreglos (Harmonist, WAH con EXP IND., LEDs en STOMP, dibujo de cadena).

## 17. Contradicciones y pendientes

| Tema | Fuentes | Qué hacer |
|---|---|---|
| DOWN+UP una vez | p6: SCENE. p5, guía ES, serigrafía: STOMP | Prueba en la pedalera: pisar DOWN+UP una vez y mirar la etiqueta abajo a la derecha de la pantalla (SCENE o STOMP) |
| Cantidad de amps | Specs: 27 + 33. Tabla del manual y NUX Audio: 28 + 44 | Manda la tabla (es lo que lee el MCP) |
| IR de fábrica | 60 declarados, 42 con nombre | Normal: hay huecos reservados |
| Global EQ | "10 bandas" en texto, 7 + HPF/LPF en pantalla | Mirar en la pedalera |
| Batería | Guía ES y reseñas: sí, ~5 h. Manual EN: no la nombra | Real (el "Li" es litio) |
| Manual vs firmware | Tabla dice V1.0.8, la pantalla de ejemplo v2.3.02 | Tú estás en V1.1.1 [V] |
| Perilla 2 en inicio | IMAGE (manual) vs volumen de preset (V1.1.1) | Mirar en la pedalera |
| CC3 escena | Tabla oficial dice sí; en la prueba no cambió | Usar CC93 |
| MIDI IN/OUT | Tipo de jack no dicho; viene "cable de conversión MIDI" | Mirar el panel trasero |
| WAH y PL | Tipos 10 y 12 deducidos, no vistos en NUX Audio | Confirmar con un preset que los use |

**Lo que el MCP aún no hace por USB:** modo Split (A a OUTPUT, B a XLR), asignación de stomps A/B/C, BPM guardado, etapa de potencia del amp, escribir amps DeepImage o de usuario, cargar NAM/.image, OUTPUT MODE, GLOBAL EQ, PARA. FOLLOW, MIDI SETTING, OTHER, DISPLAY, nivel en dB de INPUT TRIM, USB IN 1/2 y 3/4, NORMAL/REAMP, grabar con el looper, factory reset.

## Fuentes

- Manual inglés MG-50Li (uploads, 21 págs, págs. 3 a 21) y guía rápida en español (uploads, 9 págs).
- Notas de V1.1.1: nota de firmware V1.1.1 (carpeta local `firmware/`).
- Este repo: `docs/PROTOCOL-MG50LI.md`, `docs/PRESET-MAP.md`, `device_catalog.py`, README (hasta PR 73).
- Notas previas de la carpeta local: `notas/controles_y_procesos.md`, `notas/recursos_comunidad.md`.
- Reseña [MusicRadar](https://www.musicradar.com/guitars/guitar-pedals/nux-mg-50li-review) y ficha de [Andertons](https://www.andertons.co.uk/nux-mg50li-guitar-bass-multifx-processor-and-profiler-with-built-in-rechargable-battery/).
