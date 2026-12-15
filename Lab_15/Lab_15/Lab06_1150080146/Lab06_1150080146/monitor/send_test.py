import asyncio
from getpass import getpass
from telegram import Bot
from telegram.error import InvalidToken, TelegramError


async def main():
    token = getpass("Bot token (hidden): ").strip()
    chat_id = int(input("Your chat ID: ").strip())
    async with Bot(token=token) as bot:
        text = "Lab 6 | Tin nhan thu nghiem"
        await bot.send_message(chat_id=chat_id, text=text)
        print("[OK] Da gui. Mo Telegram de kiem tra.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except ValueError:
        print("[LOI] Chat ID phai la so (vi du 123456789).")
    except InvalidToken:
        print("[LOI] Token sai. Sao chep lai token tu BotFather.")
    except TelegramError as error:
        print("[LOI] Telegram:", type(error).__name__)
    except KeyboardInterrupt:
        print("Stopped by user.")
