import asyncio
import threading
import uvicorn

from app.bot import bot, dp
from app.database import init_db
from app.web import app


def run_web() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


async def main() -> None:
    init_db()
    web_thread = threading.Thread(target=run_web, daemon=True)
    web_thread.start()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
