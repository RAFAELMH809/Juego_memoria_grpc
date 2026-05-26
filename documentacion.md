# A10 - Juego de Memoria Distribuido con gRPC

Fecha de documentacion: 26 de mayo de 2026  
Equipo: [Completar nombres]  
Materia: [Completar materia]  
Profesor(a): [Completar nombre]

## 1. Objetivo del proyecto

El objetivo de esta practica fue desarrollar un juego de memoria distribuido en el que varios jugadores se conectan desde distintos clientes a un servidor central. El servidor coordina el estado global del juego, valida las jugadas, controla los turnos y notifica los cambios a todos los clientes mediante comunicacion estructurada con gRPC.

El sistema permite jugar en una red local LAN, ya sea desde navegador web, cliente de consola o contenedores Docker. La solucion implementa un tablero de memoria con cartas ocultas, reveladas y emparejadas, ademas de registrar estadisticas de desempeno por jugador.

## 2. Alcance de la solucion

La solucion implementada cubre los siguientes puntos principales de la actividad:

- Servidor gRPC con metodos para unirse, jugar turnos, consultar estado, recibir actualizaciones y consultar historial.
- Cliente web para jugadores con tablero interactivo.
- Cliente gRPC de consola para jugar desde terminal.
- Panel web de administracion para iniciar partidas, cambiar tablero, ver ranking, eventos e historial.
- Sincronizacion en tiempo real mediante streaming gRPC y eventos SSE para la interfaz web.
- Control de concurrencia con `threading.Lock`.
- Persistencia de metricas e historial de partidas en `matches_history.json`.
- Despliegue con `docker-compose` en red compartida.

## 3. Arquitectura general del sistema

La arquitectura se divide en capas para separar responsabilidades y facilitar mantenimiento:

| Capa | Archivo / componente | Responsabilidad |
| --- | --- | --- |
| Contrato gRPC | `proto/memory_game.proto` | Define servicios, mensajes, eventos, tablero, jugadores e historial. |
| Servidor gRPC | `server/app/grpc_server.py` | Expone los RPC y convierte datos internos a mensajes protobuf. |
| Motor del juego | `server/app/game_engine.py` | Controla tablero, jugadores, turnos, validaciones, puntajes, eventos y metricas. |
| Persistencia | `server/app/storage.py` | Guarda y lee historial desde JSON. |
| Eventos | `server/app/broadcaster.py` | Distribuye actualizaciones a suscriptores mediante colas. |
| Web/API | `server/app/web.py` | Expone panel de jugador, panel admin, endpoints HTTP y SSE. |
| Cliente web | `server/static/js/play.js` | Permite jugar desde navegador y recibir actualizaciones. |
| Panel admin | `server/static/js/app.js` | Muestra estado global, ranking, eventos e historial. |
| Cliente CLI | `clients/python-client/client.py` | Cliente gRPC interactivo por consola. |
| Docker | `docker-compose.yml` | Levanta el servidor en contenedor y red compartida. |

### Diagrama logico

```text
Jugador web / Cliente CLI
        |
        | JoinGame / PlayTurn / GetBoardState
        v
Servidor gRPC  <------>  GameEngine
        |                  |
        |                  +--> Estado global del tablero
        |                  +--> Turnos y validacion
        |                  +--> Puntajes y metricas
        |                  +--> Historial JSON
        |
        +--> SubscribeToUpdates (stream gRPC)
        +--> FastAPI + SSE para panel web
```

## 4. Contrato gRPC

El archivo `proto/memory_game.proto` define el contrato entre clientes y servidor. Los RPC principales son:

| RPC | Funcion |
| --- | --- |
| `JoinGame` | Registra un jugador y devuelve su `player_id`. |
| `GetBoardState` | Devuelve el estado publico del tablero. |
| `PlayTurn` | Recibe dos coordenadas y ejecuta una jugada. |
| `PreviewFirstPick` | Permite mostrar temporalmente la primera carta seleccionada en la web. |
| `SubscribeToUpdates` | Stream gRPC para enviar cambios de estado en tiempo real. |
| `GetStats` | Consulta ranking, metricas y eventos recientes. |
| `GetMatchHistory` | Consulta partidas guardadas en el servidor. |

