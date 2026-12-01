import os
import asyncio
import logging
import urllib.parse
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import BufferedInputFile

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def generate_image_bytes(prompt: str) -> tuple[bytes | None, str | None]:
    safe_prompt = urllib.parse.quote(prompt.strip())
    
    # Список зеркал генерации
    urls = [
        f"https://image.pollinations.ai/prompt/{safe_prompt}",
        f"https://pollinations.ai/p/{safe_prompt}",
        f"https://api.airforce/imagine?prompt={safe_prompt}"
    ]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"
    }

    async with aiohttp.ClientSession(headers=headers) as session:
        for url in urls:
            try:
                logging.info(f"Запрос к генератору: {url}")
                async with session.get(url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                    logging.info(f"Ответ от {url}: HTTP {resp.status}")
                    if resp.status == 200:
                        image_data = await resp.read()
                        if len(image_data) > 5000:
                            return image_data, None
                        else:
                            logging.warning(f"Файл слишком мал: {len(image_data)} байт")
                    else:
                        logging.warning(f"Ошибка HTTP: {resp.status}")
            except Exception as e:
                logging.warning(f"Исключение при запросе {url}: {e}")

    return None, "Сервера генерации временно перегружены. Попробуйте еще раз через несколько секунд."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Привет!**\n\n"
        "Я бот для создания картинок с помощью нейросети.\n"
        "Напишите мне текстовый запрос, и я пришлю результат!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение, это займет около 5-10 секунд...")

    try:
        image_bytes, error = await generate_image_bytes(prompt)

        if image_bytes:
            photo_file = BufferedInputFile(file=image_bytes, filename="art.jpg")
            await message.reply_photo(
                photo=photo_file,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Не удалось сгенерировать:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
