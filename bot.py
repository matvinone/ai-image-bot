import os
import asyncio
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

# Получаем ключи из переменных окружения хостинга
TELEGRAM_BOT_TOKEN = 9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc("TELEGRAM_BOT_TOKEN")
CHAD_API_KEY = chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720("CHAD_API_KEY")

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("Ошибка: Не указан TELEGRAM_BOT_TOKEN в переменных окружения!")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def request_image_generation(prompt: str) -> str:
    url = "https://api.chadgpt.ru/api/v1/image/generations"
    headers = {
        "Authorization": f"Bearer {CHAD_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "prompt": prompt
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get("image_url") or data.get("url")
                else:
                    error_data = await response.text()
                    print(f"Ошибка API: {error_data}")
                    return None
    except Exception as e:
        print(f"Исключение при запросе: {e}")
        return None

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 Привет! Напиши мне текстовый запрос, и я сгенерирую для тебя изображение."
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    
    if not prompt:
        await message.answer("Пожалуйста, отправьте текстовое описание.")
        return

    status_msg = await message.answer("🎨 Генерирую изображение, пожалуйста, подождите...")

    image_url = await request_image_generation(prompt)

    if image_url:
        await message.reply_photo(
            photo=image_url,
            caption=f"✨ **Результат:**\n_{prompt}_",
            parse_mode="Markdown"
        )
    else:
        await message.answer("❌ Не удалось сгенерировать изображение. Проверьте запрос или баланс API.")
    
    await status_msg.delete()

async def main():
    print("Бот успешно запущен на хостинге!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())