El contrato usa mensajes como `GameSnapshot`, `BoardPublicState`, `CellPublic`, `PlayerStats`, `GameUpdate` y `StoredMatch`.

## 5. Funcionamiento del juego

1. El servidor inicia y queda esperando conexiones.
2. Los jugadores se registran con un nombre.
3. El servidor asigna un UUID unico a cada jugador.
4. El administrador inicia la partida cuando hay jugadores suficientes.
5. El jugador en turno selecciona dos cartas.
6. El servidor valida:
   - que sea su turno,
   - que las coordenadas existan,
   - que las cartas sean distintas,
   - que no esten ya emparejadas.
7. Si las cartas coinciden, permanecen abiertas y el jugador conserva el turno.
8. Si no coinciden, se revelan temporalmente, luego se ocultan y cambia el turno.
9. Todos los clientes reciben actualizaciones del tablero.
10. La partida termina cuando todas las parejas fueron encontradas.
11. El servidor calcula ganadores, ranking, metricas e historial.

## 6. Concurrencia y sincronizacion

El estado compartido se protege con `threading.Lock` en `GameEngine`. Esto evita condiciones de carrera cuando varios jugadores, clientes web o clientes gRPC intentan consultar o modificar el estado al mismo tiempo.

La sincronizacion se realiza con dos mecanismos:

- `SubscribeToUpdates`: stream gRPC usado por clientes gRPC.
- SSE (`/events` y `/events/admin`): usado por las paginas web para recibir cambios sin hacer polling manual.

El sistema utiliza una cola por suscriptor en `EventBroadcaster`, por lo que un cliente lento no bloquea a los demas jugadores.

## 7. Tablero y reglas

El tablero se genera con pares barajados aleatoriamente. Los tamanos soportados son:

- `4x4`
- `6x6`
- `8x8`

La seleccion automatica del tablero depende de la cantidad de jugadores:

| Jugadores | Tablero sugerido |
| --- | --- |
| 2 jugadores | 4x4 |
| 3 jugadores | 6x6 |
| 4 jugadores | 8x8 |

Los estados de una carta son:

- `hidden`: carta oculta.
- `revealed`: carta revelada temporalmente.
- `matched`: carta emparejada permanentemente.

## 8. Clientes implementados

### 8.1 Cliente web

El cliente web esta disponible en:

```text
http://<IP_DEL_SERVIDOR>:8000/
```

Permite:

- registrar jugador por nombre,
- mostrar tablero interactivo,
- seleccionar cartas,
- respetar turnos,
- recibir actualizaciones en vivo,
- mostrar ganador al finalizar la partida.

### 8.2 Cliente de consola

El cliente CLI se encuentra en:

```text
clients/python-client/client.py
```

Ejemplo de ejecucion:

```bash
python clients/python-client/client.py --host 192.168.0.100 --port 50051 --name Abraham
```

El cliente de consola usa `SubscribeToUpdates` en un hilo paralelo para escuchar actualizaciones mientras el usuario interactua con el juego.

### 8.3 Panel administrativo

El panel admin esta disponible en:

```text
http://<IP_DEL_SERVIDOR>:8000/admin
```

Permite:

- iniciar partida,
- reiniciar partida,
- configurar tablero,
- ver jugadores conectados,
- ver ranking,
- ver eventos recientes,
- consultar historial de partidas guardadas.

## 9. Persistencia, metricas e historial

El historial se guarda en:

```text
server/data/matches_history.json
```

Cada partida guarda metricas por jugador:

- `id_jug`: identificador del jugador.
- `nom_jug`: nombre del jugador en partidas nuevas.
- `id_ses`: sesion del jugador.
- `id_ron`: identificador de ronda/partida.
- `niv_dif`: nivel de dificultad.
- `tam_tab`: tamano de tablero.
- `t_resp_ms`: tiempos de respuesta por turno.
- `t_ron_ms`: duracion total de la ronda.
- `tot_aci`: total de aciertos.
- `tot_err`: total de errores.
- `tasa_aci`: tasa de acierto.
- `racha_err`: mayor racha de errores.
- `racha_aci`: mayor racha de aciertos.
- `rec_par`: indicador de recuperacion/recuerdo de pares.
- `tot_ayu`: ayudas o previsualizaciones realizadas.
- `lat_red_ms`: latencia de red estimada.

