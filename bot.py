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
    # Безопасно кодируем запрос
    safe_prompt = urllib.parse.quote(prompt.strip())
    
    # Список надежных публичных провайдеров генерации изображений
    urls = [
        f"https://image.pollinations.ai/prompt/{safe_prompt}?width=1024&height=1024&nologo=true",
        f"https://api.airforce/imagine?prompt={safe_prompt}&size=1:1"
    ]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    async with aiohttp.ClientSession(headers=headers) as session:
        for url in urls:
            try:
                logging.info(f"Запрос к генератору: {url}")
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                    if resp.status == 200:
                        content_type = resp.headers.get("Content-Type", "")
                        # Проверяем, что вернулось именно изображение
                        if "image" in content_type or "octet-stream" in content_type:
                            image_data = await resp.read()
                            if len(image_data) > 1000:  # Проверка, что файл не пустой
                                return image_data, None
                    logging.warning(f"Провайдер {url} вернул статус {resp.status}")
            except Exception as e:
                logging.warning(f"Ошибка при запросе к {url}: {e}")

    return None, "Не удалось получить изображение от серверов генерации. Попробуйте другой запрос."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Привет!**\n\n"
        "Я бот для создания картинок по описанию.\n"
        "Напиши мне любой текст, и я сгенерирую изображение!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение, пожалуйста, подождите...")

    try:
        image_bytes, error = await generate_image_bytes(prompt)

        if image_bytes:
            # Отправляем готовую картинку напрямую в Telegram как байт-файл
            photo_file = BufferedInputFile(file=image_bytes, filename="generated.jpg")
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
