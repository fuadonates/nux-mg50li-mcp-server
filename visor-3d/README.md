# Visor local de la MG-50Li

Modelo interactivo aproximado en Three.js. Los doce presets de los bancos 95 a 98,
sus modelos y sus ajustes por escena salen de `../presets/specs/`. La simulación
es visual, sin procesamiento de audio ni escritura de presets. La detección
opcional observa la lista de puertos MIDI del navegador.

Con Node.js y npm, desde esta carpeta:

```sh
npm ci
npm run build
```

Abrí `dist/MG-50Li.html` directamente en un navegador compatible con WebGL 2.
El archivo incluye la biblioteca, el modelo y los datos necesarios para funcionar
sin conexión. No hace falta instalar el servidor MCP ni tener la pedalera.
Si ya existe el entorno de desarrollo en `.venv` (o, si no, el de
`UV_PROJECT_ENVIRONMENT`), la compilación usa los nombres y controles del catálogo
de `src/` de esta misma copia. Si ese otro entorno no puede leerlo, sigue sin catálogo. Con Node solo incluye los modelos de los doce presets.

## Cómo probar el simulador sin conexión

- Arrastrá el chasis para girar, usá la rueda o la pinza para acercarte y el botón
  derecho para desplazar la cámara. La mira vuelve a la perspectiva inicial.
- La pantalla de inicio reproduce **98A · RIDE VAPOUR**. Las cifras de tempo,
  CPU, batería y nivel de esa vista son referencias de la foto. Se ocultan al
  detectar la conexión por MIDI. El nombre y el número corresponden al preset
  elegido en la simulación. Tocá el nombre o **Ver cadena** para pasar a edición.
- En **Detalle**, elegí 95B y tocá MOD2 en la fila inferior de la cadena. Al pasar a S2 se
  desactiva el trémolo de la segunda ruta. En 97C tocá MOD y compará el chorus
  de S1 con el flanger de S3. El pie de página muestra todos los parámetros
  declarados para el bloque. Tocá el mismo bloque o Atrás para volver a la cadena.
- También podés elegir un efecto en el selector **Cadena** debajo de la pedalera
  y mantenerlo seleccionado al cambiar de escena.
- Los pulsadores A, B y C eligen un preset y las flechas cambian de banco.
  En 98A, CTRL marca el tempo y EXP mueve el nivel de reverb. SEL abre el selector de
  modos. Al elegir SCENE, los pulsadores A, B y C seleccionan escenas.
- Las perillas 1 a 4 abren **CTRL/EXP**, **IMAGE**, **INPUT TRIM** y **OUTPUT
  CONSOLE** desde el inicio. También podés tocar sus iconos. La consola permite
  mover cada deslizador y tocar MUTE. La perilla grande de edición abre la página USB.
- Tocá **Edit** en 98A para ver el amplificador y arrastrá la segunda perilla
  numerada para ajustar GAIN. Edit otra vez abre el selector de modelos. Tocá
  el amplificador o el nombre del modelo para cambiarlo. Atrás vuelve un nivel.
  La perilla de edición recorre los bloques al arrastrarla y alterna bypass al
  pulsarla sobre un efecto. SEL cambia de página de parámetros.
- **Ajustes** o el botón 3D con engranaje abren GLOBAL SETTING. Tocá los iconos
  o girá SEL y pulsá EDIT. Los menús representan los de las fotografías y las
  páginas 5 a 10 del manual. El brillo cambia el LCD y el LED. Los niveles de
  consola, el ruteo USB, Bluetooth, MIDI, el afinador y el looper son simulaciones
  visuales. IMAGE permite consultar el esquema. No procesa ni graba audio.
- **Save** conserva una copia local de trabajo por preset mientras la página
  esté abierta. Podés recuperar esa copia o el original. El reinicio de ajustes
  se limita al simulador. Para simular cambios sin enviarlos, pausá el seguimiento USB.
  Con el foco en el lienzo, G abre ajustes, S abre Save, Enter activa la
  selección, Esc vuelve atrás y las flechas recorren la lista o ajustan el valor.