El historial se consulta mediante:

- gRPC: `GetMatchHistory`
- HTTP: `/api/history`
- UI: panel admin en la seccion "Historial de Partidas Guardadas"

Nota: en partidas antiguas no se guardaba el nombre del jugador, por lo que el historial muestra el ID corto como ganador. En partidas nuevas se guarda `nom_jug`, permitiendo mostrar el nombre del ganador.

## 10. Correcciones y mejoras aplicadas durante pruebas

Durante las pruebas finales se detectaron y corrigieron detalles importantes:

| Problema detectado | Causa | Correccion aplicada |
| --- | --- | --- |
| Algunas cartas de las orillas no respondian. | Protobuf omitia campos con valor `0`, por ejemplo `row=0` o `col=0`. | Se normalizaron coordenadas en `play.js` y se ajusto la conversion JSON para incluir campos por defecto. |
| El segundo jugador podia comportarse como el primero al usar pestanas del mismo navegador. | `localStorage` compartia `player_id` entre pestanas. | Se cambio a `sessionStorage` para aislar la identidad por pestana. |
| Muchas pestanas quedaban cargando o se creaban muchos suscriptores. | Cada pagina web abria un stream gRPC propio por `/events`. | `/events` ahora usa el broadcaster interno y SSE, evitando consumir workers gRPC por cada pestana. |
| El historial no mostraba ganadores. | Los registros de metricas no traian `winners`. | Se agruparon metricas por ronda y se calculo ganador por mayor `tot_aci`; partidas nuevas guardan `nom_jug`. |

Estas correcciones fortalecen la estabilidad multi-cliente y ayudan a cumplir los puntos de sincronizacion, historial y evidencia de la rubrica.

## 11. Despliegue local y LAN

### 11.1 Instalacion local

```bash
cd memory-grpc
pip install -r server/requirements.txt
python server/main.py
```

Servicios:

```text
gRPC: 0.0.0.0:50051
Web:  http://0.0.0.0:8000
```

En LAN, los clientes deben usar la IP del equipo servidor. Ejemplo:

```text
http://192.168.0.100:8000/
```

### 11.2 Docker Compose

```bash
docker compose up --build
```

El archivo `docker-compose.yml` define:

- servicio `memory-server`,
- puertos `50051` y `8000`,
- volumen `./server/data:/app/server/data`,
- red compartida `memory-net`.

## 12. Evidencias para insertar en Word

> Instruccion: debajo de cada subtitulo pega la captura correspondiente. Si quieres, conserva el texto "Evidencia X" como pie de figura.

### Evidencia 1. Servidor iniciado correctamente

Insertar captura de la consola donde aparezca:

```text
Servidor gRPC escuchando en 0.0.0.0:50051
Uvicorn running on http://0.0.0.0:8000
```

Pie sugerido:  
**Figura 1.** Servidor gRPC y servidor web iniciados correctamente.

### Evidencia 2. Panel de jugadores

Insertar captura de la pagina `/` con el tablero y el formulario para unirse.

Pie sugerido:  
**Figura 2.** Interfaz web de jugador para registrarse y jugar una partida.

### Evidencia 3. Multiples jugadores conectados

Insertar captura donde se vean al menos dos o tres clientes conectados, ya sea en navegador, consola o panel admin.

Pie sugerido:  
**Figura 3.** Clientes conectados al servidor desde la red local.

### Evidencia 4. Control de turnos

Insertar captura donde se observe el turno actual y los jugadores esperando su turno.

Pie sugerido:  
**Figura 4.** Control de turnos administrado por el servidor central.

### Evidencia 5. Jugada con cartas reveladas

Insertar captura de cartas volteadas, pareja encontrada o intento fallido.

Pie sugerido:  
**Figura 5.** Validacion de jugada y actualizacion del tablero.

### Evidencia 6. Eventos en tiempo real

Insertar captura del panel admin con la seccion de eventos recientes.

Pie sugerido:  
**Figura 6.** Eventos de juego distribuidos en tiempo real a los clientes.

### Evidencia 7. Ranking y estadisticas

Insertar captura del ranking, puntajes, movimientos y tiempos.

Pie sugerido:  
**Figura 7.** Estadisticas de desempeno por jugador.

