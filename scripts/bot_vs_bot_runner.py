from __future__ import annotations

import argparse
import json
import random
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any
from urllib import error, request


FIRST_NAMES = [
    "Sofia", "Mateo", "Valentina", "Santiago", "Camila", "Sebastian", "Lucia", "Nicolas",
    "Martina", "Diego", "Isabella", "Daniel", "Renata", "Andres", "Emilia", "Gabriel",
    "Paula", "Joaquin", "Elena", "Leonardo", "Ana", "Ricardo", "Diana", "Fernando",
    "Carla", "Bruno", "Noelia", "Alonso", "Julieta", "Martin", "Ariana", "Adrian",
    "Mia", "Hector", "Irene", "Rafael", "Natalia", "Pablo", "Celia", "Julian",
]

LAST_NAMES = [
    "Garcia", "Rodriguez", "Martinez", "Lopez", "Hernandez", "Gonzalez", "Perez", "Sanchez",
    "Ramirez", "Torres", "Flores", "Rivera", "Gomez", "Diaz", "Vargas", "Ruiz",
    "Ortega", "Castro", "Mendoza", "Silva", "Morales", "Rojas", "Navarro", "Romero",
    "Suarez", "Cruz", "Medina", "Vega", "Paredes", "Campos", "Herrera", "Soto",
    "Aguilar", "Reyes", "Ibarra", "Luna", "Cabrera", "Salazar", "Nunez", "Delgado",
]


@dataclass
class BotMemory:
    known_positions: dict[str, set[tuple[int, int]]] = field(default_factory=dict)

    def remember(self, value: str, pos: tuple[int, int]) -> None:
        self.known_positions.setdefault(value, set()).add(pos)

    def forget_position(self, pos: tuple[int, int]) -> None:
        for value in list(self.known_positions.keys()):
            if pos in self.known_positions[value]:
                self.known_positions[value].discard(pos)
            if not self.known_positions[value]:
                del self.known_positions[value]

    def find_known_pair(self, valid_positions: set[tuple[int, int]]) -> tuple[tuple[int, int], tuple[int, int]] | None:
        for value, positions in self.known_positions.items():
            candidates = [p for p in positions if p in valid_positions]
            if len(candidates) >= 2:
                return candidates[0], candidates[1]
        return None

    def find_pair_for_value(
        self,
        value: str,
        first: tuple[int, int],
        valid_positions: set[tuple[int, int]],
    ) -> tuple[int, int] | None:
        positions = self.known_positions.get(value, set())
        for pos in positions:
            if pos != first and pos in valid_positions:
                return pos
        return None


