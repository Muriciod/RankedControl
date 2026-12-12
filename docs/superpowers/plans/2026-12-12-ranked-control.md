# Ranked Control · plan de implementación

**Objetivo** — Aplicación de escritorio offline que ayude a decidir cuándo dejar de jugar. Especificación del usuario del 12/12/2026, apartados 1 a 10. Ejecución local por etapas con pruebas antes de implementar.

**Arquitectura** — Python 3.11 en Windows 11. La interfaz PySide6 consume objetos inmutables de dominio. Un repositorio SQLite valida cambios en transacciones, las consultas de análisis trabajan por juego y Qt dibuja gráficos sin servicios externos. PyInstaller empaqueta el ejecutable.

## Esquema SQLite v1

- series(id INTEGER PK, game TEXT LOL/VAL, size INTEGER 3/5, started TEXT, ended TEXT opcional, state TEXT active/won/lost/abandoned, revision INTEGER). Índice único parcial para una sola activa. Fechas ISO 8601 con desplazamiento local.
- matches(id INTEGER PK, series_id FK series, played TEXT, outcome TEXT W/L/D/R, points INTEGER firmado, note TEXT). Orden por id e índice por serie. Sin marcadores ni balances redundantes. La revisión identifica operaciones obsoletas.
- settings(key TEXT PK, value TEXT JSON). Límites por juego y preferencias de ventana independientes.
- La base vive en %LOCALAPPDATA%/RankedControl. Una copia consistente usa SQLite backup. JSON conserva datos y CSV protege notas frente a fórmulas.

## Focos de revisión

- Victoria con saldo negativo y derrota con saldo positivo.
- Doble envío o cierre tras el último resultado.
- Corrección que terminaría la serie antes de la última partida o abriría dos series.
- Medianoche local, semana desde el lunes y rachas por juego.
- Escalado de ventana, modo compacto y arranque sin Python instalado.

## Estructura y secuencia

### 1. Dominio y almacenamiento
- [x] Crear tests/test_core.py y ejecutar python -m unittest discover -s tests. Debe fallar la importación inicial.
- [x] Crear core.py con Match, Series y cálculo de estado por mayoría. Crear store.py con Store(path), start(game,size), add(series,outcome,points,note), edit, undo, abandon, all, get, set, backup y export.
- [x] Verificar todas las rutas decisivas BO3/5, empates, remakes, reinicio, conflictos, exportación y copia. Las ediciones inválidas deben conservar el estado previo.

### 2. Análisis y disciplina
- [x] Crear tests/test_stats.py, comprobar que faltan las funciones.
- [x] Crear stats.py con report(series,game,period,now) y warnings(series,game,limits,now). Usar victorias / decisiones, series completadas por fecha de cierre y partidas por fecha de registro.
- [x] Verificar períodos día/semana/mes/total, juegos aislados y cinco avisos opcionales.

### 3. Interfaz
- [x] Crear tests/test_ui.py y detectar ausencia de la ventana.
- [x] Crear widgets.py con componentes, iconos y gráficos Qt, app.py con Window(store), navegación y flujos, main.py con inicio y bloqueo de instancia.
- [x] Ejercitar las cinco secciones, registro, resumen, edición, reanudación y vista compacta con Qt offscreen y capturas.

### 4. Distribución
- [x] Crear requirements.txt, build.ps1 y README.md. Generar icono y ejecutable de archivo único.
- [x] Ejecutar suite completa y probar arranque empaquetado con datos aislados. Revisar fuente y entregar binario, guía y código.