### Evidencia 8. Finalizacion y ganador

Insertar captura del mensaje de partida finalizada y ganador(es).

Pie sugerido:  
**Figura 8.** Deteccion del fin del juego y notificacion de ganador.

### Evidencia 9. Historial de partidas guardadas

Insertar captura del historial en el panel admin o del archivo `matches_history.json`.

Pie sugerido:  
**Figura 9.** Consulta de partidas almacenadas en el servidor.

### Evidencia 10. Docker Compose

Insertar captura de `docker compose up --build` o del contenedor en ejecucion.

Pie sugerido:  
**Figura 10.** Orquestacion del servidor mediante Docker Compose.

## 13. Checklist de verificacion

### 13.1 Configuracion y arquitectura general

| # | Item | Estado | Evidencia |
| --- | --- | --- | --- |
| 1.1 | Se creo y compilo el archivo `.proto`. | Cumplido | `proto/memory_game.proto`, `generated/` |
| 1.2 | El servidor inicia y recibe multiples conexiones. | Cumplido | `server/main.py`, evidencia 1 |
| 1.3 | Cliente conecta desde otra maquina o contenedor LAN. | Cumplido con prueba LAN | Evidencias 2 y 3 |
| 1.4 | Se uso `docker-compose`. | Cumplido | `docker-compose.yml`, evidencia 10 |
| 1.5 | Se definio red Docker compartida. | Cumplido | `memory-net` en `docker-compose.yml` |

### 13.2 Funcionalidad del servidor

| # | Item | Estado | Evidencia |
| --- | --- | --- | --- |
| 2.1 | Asigna identificador unico a cada cliente. | Cumplido | UUID en `join_game` |
| 2.2 | Mantiene estado global del tablero. | Cumplido | `GameEngine` |
| 2.3 | Controla turnos correctamente. | Cumplido | `current_turn_index`, evidencia 4 |
| 2.4 | Valida jugadas y coordenadas. | Cumplido | `_validate_turn_locked` |
| 2.5 | Envia actualizaciones a todos los clientes. | Cumplido | `SubscribeToUpdates`, SSE, evidencia 6 |
| 2.6 | Detecta final del juego y notifica. | Cumplido | `_finish_game_locked`, evidencia 8 |
| 2.7 | Registra puntuacion, tiempos y desempeno. | Cumplido | `matches_history.json`, evidencia 7 |

### 13.3 Funcionalidad del cliente

| # | Item | Estado | Evidencia |
| --- | --- | --- | --- |
| 3.1 | Cliente solicita unirse y recibe ID. | Cumplido | Web y CLI |
| 3.2 | Cliente muestra tablero legible. | Cumplido | Evidencia 2 |
| 3.3 | Permite seleccionar dos cartas por turno. | Cumplido | Evidencia 5 |
| 3.4 | Valida si es su turno antes de jugar. | Cumplido | Web/CLI y servidor |
| 3.5 | Actualiza tablero con notificaciones. | Cumplido | SSE/gRPC stream |
| 3.6 | Muestra mensajes de inicio, turno, error y fin. | Cumplido | Evidencias 4 y 8 |

### 13.4 Logica del tablero

| # | Item | Estado | Evidencia |
| --- | --- | --- | --- |
| 4.1 | Tablero con pares barajados al azar. | Cumplido | `create_shuffled_board` |
| 4.2 | Actualiza estado al encontrar pareja. | Cumplido | `MATCHED` en `GameEngine` |
| 4.3 | Diferencia cartas ocultas, reveladas y emparejadas. | Cumplido | CSS/UI y estados |
| 4.4 | Respeta reglas de dos cartas por turno. | Cumplido | `PlayTurn` |

### 13.5 Documentacion y entrega

| # | Item | Estado | Evidencia |
| --- | --- | --- | --- |
| 5.1 | Reporte de practica en PDF. | Por exportar | Este documento en Word/PDF |
| 5.2 | Codigo con comentarios descriptivos. | Cumplido | Archivos del servidor |
| 5.3 | Arquitectura descrita. | Cumplido | Secciones 3 y 4 |
| 5.4 | Partes relevantes explicadas. | Cumplido | Secciones 5 a 10 |
| 5.5 | Capturas del juego con multiples clientes. | Por insertar | Seccion 12 |

