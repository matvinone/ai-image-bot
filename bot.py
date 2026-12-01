import os
import asyncio
import logging
import random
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
    """Быстрый перевод запроса на английский для точной генерации нейросетью."""
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    translated = "".join([segment[0] for segment in data[0] if segment[0]])
                    return translated
    except Exception as e:
        logging.warning(f"Ошибка перевода, используем исходный текст: {e}")
    return text

async def generate_nano_banana(prompt: str) -> tuple[bytes | None, str | None]:
    # 1. Переводим запрос на английский язык для 100% точности деталей
    en_prompt = await translate_to_en(prompt)
    logging.info(f"Оригинал: {prompt} | Промпт для модели: {en_prompt}")

    # 2. Генерируем случайный seed для уникальности картинки
    seed = random.randint(1, 99999999)
    encoded_prompt = urllib.parse.quote(en_prompt)

    # 3. Запрос к модели Flux / Nano Banana 2 с высоким разрешением и без логотипов
    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?model=flux&width=1024&height=1024&seed={seed}&nologo=true&enhance=true"
    )

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "image/webp,image/apng,image/*,*/*;q=0.8"
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                if resp.status == 200:
                    image_bytes = await resp.read()
                    if len(image_bytes) > 3000:
                        return image_bytes, None
                    return None, "Файл изображения поврежден или пуст."
                return None, f"Ошибка сервера генерации (HTTP {resp.status})"
    except asyncio.TimeoutError:
        return None, "Время генерации истекло. Попробуйте еще раз."
    except Exception as e:
        return None, f"Ошибка соединения: {e}"

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот для генерации изображений на базе Nano Banana 2 (Flux).**\n\n"
        "Напиши мне подробное описание на русском, и я нарисую именно то, что ты задумал!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 **Nano Banana 2** генерирует изображение, подождите...")

    try:
        image_bytes, error = await generate_nano_banana(prompt)

        if image_bytes:
            photo = BufferedInputFile(file=image_bytes, filename="result.jpg")
            await message.reply_photo(
                photo=photo,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Не удалось создать картинку:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот Nano Banana 2 успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
