"""Test helpers: free ports and an in-process stub harness built on taskbridge."""

import asyncio
import contextlib
import socket

import taskbridge


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def wait_for_port(port: int, timeout_sec: float = 10.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout_sec
    while True:
        try:
            _, writer = await asyncio.open_connection("127.0.0.1", port)
        except OSError:
            if asyncio.get_running_loop().time() > deadline:
                raise
            await asyncio.sleep(0.05)
        else:
            writer.close()
            await writer.wait_closed()
            return


@contextlib.asynccontextmanager
async def stub_harness(handler):
    """Serves `handler(session)` with taskbridge on a free port and yields its WebSocket URL."""
    port = free_port()
    server = asyncio.create_task(taskbridge.serve_forever(handler, port))
    try:
        await wait_for_port(port)
        yield f"ws://127.0.0.1:{port}"
    finally:
        server.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await server
