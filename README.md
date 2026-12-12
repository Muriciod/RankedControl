# Ranked Control 1.0

Aplicación local para Windows 11 de 64 bits. Descarga **RankedControl.exe** desde [Releases](https://github.com/Muriciod/RankedControl/releases) y ábrelo con doble clic. El ejecutable funciona por sí solo y no requiere instalar Python. La primera apertura puede tardar unos segundos mientras se extraen los componentes de Qt. Esta compilación no tiene firma digital.

![Dashboard con datos de ejemplo](docs/Dashboard-ejemplo.png)

## Empezar

1. En **Configuración**, selecciona el juego y ajusta los avisos. Los valores iniciales son 5 partidas al día, 50 LP o RR de pérdida neta diaria, 2 series perdidas consecutivas, un objetivo diario de 50 puntos y 10 minutos de descanso. Pon 0 en cualquier campo para desactivar ese aviso.
2. En **Nueva serie**, elige League of Legends (LP) o VALORANT (RR) y BO3 o BO5. Pulsa **Iniciar serie**. Cuando aparezca una advertencia puedes cancelar o continuar expresamente.
3. Después de cada partida, pulsa **G** para victoria o **P** para derrota, escribe la cantidad sin signo y pulsa **Registrar** o Intro. También puedes usar los botones. Los atajos se suspenden al escribir en las notas. El registro es manual, sin conexión al cliente de ninguno de los juegos.
4. **Empate** y **Remake** proponen 0 puntos. Puedes indicar un ajuste firmado si el juego lo aplicó. No avanzan el marcador. Los cuadros grises muestran el máximo de partidas decisivas restantes. Una serie puede terminar antes.
5. El resumen aparece al llegar a dos victorias o derrotas en BO3 o tres en BO5. **Finalizar** vuelve al Dashboard. **Nueva serie** abre el selector y espera tu decisión.

**Siempre visible** fija la ventana sobre otras aplicaciones. Para jugar con ella a la vista, usa el juego en ventana o ventana sin bordes. **Modo compacto** reduce la ventana y mantiene el borrador de la partida actual. El botón de expansión devuelve la vista completa.

## Rango actual

En **Dashboard** y **Nueva serie**, usa las flechas del banner para recorrer las divisiones o pulsa la insignia para elegir el rango directamente. El selector empieza en **Sin rango**. La elección es manual y se guarda por juego en la base local, independientemente de los resultados de tus series.

**Usar imagen propia** permite elegir un PNG o JPG. Se guarda una copia reducida por juego, incluida en las copias de seguridad de SQLite. Vuelve a elegir **Personalizado** para recuperarla o importa otra para sustituirla.

Las insignias de Riot Games se incluyen para uso offline. Proceden de [CommunityDragon para League of Legends](https://raw.communitydragon.org/latest/plugins/rcp-fe-lol-static-assets/global/default/images/ranked-emblem/) y [VALORANT-API](https://valorant-api.com/v1/competitivetiers).

## Cómo se cuentan los resultados

- Cada registro confirmado se guarda de inmediato. Se permite una sola serie activa. Si cierras la aplicación, al abrirla se retoma esa serie. Usa **Pausar** junto al cronómetro y pulsa **Reanudar** cuando vuelvas. El descanso queda guardado aunque cierres la aplicación. Si dejas la serie en marcha, el tiempo con la aplicación cerrada cuenta. No se conservan entradas sin confirmar al cerrar.
- El balance suma todos los cambios de puntos. Por ejemplo, +10, −25 y +10 dan una serie ganada 2–1 con −5 LP. Los colores del resultado y del balance son independientes.
- El total y el límite de partidas incluyen empates y remakes. El porcentaje de victorias y las rachas de partidas solo usan victorias y derrotas. Un guion indica que todavía no hay datos suficientes.
- Los puntos y partidas cuentan aunque la serie se abandone. Los porcentajes y rachas de series usan solo las completadas. La racha de series perdidas se mantiene entre días hasta ganar una serie del mismo juego. El descanso se mide desde la última serie cerrada del juego, incluidas las abandonadas.
- **Hoy**, **Semana** (desde el lunes) y **Mes** usan fechas locales. Las partidas se asignan al día en que se registran y las series al de su cierre. La curva acumula los puntos del período elegido desde cero. Las barras muestran el balance completo de hasta 12 series cerradas en el período. Pasa el cursor sobre los gráficos para ver cifras y fechas.
- El Dashboard muestra valores diarios y una curva histórica. Si hay una serie activa, el acceso para retomarla siempre indica su juego. Cambiar el selector de estadísticas no cambia esa serie.

## Historial y correcciones

Filtra por juego, formato, resultado y fecha de inicio. Marca **Desde** o **Hasta** para activar cada extremo del intervalo. Ambos días son inclusivos. Abre una fila y pulsa el lápiz para corregir una partida. **Deshacer** elimina la última partida después de confirmar.

Una corrección que dejaría partidas posteriores al final de una serie se rechaza sin borrar nada. Revisa primero las últimas partidas. Si al corregir una serie completada se pierde la mayoría, se reabre si es la más reciente. Una serie anterior queda abandonada para evitar sesiones superpuestas. Las correcciones conservan la hora del registro original.

## Datos y copias

La base está en `%LOCALAPPDATA%\RankedControl\ranked.sqlite3`. El ejecutable se puede mover o reemplazar sin mover el historial. La aplicación guarda los datos en local, sin cifrado ni sincronización.

- **Configuración → Copia de seguridad** crea un archivo SQLite consistente con el historial y los ajustes. Guárdalo en una carpeta distinta. Haz una copia antes de correcciones importantes.
- Para restaurar, cierra Ranked Control, renombra la base actual para conservarla y copia el respaldo en esa carpeta con el nombre `ranked.sqlite3`. Abre la aplicación y verifica el historial.
- Las exportaciones incluyen ambos juegos y todas las series, incluso vacías. CSV genera una fila por partida y repite los totales de la serie. Para sumar puntos usa la columna `points`. JSON agrupa las partidas en `matches`. Los códigos W, L, D y R indican victoria, derrota, empate y remake. CSV añade un apóstrofo a las notas que podrían interpretarse como fórmulas.

## Desarrollo y compilación

Desde esta carpeta, en PowerShell con Python 3.11 x64 instalado, ejecuta los siguientes comandos. Solo la preparación del entorno requiere descargar dependencias.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller==6.22.3
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe main.py
.\build.ps1 -Python "$PWD\.venv\Scripts\python.exe"
```

El resultado se crea en `dist\RankedControl.exe`. PySide6 Essentials proporciona Qt Widgets y Qt SVG. Los gráficos se dibujan con QPainter. El proyecto usa SQLite, CSV, JSON y unittest de la biblioteca estándar de Python.

Consulta el [plan técnico y esquema de datos](docs/superpowers/plans/2026-12-12-ranked-control.md). Las pruebas se ejecutan fuera de pantalla con bases temporales.
