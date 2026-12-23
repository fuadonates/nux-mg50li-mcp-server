# Pack de 6 tonos de canciones

Versión 1, 2026-12-13. Escritos y verificados en la pedalera el 2026-12-13 con OK de
Fuad, cada uno tras respaldar el preset que reemplaza (`respaldo\mcp\clear_<slot>_*.json`).
Specs en `presets/specs/` (94A_disorder, 95B_only_shallow, 96B_a_forest,
96C_heaven_or_las_vegas, 97C_alison, 98A_vapour_trail); los specs viejos pasaron a
`presets/specs/archivo/`.

Todos: CTRL = TAP, cadena validada con `lint_spec` y `build_scenes` sin avisos.
Los valores son míos sobre las fuentes; ninguna de estas canciones tiene ajustes
publicados. Ajustar a oído y nivelar a -20 LUFS antes de usarlos.

## ONLY SHALLOW: My Bloody Valentine (Loveless, 1991)

Fuente: [Producer Hive, Loveless guitar tone](https://producerhive.com/blueprints/my-bloody-valentine-loveless-guitar-tone/).
El riff se grabó con dos amplificadores enfrentados, cada uno con su tremolo a otra
velocidad, y Shields dice que la canción tiene "cero reverb". En el resto del disco usaba
reverse reverb (Yamaha SPX90) al 100 % y la palanca suelta de la Jazzmaster.

Ruteo paralelo para copiar los dos amps: rama A Plexi 100W + IR M1960+G12M + Tremolo
rápido a la izquierda; rama B Class A30 + IR AC30 + Tremolo lento a la derecha. Sin reverb.

| | S1 RIFF | S2 VERSO | S3 GLIDE |
|---|---|---|---|
| Rama A | Plexi 100W normal 50, bright 70, bass 50, middle 60, treble 60, pres. 50; Tremolo rate 65, depth 85 | tremolo off | igual que S1 |
| Rama B | Class A30 gain 65, bass 45, treble 55; Tremolo rate 40, depth 85 | tremolo off | igual que S1 |
| MIX | A 100 pan 15, B 100 pan 85 | igual | igual |
| DLY Reverse | off | on: time 45, mix 35, f.back 30 | mix 50, f.back 45 |

NG sens 35, decay 40. EXP = mix del Reverse (la "reverb al revés"). Tocar con el
humbucker del puente y la palanca: bajarla suave mientras rasgueas, sin subirla.

## ALISON: Slowdive (Souvlaki, 1993)

Fuentes: [Guitar.com, The genius of Souvlaki](https://guitar.com/review/album/the-genius-of-souvlaki-by-slowdive/)
(Rachel Goswell con Boss OD-2 Turbo Overdrive y Yamaha FX500; Neil con Rickenbacker 360;
delay, chorus y phaser de Boss o Yamaha) y [Riffhard](https://www.riffhard.com/?p=36479)
(Vox AC30 para el brillo, poca ganancia, hall grande, chorus lento). No encontré
fuentes sobre los pedales exactos de "Alison".

| Bloque | S1 VERSO | S2 CORO | S3 FINAL |
|---|---|---|---|
| NG | sens 20, decay 60 | igual | igual |
| EFX Turbo OD | off | on: level 50, tone 50, drive 45 | drive 55 |
| AMP Class A30 | gain 35, bass 45, treble 55 | igual | igual |
| IR AC30+AlnicoBlue | level 50, low cut 35, high cut 30 | igual | igual |
| MOD | ST.Chorus: inten. 45, width 75, rate 20 | inten. 35 | Flanger: level 45, rate 20, width 65, f.back 50 |
| DLY Tape Echo | time 50, level 32, repeat 40 | level 26 | level 36, repeat 50 |
| RVB Hall | decay 85, pre.d 25, liveliness 55, level 45 | level 42 | decay 100, level 55 |

EXP = nivel del Hall. Pastilla posición
4 en el verso; puente con tono en 7 cuando entra el Turbo OD. Opción: probar el IR de
usuario U61 (AC30 Origin Effects) en vez del de fábrica.

## HEAVEN LV: Cocteau Twins, "Heaven or Las Vegas" (1990)

Fuente: [Guitar.com, The genius of Heaven or Las Vegas](https://guitar.com/reviews/the-genius-of-heaven-or-las-vegas-by-cocteau-twins/).
Robin Guthrie grabó con Jazzmaster y Strat del 59 directo a la consola por preamps
Marshall 9000 y Gallien-Krueger, con chorus, flanger, phaser y vibrato Boss y un delay
digital Yamaha D1500. El solo de slide del tema es con una Levinson Blade.

| Bloque | S1 VERSO | S2 CORO | S3 SLIDE |
|---|---|---|---|
| NG | sens 20, decay 60 | igual | igual |
| CMP Rose Comp | sustain 40, level 55 | igual | off |
| EFX Blues Drv | off | off | on: level 50, tone 55, gain 40 |
| AMP Plexi 45 | normal 30, bright 35, bass 45, middle 50, treble 60, pres. 55 | igual | igual |
| IR M1974+G12M | level 50, low cut 38, high cut 32 | igual | igual |
| MOD | CE-2 rate 35, depth 60 | Flanger: level 40, rate 20, width 55, f.back 40 | CE-2 depth 45 |
| DLY Digi Delay | e.level 35, f.back 40, d.time 45 | e.level 40, f.back 45 | e.level 40, f.back 50 |
| RVB Hall | decay 80, pre.d 30, liveliness 60, level 45 | igual | decay 95, level 55 |

EXP = nivel del Hall. Posición 4 o 5 (mástil) para los arpegios; S3 para la slide,
con el humbucker del puente.

## DISORDER: Joy Division (Unknown Pleasures, 1979)

Fuente: [Mixdown, Rig rundown Unknown Pleasures](https://mixdownmag.com.au/features/rig-rundown-joy-division-unknown-pleasures/).
Bernard Sumner tocaba una Shergold Masquerader con humbuckers por un cabezal Vox
UL730, con "tonos simples y mordientes, casi sin efectos" y líneas de una nota sobre el
bajo. El espacio del disco viene de la producción de Martin Hannett; la fuente no nombra
efectos de guitarra, así que el chorus de S2 y la distorsión de S3 son una licencia mía.

| Bloque | S1 VERSO | S2 HANNETT | S3 FINAL |
|---|---|---|---|
| NG | sens 35, decay 40 | igual | igual |
| EFX Distortion+ | off | off | on: output 50, sensitivity 55 |
| AMP Class A30 | gain 45, bass 35, treble 65 | igual | igual |
| IR AC30+AlnicoBlue | level 50, low cut 45, high cut 35 | igual | igual |
| MOD CE-1 | off | on: inten. 35, depth 40, rate 25 | off |
| DLY Digi Delay | e.level 15, f.back 10, d.time 15 | e.level 25, f.back 25, d.time 35 | e.level 20 |
| RVB Room | decay 40, tone 50, level 25 | level 30 | decay 50, level 30 |

EXP = nivel de la Room. Humbucker del puente, púa firme, notas sueltas agudas.

## A FOREST: The Cure (Seventeen Seconds, 1980)

Fuente: [Sound on Sound, Classic Tracks: A Forest](https://www.soundonsound.com/techniques/classic-tracks-the-cure-a-forest).
Robert Smith con Jazzmaster y Roland JC120 (su chorus, microfoneado en estéreo); el
productor Mike Hedges sumó hasta siete flangers que reaccionaban a la dinámica y delay
de cinta estéreo.

| Bloque | S1 INTRO | S2 RIFF | S3 ECO |
|---|---|---|---|
| NG | sens 25, decay 50 | igual | igual |
| AMP Jazz Clean | bright 1, gain 35, bass 45, middle 45, treble 60 | igual | igual |
| IR JC120 | level 50, low cut 33, high cut 32 | igual | igual |
| MOD | CE-1 inten. 55, depth 55, rate 30 | Flanger: level 50, rate 20, width 60, f.back 45 | CE-1 igual que S1 |
| DLY Tape Echo | time 45, level 30, repeat 35 | level 26 | level 38, repeat 55 |
| RVB Plate | decay 55, level 30 | igual | decay 75, level 40 |

EXP = nivel del Tape Echo. Pastilla del mástil o posición 4.

## VAPOUR TRAIL: Ride (Nowhere, 1990)

Fuente: [Wikipedia, Vapour Trail](https://en.wikipedia.org/wiki/Vapour_Trail_(song)).
Dos Rickenbacker de 12 cuerdas en afinación estándar (C#m, B, A, E) y, según Andy
Bell, sin efectos. Con una guitarra de 6 cuerdas, el Detune y el compresor imitan el
brillo doble de la 12 cuerdas; el delay solo entra en S3 para la coda de cuerdas.

| Bloque | S1 ARPEGIO | S2 MAS DOBLE | S3 CODA |
|---|---|---|---|
| NG | sens 20, decay 60 | igual | igual |
| CMP Rose Comp | sustain 55, level 55 | igual | igual |
| AMP Class A30 | gain 30, bass 40, treble 65 | igual | igual |
| IR AC30+AlnicoBlue | level 50, low cut 38, high cut 30 | igual | igual |
| MOD Detune | shift-l 45, mix 40, shift-r 55 | mix 55 | igual que S1 |
| DLY Digi Delay | off | off | on: e.level 25, f.back 30, d.time 45 |
| RVB Hall | decay 50, pre.d 20, liveliness 50, level 25 | level 30 | decay 90, level 50 |

EXP = nivel del Hall. Posición 2 o 4 (single coils) para que suene a Rickenbacker.
El Detune está por afinar a oído: 50 debería ser sin desafinar.

## Reemplazos hechos (2026-12-13)

| Nuevo | Reemplaza | Por qué |
|---|---|---|
| ONLY SHALLOW | 95B LOVELESS | mismo disco; el nuevo es más fiel (dos amps con tremolo) |
| ALISON | 97C SOUVLAKI | mismo disco; pasa de genérico a canción concreta |
| VAPOUR TRAIL | 98A RIDE NOWHERE | mismo disco de Ride |
| A FOREST | 96B CE2 CLARO | limpio con chorus parecido; A FOREST agrega flanger y cinta |
| HEAVEN LV | 96C AGUA CHORUS | chorus acuoso; HEAVEN LV es más completo |
| DISORDER | 94A CEREMONIA | post-punk limpio inspirado en Joy Division / New Order |

Cada preset viejo quedó respaldado antes de vaciar el slot y su spec está en `presets/specs/archivo/`.
