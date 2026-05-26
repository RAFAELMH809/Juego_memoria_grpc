from __future__ import annotations

import asyncio
import json
import logging
from typing import Annotated
from typing import AsyncGenerator

import grpc
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from google.protobuf.json_format import MessageToDict

from generated import memory_game_pb2, memory_game_pb2_grpc

from .config import Settings
from .game_engine import GameEngine

LOGGER = logging.getLogger("memory.web")


class JoinPayload(BaseModel):
    player_name: str = Field(min_length=1, max_length=40)
    session_id: str = Field(default="", max_length=80)
    client_latency_ms: float | None = None


class PlayPayload(BaseModel):
    player_id: str = Field(min_length=1)
    first_row: int
    first_col: int
    second_row: int
    second_col: int
    session_id: str = Field(default="", max_length=80)
    client_latency_ms: float | None = None


class PreviewPayload(BaseModel):
    player_id: str = Field(min_length=1)
    row: int
    col: int
    session_id: str = Field(default="", max_length=80)
    client_latency_ms: float | None = None


class AdminBoardSizePayload(BaseModel):
    size: int


class AdminRemovePlayerPayload(BaseModel):
    player_id: str = Field(min_length=1)


def _grpc_target(settings: Settings) -> str:
    host = settings.grpc_host
    if host in {"0.0.0.0", "127.0.0.1", "localhost", ""}:
        host = "127.0.0.1"
    return f"{host}:{settings.grpc_port}"


def _proto_to_dict(message) -> dict:
    if message is None:
        return {}
    return MessageToDict(
        message,
        always_print_fields_with_no_presence=True,
        preserving_proto_field_name=True,
    )


def _raise_for_rpc_error(exc: grpc.RpcError) -> None:
    detail = exc.details() or "Error gRPC"
    if exc.code() == grpc.StatusCode.UNAVAILABLE:
        raise HTTPException(status_code=503, detail=detail)
    if exc.code() == grpc.StatusCode.NOT_FOUND:
        raise HTTPException(status_code=404, detail=detail)
    raise HTTPException(status_code=400, detail=detail)