### 13.6 Validacion final

| # | Item | Estado | Evidencia |
| --- | --- | --- | --- |
| 6.1 | Al menos 3 clientes juegan desde equipos distintos. | Evidenciar con captura | Evidencia 3 |
| 6.2 | Flujo de turnos respetado. | Cumplido | Evidencia 4 |
| 6.3 | Juego finaliza al emparejar todas las cartas. | Cumplido | Evidencia 8 |
| 6.4 | Se registran metricas por jugador. | Cumplido | Evidencia 7 y JSON |
| 6.5 | Se consultan partidas almacenadas. | Cumplido | Evidencia 9 |

## 14. Matriz rubrica contra evidencia

| Categoria | Puntos maximos | Como se cumple en el proyecto |
| --- | --- | --- |
| Funcionamiento del servidor | 70 pts | El servidor inicia sin errores, registra jugadores, controla turnos, valida jugadas, actualiza tablero, detecta fin de juego y guarda metricas. |
| Interaccion y logica del cliente | 60 pts | Cliente web y CLI permiten jugar, muestran tablero, reciben actualizaciones y presentan mensajes claros. |
| Sincronizacion y comunicacion en red | 60 pts | Uso de gRPC y `SubscribeToUpdates` para streaming; SSE para web; soporte LAN y Docker. |
| Implementacion tecnica y calidad del codigo | 50 pts | Separacion por capas, `GameEngine`, `grpc_server`, `web`, `storage`, `broadcaster`, uso de locks y protobuf. |
| Documentacion y evidencia | 60 pts | Este reporte incluye arquitectura, bitacora, checklist, explicacion tecnica, espacios para capturas y reflexion final. |

## 15. Bitacora de desarrollo y pruebas

| Fecha | Actividad | Resultado |
| --- | --- | --- |
| 20/abr/2026 | Analisis de requerimientos y definicion del contrato `.proto`. | Se definieron mensajes y RPC principales. |
| 21/abr/2026 | Implementacion del servidor gRPC y motor de juego. | Servidor con estado global, turnos y validaciones. |
| 22/abr/2026 | Implementacion de cliente y actualizaciones en tiempo real. | Clientes reciben cambios mediante stream. |
| 23/abr/2026 | Panel web, estadisticas e historial. | Se agrego visualizacion web y persistencia. |
| 24/abr/2026 | Pruebas en LAN/Docker y documentacion inicial. | Se validaron multiples clientes y tablero. |
| 26/may/2026 | Pruebas finales, correccion de orillas, sesiones por pestana, SSE e historial de ganadores. | Sistema mas estable para uso multi-cliente y evidencia final. |

## 16. Reflexion tecnica

Esta practica permitio comprender el funcionamiento de un sistema distribuido cliente-servidor usando gRPC. El principal aprendizaje fue que el estado del juego debe centralizarse en el servidor para evitar inconsistencias entre jugadores. Tambien se observo la importancia de proteger el estado compartido con locks, ya que multiples clientes pueden enviar acciones casi al mismo tiempo.

Otro punto importante fue la sincronizacion. En lugar de depender de polling constante, el sistema usa streaming para enviar actualizaciones cuando ocurre un cambio real en el juego. Esto reduce trafico innecesario y mantiene a todos los clientes con una vista consistente del tablero.

Durante las pruebas surgieron problemas reales de integracion, como campos omitidos por Protobuf cuando su valor era cero, sesiones compartidas entre pestanas del navegador y multiples suscripciones activas. Resolver estos problemas ayudo a fortalecer la robustez del sistema y demuestra un proceso de depuracion propio de una aplicacion distribuida real.

## 17. Conclusiones

El proyecto cumple con el objetivo de construir un juego de memoria distribuido con gRPC. El servidor coordina la partida, administra turnos, valida jugadas, sincroniza el estado con clientes, registra metricas y permite consultar historial. La solucion cuenta con cliente web, cliente de consola, panel administrativo y soporte para Docker/LAN.

Con las evidencias capturadas y agregadas al reporte final, se demuestra el funcionamiento multi-cliente, la sincronizacion en tiempo real, el control de turnos, la finalizacion de partidas y el almacenamiento de metricas, cubriendo los criterios principales de la rubrica.

