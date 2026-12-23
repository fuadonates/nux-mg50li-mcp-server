# DISINTEGRA: The Cure, "Disintegration" (Disintegration, 1989)

Spec: [`presets/specs/93B_disintegra.json`](../specs/93B_disintegra.json).
Versión 1, 2026-12-13. Escrito en 93B el 2026-12-13 (reemplaza NIEVE CURE, respaldada
en respaldo\mcp\clear_93B_20261213-192827_01.json; su spec queda en presets/specs/archivo/93B_nieve_cure.json).

## Qué se busca

La canción que cierra el disco (8:18): batería repetitiva que empuja, capas de
guitarras con chorus que se acumulan y líneas melódicas de Robert Smith "enormes pero
enterradas en la mezcla" (AllMusic, citado en Wikipedia). Tempo por confirmar al tocar:
una base de datos (musiciwant) da 106 BPM; usa el tap con la grabación.

Fuentes:
- Guitar.com, "The genius of Disintegration": Smith usaba Boss CH-1 (chorus), DD-3
  (delay digital) y BF-2 (flanger) con algo de noise gate; la Fender Bass VI es la clave
  del tono "aterciopelado" del disco y pasaba por un cabezal Peavey Ultra con medios a
  cero, graves a la mitad y agudos a tope. Porl Thompson tocaba Gibson ES-335 para
  rasgueos y barridos de acordes. Las líneas se repiten y se apilan entre secciones.
- Reverb.com, "How to sound like The Cure": chorus, flanger y delay tipo Memory Man en
  los temas clásicos (no trae ajustes ni cubre este disco en detalle).
- Wikipedia, "Disintegration (song)": duración, músicos y crítica.
No hay ajustes publicados para esta canción; los valores son míos sobre esa base.

## Cadena

NG > EFX > AMP > IR > MOD > DLY > RVB (orden por defecto).

| Bloque | S1 BASS VI | S2 MURO | S3 CLIMAX |
|---|---|---|---|
| NG | Noise Gate: sens 25, decay 50 | igual | igual |
| EFX | Mono Octave: sub 65, dry 50, up 0 | T Screamer: drive 45, tone 55, level 55 | T Screamer: drive 55, tone 55, level 55 |
| AMP | Jazz Clean: bright 1, gain 35, bass 50, middle 20, treble 75 | igual | igual |
| IR | JC120: level 50, low cut 30, high cut 30, pan 50 | igual | igual |
| MOD | ST.Chorus: inten. 55, width 70, rate 30 | inten. 45 | Flanger: level 50, rate 25, width 60, f.back 45 |
| DLY | Digi Delay: e.level 30, f.back 30, d.time 40 | e.level 22, f.back 25 | e.level 35, f.back 40 |
| RVB | Hall: decay 70, pre.d 20, liveliness 60, level 35 | level 40 | decay 85, level 45 |

- CTRL = TAP.
- EXP = nivel del Hall (RVB level): punta para abrir la reverb en los finales.

## Por qué así

- **Mono Octave en S1**: tu GSA60 no es barítono; la octava abajo mezclada con la
  señal directa imita la Bass VI de las melodías. Sirve para notas sueltas, no acordes.
- **Jazz Clean con medios en 20 y agudos en 75**: copia la ecualización que Smith usaba
  en el Peavey (medios a cero, agudos a tope) con un limpio brillante y frío.
- **S2 MURO**: un Tube Screamer suave para los rasgueos tipo ES-335 de Porl; el chorus
  baja un poco y el delay se acorta para que los acordes no se embarren.
- **S3 CLIMAX**: el BF-2 de Smith como Flanger lento, más delay y más hall para la
  parte final.
- Chorus, delay digital y gate siguen el trío Boss del disco (CH-1, DD-3, BF-2).

## Cómo tocarla con la GIO GSA60

- S1: pastilla del mástil, notas sueltas en la parte aguda del mástil (el octavador
  baja una octava).
- S2 y S3: posición 4 (media + mástil) o puente humbucker con el tono en 7.

## Pendiente

- Probar tocando y nivelar las 3 escenas a -20 LUFS.
