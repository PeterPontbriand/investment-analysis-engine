"""The transport layer: the only module that knows how the host talks to the adapter.

The first transport is standard input and output: the host starts the adapter as a child process. A network transport
is a later, additive change to this module only.
"""

import asyncio

from mcp.server.stdio import stdio_server

from investment_analysis_mcp.connection import connect
from investment_analysis_mcp.server import build_server


async def serve_stdio(workspace: str | None) -> None:
    """Connect to the engine, then serve the host over standard input and output until it closes them."""
    connection = await connect(workspace=workspace)
    server = build_server(connection)
    try:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(read_stream, write_stream, server.create_initialization_options())
    finally:
        if connection.client is not None:
            await connection.client.aclose()


def run_stdio(workspace: str | None) -> None:
    """Run the adapter over standard input and output."""
    asyncio.run(serve_stdio(workspace))
