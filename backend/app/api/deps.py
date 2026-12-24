"""Dependency helpers: the shared graph, pools and checkpointer live on `app.state`."""

from typing import Annotated, Any

from fastapi import Depends, Request
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.db.connection import Pools


def get_graph(request: Request) -> Any:
    return request.app.state.graph


def get_pools(request: Request) -> Pools:
    return request.app.state.pools


def get_checkpointer(request: Request) -> AsyncPostgresSaver:
    return request.app.state.checkpointer


# Annotated aliases: `graph: GraphDep` instead of `graph: Any = Depends(get_graph)`.
GraphDep = Annotated[Any, Depends(get_graph)]
PoolsDep = Annotated[Pools, Depends(get_pools)]
CheckpointerDep = Annotated[AsyncPostgresSaver, Depends(get_checkpointer)]