- Tocá el pedal, arrastrá sobre su superficie o usá EXP. Las perillas admiten
  arrastre vertical y clic. Sus cambios son locales. Los medidores son ilustrativos.
- En **Perfil**, mové EXP para ver el giro alrededor del eje, los topes y el
  mecanismo bajo la plataforma. **Superior** muestra la distribución completa
  de los controles, **Frente** muestra la altura de los dos capuchones y la barra,
  y **Trasera** deja las tomas al alcance del puntero.

La geometría y las serigrafías se construyen en el navegador. Las proporciones,
el recorrido del pedal y los acabados son estimaciones visuales. No se incorporan
imágenes del manual ni archivos de la pedalera.

## Alimentación y conexiones

- **Conexiones** muestra la parte trasera. Cada toma y su botón alternan entre
  sin confirmar, ocupada y libre. La clavija y el cable se dibujan al ocuparla.
  El botón de alimentación y el interruptor trasero cambian el modelo manual.
  Las marcas se pierden al recargar. No afectan a la pedalera.
- **Detectar por MIDI** solicita permiso de Web MIDI en navegadores compatibles.
  El visor escucha cambios en la lista de puertos de la MG-50Li, sin solicitar
  SysEx, abrir entradas para mensajes ni enviar comandos. Al detectar el puerto
  representa la unidad encendida con el USB de computadora ocupado. Esto supone
  que el puerto anunciado por el sistema corresponde al equipo físico.
- Si el puerto desaparece, el estado queda sin confirmar. Puede seguir encendida
  con batería o con adaptador. Al detener la detección se recuperan las marcas
  manuales. La lista MIDI no informa carga de batería, preset activo ni ocupación
  de los jacks, del NBT-1 o de la entrada de alimentación. El LCD sigue mostrando
  los datos locales del preset elegido.

## App de escritorio en Windows

