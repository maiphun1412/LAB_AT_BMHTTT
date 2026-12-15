import asyncio
from getpass import getpass
from telegram import Bot
from telegram.error import InvalidToken, TelegramError


async def main():
    token = getpass("Bot token (hidden): ").strip()
    async with Bot(token=token) as bot:
        me = await bot.get_me()
        print("[OK] Token dung. Bot:", me.username)
        updates = await bot.get_updates(allowed_updates=["message"])
        found = False
        for update in updates:
            msg = update.message
            if msg and msg.text and msg.text.strip():
                command = msg.text.split()[0].split("@")[0]
                if command in ("/start", "/id"):
                    print("Chat ID:", msg.chat.id, "Type:", msg.chat.type)
                    found = True
        if not found:
            print("Chua thay /start. Gui lai /start roi chay lai.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except InvalidToken:
        print("[LOI] Token sai. Sao chep lai token tu BotFather.")
    except TelegramError as error:
        print("[LOI] Telegram:", type(error).__name__)
    except KeyboardInterrupt:
        print("Stopped by user.")