class ApiClient:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        data = None
        headers = {"Content-Type": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")

        req = request.Request(url=url, data=data, method=method, headers=headers)
        try:
            with request.urlopen(req, timeout=self.timeout) as resp:
                content = resp.read().decode("utf-8")
                if not content:
                    return {}
                return json.loads(content)
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"HTTP {exc.code} {method} {path}: {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"No se pudo conectar a {url}: {exc.reason}") from exc

    def get_state(self) -> dict[str, Any]:
        return self._call("GET", "/api/state")

    def admin_reset(self) -> dict[str, Any]:
        return self._call("POST", "/api/admin/reset", {})

    def admin_start(self) -> dict[str, Any]:
        return self._call("POST", "/api/admin/start", {})

    def join(self, player_name: str, session_id: str, latency_ms: float) -> dict[str, Any]:
        return self._call(
            "POST",
            "/api/join",
            {
                "player_name": player_name,
                "session_id": session_id,
                "client_latency_ms": latency_ms,
            },
        )

    def preview(self, player_id: str, row: int, col: int, session_id: str, latency_ms: float) -> dict[str, Any]:
        return self._call(
            "POST",
            "/api/preview",
            {
                "player_id": player_id,
                "row": row,
                "col": col,
                "session_id": session_id,
                "client_latency_ms": latency_ms,
            },
        )

    def play(
        self,
        player_id: str,
        first: tuple[int, int],
        second: tuple[int, int],
        session_id: str,
        latency_ms: float,
    ) -> dict[str, Any]:
        return self._call(
            "POST",
            "/api/play",
            {
                "player_id": player_id,
                "first_row": first[0],
                "first_col": first[1],
                "second_row": second[0],
                "second_col": second[1],
                "session_id": session_id,
                "client_latency_ms": latency_ms,
            },
        )


def generate_unique_name(used_names: set[str]) -> str:
    max_attempts = 5000
    for _ in range(max_attempts):
        candidate = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        if candidate not in used_names:
            used_names.add(candidate)
            return candidate

    fallback = f"Jugador {uuid.uuid4().hex[:8]}"
    used_names.add(fallback)
    return fallback


def board_cells(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    board = snapshot.get("board", {})
    return board.get("cells", [])


def unmatched_positions(snapshot: dict[str, Any]) -> set[tuple[int, int]]:
    positions: set[tuple[int, int]] = set()
    for cell in board_cells(snapshot):
        if not cell.get("is_matched", False):
            positions.add((int(cell.get("row", 0)), int(cell.get("col", 0))))
    return positions


def update_memories(memories: dict[str, BotMemory], snapshot: dict[str, Any]) -> None:
    matched_positions: set[tuple[int, int]] = set()
    revealed: list[tuple[str, tuple[int, int]]] = []

    for cell in board_cells(snapshot):
        pos = (int(cell.get("row", 0)), int(cell.get("col", 0)))
        value = str(cell.get("value", ""))
        if cell.get("is_matched", False):
            matched_positions.add(pos)
        if (cell.get("is_revealed", False) or cell.get("is_matched", False)) and value and value != "■":
            revealed.append((value, pos))

    for memory in memories.values():
        for pos in matched_positions:
            memory.forget_position(pos)
        for value, pos in revealed:
            if pos not in matched_positions:
                memory.remember(value, pos)


def choose_first(memory: BotMemory, snapshot: dict[str, Any]) -> tuple[int, int]:
    valid = unmatched_positions(snapshot)
    pair = memory.find_known_pair(valid)
    if pair:
        return pair[0]
    return random.choice(list(valid))


def choose_second(
    memory: BotMemory,
    snapshot: dict[str, Any],
    first: tuple[int, int],
    first_value: str,
) -> tuple[int, int]:
    valid = unmatched_positions(snapshot)
    if first in valid:
        valid.remove(first)

    known = memory.find_pair_for_value(first_value, first, valid)
    if known:
        return known

    return random.choice(list(valid))


def play_one_match(
    api: ApiClient,
    bot_count: int,
    used_names: set[str],
    think_min_ms: int,
    think_max_ms: int,
    max_turns: int,
) -> dict[str, Any]:
    api.admin_reset()

    players: dict[str, dict[str, str]] = {}
    memories: dict[str, BotMemory] = {}

    for i in range(bot_count):
        name = generate_unique_name(used_names)
        session_id = f"sid-{uuid.uuid4()}"
        joined = api.join(name, session_id, latency_ms=random.uniform(40, 180))
        players[name] = {
            "player_id": joined["player_id"],
            "session_id": session_id,
        }
        memories[name] = BotMemory()

    api.admin_start()
    snapshot = api.get_state()
    update_memories(memories, snapshot)

    rows = int(snapshot.get("board", {}).get("rows", 4))
    cols = int(snapshot.get("board", {}).get("cols", 4))
    board_cells_count = max(1, rows * cols)
    effective_max_turns = max(max_turns, board_cells_count * 80)

    turns = 0
    while not snapshot.get("game_over", False):
        turns += 1
        if turns > effective_max_turns:
            raise RuntimeError(
                f"Se alcanzo el limite de turnos de seguridad ({effective_max_turns})"
            )

        current_name = snapshot.get("current_turn_player_name", "")
        if current_name not in players:
            time.sleep(0.05)
            snapshot = api.get_state()
            continue

        player = players[current_name]
        memory = memories[current_name]

        valid = unmatched_positions(snapshot)
        known_pair = memory.find_known_pair(valid)
        if known_pair:
            first, second = known_pair
        else:
            first = choose_first(memory, snapshot)
            second = random.choice(list(valid - {first}))

        play: dict[str, Any] | None = None
        while True:
            try:
                play = api.play(
                    player_id=player["player_id"],
                    first=first,
                    second=second,
                    session_id=player["session_id"],
                    latency_ms=random.uniform(40, 180),
                )
                break
            except RuntimeError as exc:
                message = str(exc)
                if (
                    "Espera a que termine la jugada actual" in message
                    or "Espera a que termine la revelacion temporal del miss" in message
                    or "No es tu turno" in message
                ):
                    time.sleep(0.05)
                    snapshot = api.get_state()
                    update_memories(memories, snapshot)
                    play = None
                    break
                raise

        if play is None:
            continue

        snapshot = play.get("snapshot", snapshot)
        update_memories(memories, snapshot)

        think_ms = random.randint(think_min_ms, think_max_ms)
        time.sleep(think_ms / 1000.0)

    winners = snapshot.get("winners", [])
    return {
        "match_id": snapshot.get("match_id", ""),
        "winners": winners,
        "turns": turns,
        "board": f"{snapshot.get('board', {}).get('rows', 0)}x{snapshot.get('board', {}).get('cols', 0)}",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generador de partidas bot-vs-bot para poblar data")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="URL base del servidor web")
    parser.add_argument("--matches", type=int, default=300, help="Numero de partidas a generar")
    parser.add_argument("--bots", type=int, default=2, help="Numero de bots por partida (2-4)")
    parser.add_argument(
        "--bots-mode",
        choices=["fixed", "mixed"],
        default="fixed",
        help="fixed: usa --bots en todas las partidas; mixed: alterna segun --bots-seq",
    )
    parser.add_argument(
        "--bots-seq",
        default="2,3,4",
        help="Secuencia de bots para modo mixed (ej: 2,3,4 o 2,2,3,4)",
    )
    parser.add_argument("--think-min-ms", type=int, default=50, help="Espera minima entre jugadas")
    parser.add_argument("--think-max-ms", type=int, default=180, help="Espera maxima entre jugadas")
    parser.add_argument("--max-turns", type=int, default=500, help="Limite de seguridad por partida")
    parser.add_argument("--timeout", type=float, default=10.0, help="Timeout HTTP por request")
    return parser.parse_args()


def parse_bots_seq(raw: str) -> list[int]:
    values: list[int] = []
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        value = int(token)
        if value < 2 or value > 4:
            raise ValueError("Cada valor en --bots-seq debe estar entre 2 y 4")
        values.append(value)

    if not values:
        raise ValueError("--bots-seq no puede quedar vacio")
    return values


def main() -> None:
    args = parse_args()

    if args.bots < 2 or args.bots > 4:
        raise SystemExit("--bots debe estar entre 2 y 4")
    if args.matches < 1:
        raise SystemExit("--matches debe ser >= 1")

    bots_seq: list[int] = []
    if args.bots_mode == "mixed":
        try:
            bots_seq = parse_bots_seq(args.bots_seq)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc

    api = ApiClient(base_url=args.base_url, timeout=args.timeout)
    used_names: set[str] = set()
    if args.bots_mode == "fixed":
        print(f"Generando {args.matches} partidas en {args.base_url} con {args.bots} bots...")
    else:
        print(
            f"Generando {args.matches} partidas en {args.base_url} en modo mixed "
            f"con secuencia {bots_seq}..."
        )

    started = time.time()
    board_counter: Counter[str] = Counter()
    for i in range(1, args.matches + 1):
        bot_count = args.bots if args.bots_mode == "fixed" else bots_seq[(i - 1) % len(bots_seq)]
        result = play_one_match(
            api=api,
            bot_count=bot_count,
            used_names=used_names,
            think_min_ms=args.think_min_ms,
            think_max_ms=args.think_max_ms,
            max_turns=args.max_turns,
        )
        board_counter[result["board"]] += 1
        print(
            f"[{i}/{args.matches}] match={result['match_id'][:8]} "
            f"bots={bot_count} board={result['board']} turns={result['turns']} winners={','.join(result['winners'])}"
        )

    elapsed = time.time() - started
    print(f"Listo. {args.matches} partidas generadas en {elapsed:.1f}s")
    if board_counter:
        print("Distribucion de tableros generados:")
        for board_size in sorted(board_counter.keys()):
            print(f"  {board_size}: {board_counter[board_size]}")


if __name__ == "__main__":
    main()
