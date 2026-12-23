# SUN HITS: Slowdive, "When the Sun Hits" (Souvlaki, 1993)

Spec: [`presets/specs/89C_when_sun_hits.json`](../specs/89C_when_sun_hits.json). Versión 1, 2026-12-13.
Slot de prueba 89C. Sin slot definitivo: no quedan vacíos, Fuad decide cuál reemplaza.

## Qué se busca

La canción alterna dos mundos: verso limpio, con arpegios de chorus, delay y una
reverb enorme, y un coro que explota en un muro de fuzz. Tonalidad D mayor; tempo de
referencia 92 BPM en intro y verso y 96 BPM en el coro (Hooktheory).

Fuentes:
- Recreación de Kuassa ("Recreating Slowdive's When the Sun Hits"): intro con amp
  limpio americano, chorus ("esencial"), delay digital y reverb al final; para la parte
  saturada, gate, fuzz grande, compresor solo en lo limpio, chorus, amp limpio, delay y
  dos reverbs: cola larga para lo limpio y room para la melodía con fuzz.
- Riffhard "How to Get a Slowdive Guitar Tone": Fender Twin para limpios, poca
  ganancia en el amp, hall grande, chorus suave de rate bajo.
- Entrevista Reverb.com con Slowdive: Neil Halstead usaba un Yamaha FX500 en los 90 y
  la reverb de rack "a tope" de Christian Savill.
No hay una lista verificada de los pedales exactos de esta canción; el diseño sigue la
recreación de Kuassa y lo que la banda contó de su sonido.

## Cadena

NG > CMP > EFX > AMP > IR > MOD > DLY > RVB (orden por defecto, sin cambios).

| Bloque | Modelo | S1 VERSO | S2 CORO | S3 FINAL |
|---|---|---|---|---|
| NG | Noise Gate | sens 20, decay 60 | igual | igual |
| CMP | Rose Comp | sustain 45, level 55 | off | off |
| EFX | Muff Fuzz | off | volume 45, tone 40, sustain 75 | sustain 85 |
| AMP | Twin Rvb | gain 30, bass 45, middle 45, treble 55, bright 0 | igual | igual |
| IR | FTwinRvb+JenC12K | level 50, low cut 37, high cut 28, pan 50 | igual | igual |
| MOD | ST.Chorus | inten. 40, width 75, rate 20 | off | inten. 30 |
| DLY | Digi Delay | e.level 30, f.back 35, d.time 45 | e.level 22, f.back 25 | e.level 35, f.back 50 |
| RVB | Hall | decay 85, pre.d 25, liveliness 55, level 40 | Room: decay 60, tone 45, level 32 | decay 100, level 55 |

- CTRL = TAP: marca 92 en el verso (Tap Global; que el tap mande sobre el d.time 45 está por verificar en la pedalera).
- EXP = nivel del delay (DLY e.level): punta para hacer crecer los ecos en las
  transiciones y al final.

## Por qué así

- **Twin Rvb + IR FTwinRvb**: el limpio americano de la recreación, con headroom para
  que el fuzz haga toda la saturación. GAIN 30 queda limpio con el humbucker.
- **Muff Fuzz** con tone 40: muro grueso pero sin chillar; el high cut del IR doma el
  borde. Volume 45 porque el fuzz sube mucho el nivel frente al limpio.
- **Rose Comp solo en S1**: empareja los arpegios como en el original; en el fuzz
  sobra.
- **ST.Chorus solo en lo limpio** (S1), rate bajo y ancho: el brillo acuoso del intro.
  En S2 se apaga para que el muro no se ensucie; vuelve suave en S3 para el lavado final.
- **S2 con Room**: la melodía con fuzz del coro se entiende mejor con una sala corta
  (como en la recreación); el delay baja para no embarrar.
- **S3 FINAL**: fuzz con más sustain, hall al máximo y más repeticiones, para la salida
  de la canción o para quedarse en la nube.

## Cómo tocarla con la GIO GSA60

- S1: pastilla en posición 4 (media + mástil), púa suave, arpegios.
- S2 y S3: humbucker del puente con el tono de la guitarra en 6 o 7, para acercarse a
  las single coil de la banda sin que el fuzz se vuelva áspero.
- Palanca: pequeñas oscilaciones en los acordes largos de S3.

## Pendiente

- Probar en 89C y ajustar a oído (Bose o ADAM).
- Nivelar las 3 escenas a -20 LUFS por REAMP (`nux_pedal_match_levels`); S2 y S3
  probablemente queden más fuertes que S1.
- Elegir slot definitivo.