`scripts/visor_app.ps1` abre el visor en una ventana propia de Edge (modo app, sin
pestañas ni barra de direcciones) con el ícono de `app/mg50li.ico`. Para crear los
accesos directos **Visor MG-50Li** en el Escritorio y en el menú Inicio, desde la
raíz de la copia que querés usar:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\instalar_visor_app.ps1
```

Con `-SinEscritorio` solo crea el del menú Inicio y con `-Quitar` los borra.

- **En vivo con control** cuando la pedalera aparece por USB, NUX Audio está
  cerrado y REAPER no está abierto. El selector de presets, las escenas, los bloques
  y las perillas cambian lo que suena sin guardar presets. Brillo, INPUT TRIM y la
  consola (niveles y MUTE) son ajustes globales que la pedalera puede conservar.
  Arranca `visor_vivo.py` en `127.0.0.1:8765` (o en otro puerto libre) con
  `--control` y `--salir-sin-clientes 30`: el
  servidor termina solo 30 s después de cerrar la última ventana. Si ya hay uno en
  vivo con el mismo modo, la ventana nueva lo comparte. Con otro modo, lo reemplaza.
  El puerto MIDI queda tomado solo mientras la ventana está abierta: cerrala antes
  de pedirle a tu cliente MCP que lea o escriba la pedalera. Si el respaldo automático
  coincide con la ventana abierta, reintenta solo después de cerrarla.
- **Simulador** en cualquier otro caso: abre `dist/MG-50Li.html` sin servidor.
  `-Modo vivo` o `-Modo simulador` fuerzan la elección. `-SoloLectura` apaga
  los cambios en vivo y `-Respaldo <full_*.json>` suma los nombres de un respaldo.
- La ventana abre maximizada. En una ventana de escritorio habitual (más de 1150 px de
  ancho y unos 720 px de alto o más) el modelo se adapta para que el preset, las escenas
  y la barra USB entren sin desplazar la página. Si movés la cámara, se queda donde la dejaste.
- Si falta `dist/MG-50Li.html` o el código del visor es más nuevo, lo compila con
  npm. Usa el Python de `.venv` o, si no existe, el de `UV_PROJECT_ENVIRONMENT`.
  El modo en vivo necesita el extra `midi` en ese entorno.
- Errores y decisiones quedan en `%LOCALAPPDATA%\nux-mg50li-visor\visor_app.log`.
  La ventana usa un perfil de Edge aparte en esa misma carpeta.

`python scripts/visor_icono.py` vuelve a dibujar el ícono y el favicon que
`build.cjs` incrusta en la página.

Atajos de la página, con el foco fuera del 3D y de los campos: 1, 2 y 3 eligen
la escena, y Av Pág y Re Pág cambian de preset por el mismo camino que el
selector (si hay cambios sin guardar, pregunta antes). Con una confirmación
abierta no hacen nada. Cuando un control no responde, el LCD y la ayuda del
control dicen por qué (esperando USB o solo lectura). El EXP muestra desde el
principio el valor actual de su destino, sin esperar a que se mueva el pedal.

## Control por USB en tiempo real

El visor espera las tres escenas antes de habilitar el control. Los latidos
de conexión y la carga de nombres de presets no reemplazan esa lectura.
Si se interrumpe la conexión, los valores sin confirmar se ocultan.

En el inicio, VOL muestra los dB de la escena activa. La perilla 1 física
cambia ese valor. Por USB solo se lee, igual que el tempo. La perilla 2
no tiene función al girarla en esta pantalla. XLR (3) y PHONES (4) muestran
los niveles confirmados, incluso al conectar o mover la pedalera física.
Un cero es una lectura válida. Dos guiones indican que el dato falta.
Con control habilitado, girar 3 o 4 en el visor cambia el nivel global real.
La precarga y la reconexión no envían ajustes a la pedalera.

Con el visor compilado, cerrá NUX Audio si está usando los puertos. Desde
la raíz del clon de desarrollo ejecutá en PowerShell

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv"
uv sync --locked --python 3.12 --extra dev --extra levels --extra midi
uv run --no-sync python scripts/visor_vivo.py --control
```

