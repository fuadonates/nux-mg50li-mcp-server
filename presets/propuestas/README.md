# Propuestas sin slot definitivo

Specs diseñadas pero aún no escritas en la pedalera. Quedan fuera de `presets/specs` para
que la hoja, el setlist y `spec-drift` no las tomen como presets guardados. Cuando una se
apruebe, se prueba en el slot 89C, se nivela por REAMP y la spec pasa a `presets/specs`
con su slot definitivo.

## Estéreo para los monitores (`estereo/`)

Versiones estéreo de presets shoegaze y dream-pop, para cuando lleguen los monitores.
Cada una trae el slot de su original y nombre con " ST". No se escribieron. Antes de usar
una: cambiarle el slot a 89C, escribirla, escuchar, nivelar por REAMP (no traen los niveles
ajustados del original) y, si queda, pasarla a `presets/specs` reemplazando la del original.

| Spec | Cambios |
|---|---|
| `89C_when_sun_hits_st.json` | Digi Delay > Stereo Delay. EXP queda en el nivel del lado izquierdo |
| `90B_catedral_rebuild_st.json` | CE-2 > ST.Chorus, Digi Delay > Stereo Delay |
| `96C_heaven_or_las_vegas_st.json` | CE-2 > ST.Chorus, Digi Delay > Stereo Delay |
| `97C_alison_st.json` | Tape Echo > Stereo Delay |
| `98A_vapour_trail_st.json` | Digi Delay > Stereo Delay (el Detune ya es L/R) |
| `98C_niebla_total_st.json` | CE-2 > ST.Chorus, Digi Delay > Stereo Delay |
| `99C_fuzz_paralelo_st.json` | Ramas paneadas en el MIX (A pan 25, B pan 75). Sin verificar: el AMP y el IR van después del MIX y podrían sumar a mono, y no está comprobado qué lado es 25 |

CE-2 > ST.Chorus: depth pasa a inten., rate se mantiene y width queda en 80 (escalas sin
comparar al oído).

Stereo Delay: el lado izquierdo usa el tiempo y las repeticiones del original; el derecho,
un tercio más de tiempo y 10 más de repeticiones, para que los ecos se crucen. r.level
queda en 6 como en todos los presets de fábrica (puede no ser un nivel). La escala de
tiempo del Stereo Delay no está verificada contra la del Digi Delay: revisar al oído.
En mono (parlante por audífonos) los dos lados se suman y suena como un doble delay.

DREAM DOBLE ya está escrito y nivelado en 89C: su spec pasó a `presets/specs`.
