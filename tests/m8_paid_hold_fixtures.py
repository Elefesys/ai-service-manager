"""An isolated worker process that can be stopped at either durable boundary."""

import asyncio
import os
import sys

from asm.messaging.adapter import ControlledAdapter
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import run
from sqlalchemy.ext.asyncio import create_async_engine


async def run_until_boundary(boundary: str) -> None:
    assert boundary in {"paid_hold_before_apply", "paid_hold_after_commit"}

    async def pause(name: str) -> None:
        if name == boundary:
            print(name, flush=True)
            await asyncio.Future()

    engine = create_async_engine(os.environ["ASM_DATABASE_URL"], hide_parameters=True)
    try:
        await run(
            "worker",
            MessagingDatabase(engine, barrier=pause, environment="TEST"),
            ControlledAdapter(environment="TEST"),
            asyncio.Event(),
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run_until_boundary(sys.argv[1]))
