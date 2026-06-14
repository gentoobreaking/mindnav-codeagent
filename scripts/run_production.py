import asyncio
import logging
from interface.tg_bot import TelegramInterface
from engine.graph import build_project_graph

async def main():
    graph = build_project_graph(use_redis=True)
    bot = TelegramInterface(graph=graph)
    await bot.run_async()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