def create_web_app(engine: GameEngine, settings: Settings) -> FastAPI:
    app = FastAPI(
        title="Memory Game Distributed Server",
        description="Panel de monitoreo del servidor gRPC del juego de memoria",
        version="1.0.0",
    )

    grpc_target = _grpc_target(settings)
    grpc_channel = grpc.insecure_channel(grpc_target)
    grpc_stub = memory_game_pb2_grpc.MemoryGameServiceStub(grpc_channel)

    @app.on_event("shutdown")
    def shutdown_grpc_channel() -> None:
        grpc_channel.close()

    templates = Jinja2Templates(directory=str(settings.data_dir.parent / "templates"))
    app.mount(
        "/static",
        StaticFiles(directory=str(settings.data_dir.parent / "static")),
        name="static",
    )

    @app.get("/", response_class=HTMLResponse)
    async def player_frontend(request: Request) -> HTMLResponse:
        snapshot = engine.get_snapshot()
        try:
            response = grpc_stub.GetBoardState(memory_game_pb2.BoardStateRequest())
            snapshot = _proto_to_dict(response.snapshot)
        except grpc.RpcError as exc:
            LOGGER.warning("No se pudo obtener snapshot via gRPC: %s", exc)
        return templates.TemplateResponse(
            request=request,
            name="play.html",
            context={
                "snapshot": snapshot,
                "project_title": "Juego de Memoria Distribuido con gRPC",
            },
        )

    @app.get("/admin", response_class=HTMLResponse)
    async def dashboard(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "snapshot": engine.get_admin_snapshot(),
                "project_title": "Juego de Memoria Distribuido con gRPC",
            },
        )

    @app.get("/api/state", response_class=JSONResponse)
    async def api_state() -> JSONResponse:
        try:
            response = grpc_stub.GetBoardState(memory_game_pb2.BoardStateRequest())
            return JSONResponse(_proto_to_dict(response.snapshot))
        except grpc.RpcError as exc:
            _raise_for_rpc_error(exc)

    @app.get("/api/state/admin", response_class=JSONResponse)
    async def api_state_admin() -> JSONResponse:
        return JSONResponse(engine.get_admin_snapshot())

    @app.post("/api/join", response_class=JSONResponse)
    async def api_join(payload: JoinPayload) -> JSONResponse:
        try:
            response = grpc_stub.JoinGame(
                memory_game_pb2.JoinGameRequest(
                    player_name=payload.player_name,
                    session_id=payload.session_id,
                    client_latency_ms=payload.client_latency_ms or 0.0,
                )
            )
            return JSONResponse(
                {
                    "accepted": response.accepted,
                    "reason": response.reason,
                    "player_id": response.player_id,
                    "snapshot": _proto_to_dict(response.snapshot),
                }
            )
        except grpc.RpcError as exc:
            _raise_for_rpc_error(exc)

    @app.post("/api/play", response_class=JSONResponse)
    async def api_play(payload: PlayPayload) -> JSONResponse:
        try:
            response = grpc_stub.PlayTurn(
                memory_game_pb2.PlayTurnRequest(
                    player_id=payload.player_id,
                    first=memory_game_pb2.Position(
                        row=payload.first_row,
                        col=payload.first_col,
                    ),
                    second=memory_game_pb2.Position(
                        row=payload.second_row,
                        col=payload.second_col,
                    ),
                    session_id=payload.session_id,
                    client_latency_ms=payload.client_latency_ms or 0.0,
                )
            )
            return JSONResponse(
                {
                    "accepted": response.accepted,
                    "reason": response.reason,
                    "matched": response.matched,
                    "game_over": response.game_over,
                    "snapshot": _proto_to_dict(response.snapshot),
                    "event": _proto_to_dict(response.event),
                }
            )
        except grpc.RpcError as exc:
            _raise_for_rpc_error(exc)

    @app.post("/api/preview", response_class=JSONResponse)
    async def api_preview(payload: PreviewPayload) -> JSONResponse:
        try:
            response = grpc_stub.PreviewFirstPick(
                memory_game_pb2.PreviewFirstPickRequest(
                    player_id=payload.player_id,
                    row=payload.row,
                    col=payload.col,
                    session_id=payload.session_id,
                    client_latency_ms=payload.client_latency_ms or 0.0,
                )
            )
            return JSONResponse(
                {
                    "success": response.success,
                    "reason": response.reason,
                    "row": response.row,
                    "col": response.col,
                    "value": response.value,
                    "snapshot": _proto_to_dict(response.snapshot),
                }
            )
        except grpc.RpcError as exc:
            _raise_for_rpc_error(exc)

    @app.post("/api/admin/start", response_class=JSONResponse)
    async def api_admin_start() -> JSONResponse:
        result = engine.admin_start_game()
        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["reason"])
        return JSONResponse(result)

    @app.post("/api/admin/reset", response_class=JSONResponse)
    async def api_admin_reset() -> JSONResponse:
        result = engine.admin_reset_match()
        return JSONResponse(result)

    @app.post("/api/admin/board-size", response_class=JSONResponse)
    async def api_admin_board_size(payload: AdminBoardSizePayload) -> JSONResponse:
        result = engine.admin_set_board_size(payload.size)
        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["reason"])
        return JSONResponse(result)

    @app.post("/api/admin/board-size/auto", response_class=JSONResponse)
    async def api_admin_board_size_auto() -> JSONResponse:
        result = engine.admin_use_auto_board()
        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["reason"])
        return JSONResponse(result)

    @app.post("/api/admin/remove-player", response_class=JSONResponse)
    async def api_admin_remove_player(payload: AdminRemovePlayerPayload) -> JSONResponse:
        result = engine.admin_remove_player(payload.player_id)
        if not result["success"]:
            raise HTTPException(status_code=400, detail=result["reason"])
        return JSONResponse(result)

    @app.get("/api/stats", response_class=JSONResponse)
    async def api_stats(match_id: str = "") -> JSONResponse:
        try:
            response = grpc_stub.GetStats(memory_game_pb2.StatsRequest(match_id=match_id))
            return JSONResponse(_proto_to_dict(response))
        except grpc.RpcError as exc:
            _raise_for_rpc_error(exc)

    @app.get("/api/history", response_class=JSONResponse)
    async def api_history(
        match_id: str = "",
        limit: Annotated[int, Query(ge=1, le=200)] = 25,
    ) -> JSONResponse:
        try:
            response = grpc_stub.GetMatchHistory(
                memory_game_pb2.MatchHistoryRequest(match_id=match_id, limit=limit)
            )
            return JSONResponse(_proto_to_dict(response))
        except grpc.RpcError as exc:
            _raise_for_rpc_error(exc)

    @app.get("/events")
    async def sse_events() -> StreamingResponse:
        subscription = engine.broadcaster.subscribe()

        async def event_stream() -> AsyncGenerator[str, None]:
            try:
                initial = engine.build_full_sync_update()
                yield f"event: game_update\ndata: {json.dumps(initial, ensure_ascii=False)}\n\n"

                while True:
                    try:
                        payload = await asyncio.to_thread(subscription.updates.get, True, 15)
                        yield f"event: game_update\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    except Exception:
                        yield "event: heartbeat\ndata: {}\n\n"
            except asyncio.CancelledError:
                LOGGER.info("SSE jugador cancelado")
                raise
            finally:
                engine.broadcaster.unsubscribe(subscription.subscription_id)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    @app.get("/events/admin")
    async def sse_events_admin() -> StreamingResponse:
        subscription = engine.broadcaster.subscribe()

        async def event_stream() -> AsyncGenerator[str, None]:
            try:
                initial = engine.build_full_sync_update()
                initial["snapshot"] = engine.get_admin_snapshot()
                yield f"event: game_update\ndata: {json.dumps(initial, ensure_ascii=False)}\n\n"

                while True:
                    try:
                        payload = await asyncio.to_thread(subscription.updates.get, True, 15)
                        admin_payload = dict(payload)
                        admin_payload["snapshot"] = engine.get_admin_snapshot()
                        yield f"event: game_update\ndata: {json.dumps(admin_payload, ensure_ascii=False)}\n\n"
                    except Exception:
                        yield "event: heartbeat\ndata: {}\n\n"
            except asyncio.CancelledError:
                LOGGER.info("SSE admin stream cancelado")
                raise
            finally:
                engine.broadcaster.unsubscribe(subscription.subscription_id)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    return app
