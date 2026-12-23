# Set didáctico de pedales BOSS (bancos 43 a 47)

Versión 1, 19 de diciembre de 2026. Firmware V1.1.1. Escrito en la pedalera y releído
(las tres escenas de cada preset verificadas, revisión de salud sin observaciones).
Los slots 43A a 47C tenían copias de fábrica (G-Max, GaoFunk, IP, Jawa); quedaron en el
respaldo completo del mismo día y en un respaldo por slot antes de vaciarlos.

## Para qué sirve

Aprender cómo suena cada pedal BOSS que trae la MG-50Li y cómo se combinan. Casi todos
usan la misma base, **Deluxe Rvb** (GAIN 30) con **FDeluxe112+AlnicoBlue**, para que lo
único que cambie de un preset a otro sea el pedal. Escena 1 es la base, escena 2 una
variación y escena 3 el pedal combinado o al extremo. CTRL = TAP en todos.

El nombre del preset dice el pedal BOSS. El nombre del modelo dentro del bloque es el del
firmware y no se puede cambiar: por eso la tabla de equivalencias.

## Equivalencias (deducidas por nombre y perillas; NUX no las publica)

| Modelo en la pedalera | Pedal BOSS o Roland | Certeza |
|---|---|---|
| Blues Drv (EFX) | BD-2 Blues Driver | alta |
| Dist One (EFX) | DS-1 Distortion | alta |
| OD/Dist (EFX) | OS-2 OverDrive/Distortion | probable |
| Turbo OD (EFX) | OD-2 Turbo OverDrive | probable |
| CE-1, CE-2 (MOD) | CE-1 Chorus Ensemble, CE-2 Chorus | alta |
| Vibrator (MOD) | VB-2 Vibrato | alta |
| Harmonist (MOD) | PS-6 Harmonist | probable |
| Analog Delay (DLY) | DM-2 (REPEAT, ECHO, INTEN. como el original) | alta |
| Digi Delay (DLY) | DD-3 (E.LEVEL, F.BACK, D.TIME como el original) | alta |
| Tape Echo (DLY) | Roland RE-201 Space Echo | probable |
| Jazz Clean (AMP) y JC120 (IR) | Roland JC-120 | alta |

No están como modelo: SD-1, OD-3, DS-2, MT-2 y HM-2. Se pueden sumar como capturas NAM en
los User Amps (ocupan el bloque AMP; pendiente de elegir y cargar).

## Presets

| Slot | Nombre | Pedal | S1 | S2 | S3 | EXP |
|---|---|---|---|---|---|---|
| 43A | BOSS BD-2 | Blues Drv | GAIN 25, al borde | GAIN 70, saturado | GAIN 45 + DM-2 | RVB level |
| 43B | BOSS DS-1 | Dist One | DRIVE 45, TONE 50 | DRIVE 75, TONE 35 (oscuro) | DRIVE 60, TONE 65 + DD-3 | RVB level |
| 43C | BOSS OS-2 | OD/Dist | DRIVE 25 (lado OD) | DRIVE 55 | DRIVE 85 (lado DIST) + DM-2 | RVB level |
| 44A | BOSS OD-2 | Turbo OD | DRIVE 30 | DRIVE 65 | DRIVE 50, TONE 65 + RE-201 | RVB level |
| 44B | BOSS OD/DS | comparación | BD-2 | OS-2 | DS-1 (mismos ajustes, LEVEL 50 en vez de 55) | RVB level |
| 44C | BOSS BOOST | drive como boost | ampli crunch solo (GAIN 55) | BD-2 GAIN 10, LEVEL 75 | DS-1 DRIVE 30 | RVB level |
| 45A | BOSS CE-2 | CE-2 | RATE 25, DEPTH 50 | RATE 70, DEPTH 75 (casi vibrato) | DS-1 + CE-2 | RVB level |
| 45B | BOSS CE-1 JC | CE-1 + JC-120 | INTEN. 50, RATE 30 | DEPTH 75, RATE 55 | + DD-3 | RVB level |
| 45C | BOSS VB-2 | Vibrator | RATE 30, DEPTH 40 | RATE 60, DEPTH 60 | DS-1 + VB-2 lento | RVB level |
| 46A | BOSS DM-2 | Analog Delay | slapback (REPEAT 15) | REPEAT 45, ECHO 35 | REPEAT 75, ECHO 70 | DLY inten. |
| 46B | BOSS DD-3 | Digi Delay | doblaje (D.TIME 12) | D.TIME 40, F.BACK 35 | D.TIME 75, F.BACK 60 | DLY e.level |
| 46C | BOSS RE-201 | Tape Echo + Spring | TIME 20 | TIME 45, REPEAT 40 | TIME 60, REPEAT 70 | DLY level |
| 47A | BOSS CADENA | BD-2, DS-1, CE-2, DD-3 | limpio con CE-2 y DD-3 | BD-2 crunch, sin CE-2 | DS-1 lead sin CE-2, delay más largo | RVB level |
| 47B | BOSS GAZE | DS-1, CE-2, DM-2, Hall | limpio con chorus y eco | DS-1 | DS-1 al 85, más eco (ECHO 60) y hall largo (DECAY 90) | RVB level |
| 47C | BOSS POSTPNK | OD-2, CE-2, DD-3 | chorus limpio con DD-3 | OD-2 + chorus | delay largo | RVB level |

Las especificaciones están en `presets/specs/43A_boss_bd-2.json` a `47C_boss_postpnk.json`.

## Qué escuchar

- **BD-2 contra DS-1 (44B):** el BD-2 limpia al bajar el volumen de la guitarra; el DS-1
  comprime y suena más áspero. El OS-2 queda en el medio.
- **Drive como boost (44C):** con GAIN bajo y LEVEL alto el pedal no distorsiona por sí
  mismo, empuja al ampli que ya rompe. Es la base del sonido de muchos discos post-punk.
- **Orden de la cadena (45A, 45C, 47A):** el chorus o el vibrato después de la distorsión
  modulan todo el sonido saturado. Delay y reverb siempre al final.
- **DM-2 contra DD-3 (46A, 46B):** el analógico oscurece cada repetición; el digital las
  deja limpias. El RE-201 agrega el vaivén de la cinta.

## Pendiente

- Ajustar niveles de oído o con `nux_pedal_match_levels` (los presets salen en 0 dB).
- Los tiempos de delay son valores crudos de 0 a 100; con TAP siguen el tempo.
- OD/Dist y Turbo OD no tenían instancia en los respaldos; sus bytes sin nombre quedaron
  en cero (para EFX no se conocen bytes ocultos). Si suenan raros, revisar en NUX Audio.
