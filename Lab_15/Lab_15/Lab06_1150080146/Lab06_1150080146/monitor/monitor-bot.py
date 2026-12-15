import asyncio
from getpass import getpass
import psutil
from telegram import Bot
from telegram.error import InvalidToken, TelegramError


async def main():
    token = getpass("Bot token (hidden): ").strip()
    chat_id = int(input("Your chat ID: ").strip())
    async with Bot(token=token) as bot:
        for i in range(3):
            cpu = psutil.cpu_percent(interval=1)
            ram = psutil.virtual_memory().percent
            text = (f"Lab 6 | Sample {i + 1}\n"
                    f"CPU: {cpu:.1f}%\nRAM: {ram:.1f}%")
            await bot.send_message(chat_id=chat_id, text=text)
            print("Sent:", text.replace("\n", " | "))
            if i < 2:
                await asyncio.sleep(60)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped by user.")
    except ValueError:
        print("[LOI] Chat ID phai la so.")
    except InvalidToken:
        print("[LOI] Token sai. Sao chep lai token tu BotFather.")
    except TelegramError as error:
        print("[LOI] Telegram:", type(error).__name__)
