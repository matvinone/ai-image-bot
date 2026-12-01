import os
import asyncio
import logging
import urllib.parse
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    # Кодируем текстовый запрос для безопасной передачи в URL
    encoded_prompt = urllib.parse.quote(prompt)
    
    # Генератор изображений высокой четкости (Flux / SDXL)
    image_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true&model=flux"

    try:
        # Проверяем доступность и валидность сгенерированного изображения
        async with aiohttp.ClientSession() as session:
            async with session.get(image_url, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                if resp.status == 200:
                    return image_url, None
                else:
                    return None, f"Сервер вернул статус HTTP {resp.status}"
    except asyncio.TimeoutError:
        return None, "Превышено время ожидания ответа от нейросети."
    except Exception as e:
        return None, f"Ошибка сети: {e}"

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Привет!**\n\n"
        "Я бот для генерации изображений с помощью нейросетей.\n"
        "Просто напиши мне, что ты хочешь увидеть на картинке!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение, пожалуйста, подождите...")

    try:
        image_url, error = await request_image_generation(prompt)

        if image_url:
            await message.reply_photo(
                photo=image_url,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Не удалось сгенерировать изображение:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот успешно запущен и готов генерировать картинки!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
