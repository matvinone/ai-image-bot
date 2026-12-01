import os
import asyncio
import logging
import random
import time
import urllib.parse
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import BufferedInputFile

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def translate_to_en(text: str) -> str:
    """Перевод запроса на английский язык через надежный API."""
    try:
        url = "https://translate.googleapis.com/translate_a/single"
        params = {
            "client": "gtx",
            "sl": "auto",
            "tl": "en",
            "dt": "t",
            "q": text
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    translated = "".join([part[0] for part in data[0] if part[0]])
                    if translated.strip():
                        return translated.strip()
    except Exception as e:
        logging.error(f"Ошибка перевода: {e}")
    return text

async def generate_flux_image(prompt: str) -> tuple[bytes | None, str | None]:
    # 1. Обязательный перевод запроса
    en_prompt = await translate_to_en(prompt)
    logging.info(f"Оригинальный запрос: {prompt} | Переведенный промпт: {en_prompt}")

    # 2. Уникальный seed и метка времени для полного сброса кэша
    seed = random.randint(100000, 999999999)
    timestamp = int(time.time() * 1000)

    # 3. Список независимых провайдеров генерации
    providers = [
        # Провайдер 1: Прямой шлюз Flux с уникальным seed и отключенным кэшем
        f"https://image.pollinations.ai/prompt/{urllib.parse.quote(en_prompt)}?model=flux&seed={seed}&width=1024&height=1024&nologo=true&enhance=false&t={timestamp}",
        
        # Провайдер 2: Резервный турбо-шлюз
        f"https://image.pollinations.ai/prompt/{urllib.parse.quote(en_prompt)}?model=turbo&seed={seed}&width=1024&height=1024&nologo=true&t={timestamp}"
    ]

    headers = {
        "User-Agent": f"TelegramBot/{random.randint(100, 999)} (Python aiohttp)",
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache"
    }

    async with aiohttp.ClientSession(headers=headers) as session:
        for idx, url in enumerate(providers, start=1):
            try:
                logging.info(f"Отправка запроса к провайдеру #{idx}...")
                async with session.get(url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=50)) as resp:
                    if resp.status == 200:
                        content_type = resp.headers.get("Content-Type", "")
                        image_bytes = await resp.read()
                        
                        # Проверяем, что вернулась именно картинка и она не пустая
                        if len(image_bytes) > 5000 and ("image" in content_type or image_bytes.startswith(b"\xff\xd8") or image_bytes.startswith(b"\x89PNG") or b"WEBP" in image_bytes[:20]):
                            return image_bytes, None
                    else:
                        logging.warning(f"Провайдер #{idx} вернул статус {resp.status}")
            except Exception as e:
                logging.warning(f"Ошибка провайдера #{idx}: {e}")

    return None, "Не удалось получить изображение от серверов генерации. Попробуйте еще раз через минуту."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Бот для генерации изображений готов к работе!**\n\n"
        "Напишите любой подробный запрос (например: *Собака лабрадор ловит ртом снежинки на зимней улице*), и я сгенерирую картинку точно по описанию.",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение по вашему описанию, пожалуйста, подождите...")

    try:
        image_bytes, error = await generate_flux_image(prompt)

        if image_bytes:
            photo = BufferedInputFile(file=image_bytes, filename="generated.jpg")
            await message.reply_photo(
                photo=photo,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Ошибка отправки фото: {e}")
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