Abrí [la pedalera](http://127.0.0.1:8765/) o [la pantalla ampliada](http://127.0.0.1:8765/#lcd).
**USB ↔** indica que los cambios afectan al sonido real. Omití `--control` para
solo leer. El HTML abierto como archivo funciona siempre como simulador.

- **Monitor MIDI** muestra los últimos 24 cambios y mensajes de la sesión
  junto con el preset, la escena, el instrumento y los dos niveles de brillo.
  Para probar una opción, pulsá **Limpiar vista**, mové un solo control físico,
  esperá una lectura y devolvelo a su posición. La limpieza afecta únicamente
  a esa pestaña. El historial se mantiene en memoria mientras el lector tiene
  abierto el puerto y se reinicia al reconectar la pedalera.
  Los mensajes CC86/CC87 se muestran separados de los valores releídos. Un
  cambio sin identificar informa el índice y los valores del registro global.
  Una misma acción puede generar varias filas. Cambios rápidos entre lecturas
  pueden pasar inadvertidos. El monitor también registra respuestas a acciones
  del visor, sin determinar qué mano o aplicación originó cada cambio.
- En la grilla de **Ajustes**, **USB ↔** permite controlar el ajuste compatible,
  **USB · LECTURA** solo lo muestra, **SIN LECTURA** indica que no hubo un
  valor válido y **LOCAL** cambia exclusivamente el simulador.
- Tocá S1, S2 o S3 en la pantalla 3D o en los botones inferiores. La selección
  refleja lo que devuelve la unidad. Las pestañas comparten un lector MIDI,
  el preset y la escena física. Cada una conserva su propia cámara y menús.
- Abrí **CTRL / EXP** desde el inicio del LCD, el botón bajo el modelo o la
  tecla **C** con el foco en el lienzo. En la fila 4 tocá **TAP** o **SCENE**
  para reasignar CTRL en la escena activa. También podés usar la perilla 4
  o las flechas izquierda y derecha con la fila seleccionada. Se resalta la
  asignación confirmada por USB. Para conservar el cambio, guardá en la unidad.
  La asignación de otros destinos, EXP y los controles externos se muestra en
  solo lectura. EXP 2 usa la misma interpretación que EXP 1, pendiente de
  verificación con un pedal externo. EXT 1 y EXT 2 siguen el orden de los
  bytes 314 y 315. Para marcar tempo usá el pulsador físico.
- Cambiá de preset con el selector, SEL o los pulsadores en modo de preset.
  Con `--control`, el selector lista las 297 posiciones de 01A a 99C por código
  y nombre. Al conectar, consulta los nombres guardados por USB sin seleccionar
  los presets. Mientras tanto muestra «Leyendo…» o, si usaste `--respaldo`,
  el nombre de la copia con la marca «respaldo». Esa marca se mantiene si la
  lectura falla. La posición activa muestra el nombre del buffer de edición.
  Si hay diferencias con la memoria guardada, podés cancelar antes de perderlas.
- Elegí un bloque, usá **Bypass** o **Activar** y ajustá sus controles compatibles
  desde la pantalla o las perillas 1 a 4. EXP ajusta el parámetro asignado
  cuando el destino es único y compatible. El valor mostrado es una estimación
  de ese parámetro. La posición física del pedal no se mide.
- En **Ajustes → INPUT TRIM** o **IN-TRIM / XLR**, tocá una de las seis
  tarjetas. También podés mover el cursor con SEL y pulsarlo para elegir.
  **ACTIVO** marca lo que informa la MG-50Li. Cada instrumento usa su
  nivel de entrada configurado en el equipo, que puede cambiar el sonido.
  Los niveles en dB solo se editan en el simulador.
- En **Ajustes → BRIGHTNESS** tocá + o −, usá las perillas o arrastrá las
  barras. El visor relee el LCD (0 a 10) y los pulsadores (0 a 4) por USB.
  Son ajustes globales que pueden persistir al apagar el equipo. Si aparece
  **SIN LECTURA**, el visor bloquea los envíos de brillo.
- Mantené **Edit** presionado 650 ms en la pedalera 3D o debajo del visor
  para explorar módulos y modelos. Con USB activo, el selector muestra una
  vista previa. **Atrás** vuelve al bloque. El cambio de modelo solo se
  aplica en el simulador.
- En **Ajustes → CONSOLE** o con la perilla 4 desde el inicio, PHONES, OUTPUT y
  XLR indican niveles reales de 0 a 100. En modo de control, usá + y −, arrastrá
  verticalmente o girá SEL, 1 y 2. Un toque en la guía selecciona la salida
  sin saltar al nivel tocado. Las flechas izquierda y derecha cambian la salida
  seleccionada. Los cambios afectan al volumen físico y pueden persistir.
  Para silenciar o reactivar cada salida, tocá **MUTE** o presioná su perilla
  (SEL, 1 o 2). Con el teclado, usá arriba y abajo para elegir la salida y
  Enter para alternar. **MUTE ON** en rojo indica silencio confirmado por USB.
  Al reactivar vuelve a sonar al nivel indicado. Si aparece **MUTE --** falta
  la lectura y el botón queda inactivo. Cada orden se envía como máximo una vez.
  Los canales USB y la segunda página siguen siendo locales.
- Las otras nueve secciones de ajustes, el afinador, el looper y las conexiones
  analógicas son representaciones locales. El visor no guarda presets.

Para verificar la interfaz sin hardware, usá `node --test panel.test.mjs`
para recorrer los controles de las doce secciones y `node check.cjs --usb`
para probar en Edge la recepción de estados, Edit y el brillo con MIDI simulado.

El lector consulta la posición y la escena con SysEx 15 antes y después de
leer las tres escenas con 0C, en ciclos de unos 80 ms. La posición viene del
panel incluso sin `--respaldo`. El tiempo por lectura no incluye la espera
entre ciclos ni el dibujo. Una orden lleva la revisión de la pantalla que la
originó. El lector descarta órdenes desactualizadas y comprueba el resultado
por relectura. Si se interrumpe la señal, vuelve a intentar la conexión.

**Pausar USB** vuelve al simulador en esa pestaña. Pausar o cerrar la última
pestaña en vivo libera el puerto. Ctrl+C detiene el servidor local.

`npm test` compila y prueba el visor sin red con Edge instalado. También admite
`BROWSER_CHANNEL=chrome` con Chrome instalado, o `CHROME_PATH` con la ruta de un
Chromium (por ejemplo en Linux). Las vistas de prueba se guardan
en `dist/`. La referencia de diseño es el panel del [manual de NUX](https://nuxaudio.com/product/mg50li/).

## Consultar un respaldo completo sin conectar la pedalera

Después de compilar el visor base, usá el entorno Python del proyecto desde la
raíz del clon. Reemplazá la ruta de ejemplo por el JSON de respaldo del MCP.

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv"
uv run --no-sync python scripts/visor_respaldo.py "C:\ruta\full_01A-99C_ejemplo.json"
```

Abrí `visor-3d/dist/MG-50Li-respaldo.html` y buscá por posición o nombre.
El archivo contiene una instantánea de los 99 bancos, con tres escenas por
posición. Cada ejecución regenera esa copia. El visor base y el respaldo original
se conservan. Los bloques de identificación probable llevan un signo de pregunta.
Una segunda fila puede continuar una cadena en serie o conectar DIV y MIX.
La distribución es esquemática y los nombres de los controles dependen del catálogo.

Este archivo incluye nombres y ajustes personales. Queda en `dist/`, fuera de Git.
El script solo lee respaldos completos del MCP, con la marca `complete` y las
297 posiciones de 01A a 99C. Si el archivo está incompleto, informa el error
antes de generar la copia. Para probar los dos visores sin red, ejecutá
`node check.cjs --respaldo` desde `visor-3d/`.

## Comparar una instantánea con las especificaciones

Desde la raíz del clon, con el visor base compilado, añadí la exportación de
referencia que usa el constructor. El primer archivo aporta las escenas guardadas.
El segundo aporta las plantillas necesarias para reproducir cada especificación.

```powershell
uv run --no-sync python scripts/visor_respaldo.py "C:\ruta\full_01A-99C_ejemplo.json" --referencia "C:\ruta\mg50AllPreset.mg50AllPreset" --specs presets/specs
```

Abrí `visor-3d/dist/MG-50Li-respaldo.html` directamente. Si querés el acceso
**Comparar respaldo** en el simulador local, ejecutá también `npm run build`
en `visor-3d/` después de generar la instantánea. El acceso solo aparece si la
copia con comparación está en la misma carpeta al compilar. El modo USB lo oculta.

- Buscá la posición, elegí S1, S2 o S3 y seleccioná el archivo si hay varias
  versiones. La vista abre en 95B si está disponible. La tabla muestra los
  valores de la especificación reconstruida y los del respaldo elegido.
- El círculo celeste señala un ajuste de nivel o puerta de ruido. El rombo
  ámbar identifica modelo, orden, estado y otros parámetros. Por ejemplo,
  el balance de MIX es parte del efecto, aunque sus controles se llamen `level`.
- Tocá el bloque en el LCD o su control en la tabla para filtrar. **Ver toda la
  escena** muestra también los cambios generales y los bloques ausentes.
  Si editás la simulación se ocultan las marcas de esa escena hasta restaurarla.
  La tabla siempre corresponde a la instantánea original.
- Para actualizar la comparación, volvé a generar el HTML. No se consulta la
  pedalera, no se modifican los archivos fuente ni se elige otra copia más nueva.
  Conservá el HTML con datos personales fuera de Git.
