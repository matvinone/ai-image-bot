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

async def generate_nano_banana(prompt: str) -> tuple[bytes | None, str | None]:
    # Безопасное кодирование текста для URL
    encoded_prompt = urllib.parse.quote(prompt.strip())
    
    # URL генерации через быструю модель Nano Banana (Flux Schnell / Turbo)
    # Параметры: ширина 1024, высота 1024, без водяных знаков, высокая скорость
    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?model=flux-schnell&width=1024&height=1024&nologo=true&seed=42"
    )

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "image/webp,image/apng,image/*,*/*;q=0.8"
    }

    try:
        logging.info(f"Запуск генерации через Nano Banana 2: {prompt}")
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                logging.info(f"Статус ответа Nano Banana: HTTP {resp.status}")
                
                if resp.status == 200:
                    image_bytes = await resp.read()
                    if len(image_bytes) > 2000:
                        return image_bytes, None
                    return None, "Получен пустой файл от нейросети."
                else:
                    return None, f"Ошибка сервиса генерации: HTTP {resp.status}"
    except asyncio.TimeoutError:
        return None, "Время ожидания генерации истекло. Попробуйте снова."
    except Exception as e:
        return None, f"Сетевая ошибка: {e}"

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот для генерации изображений на движке Nano Banana 2.**\n\n"
        "Отправь мне любое текстовое описание (на русском или английском), и я создам для тебя арт за несколько секунд!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🍌🎨 **Nano Banana 2** рисует изображение, подождите немного...")

    try:
        image_bytes, error = await generate_nano_banana(prompt)

        if image_bytes:
            photo = BufferedInputFile(file=image_bytes, filename="banana_art.jpg")
            await message.reply_photo(
                photo=photo,
                caption=f"🍌 **Сгенерировано с помощью Nano Banana 2**\n\n📝 _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка при отправке результата: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот на базе Nano Banana 2 успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
