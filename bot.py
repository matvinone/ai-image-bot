import os
import asyncio
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

# Получаем ключи из переменных окружения хостинга (или берем значения по умолчанию)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("Ошибка: Не указан TELEGRAM_BOT_TOKEN!")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Функция запроса генерации изображения к API Chad
async def request_image_generation(prompt: str) -> str:
    url = "https://ask.chadgpt.ru/api/public/image-create"
    headers = {
        "Content-Type": "application/json"
    }
    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt,
        "width": 1024,
        "height": 1024
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=90)) as response:
                print(f"[API HTTP статус]: {response.status}")
                data = await response.json()
                print(f"[API Ответ]: {data}")
                
                if response.status == 200 and data.get("is_success"):
                    return data.get("image_url")
                else:
                    error_msg = data.get("error_message") or data
                    print(f"Ошибка API: {error_msg}")
                    return None
    except Exception as e:
        print(f"Исключение при запросе: {e}")
        return None

# Обработчик команды /start
@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 Привет! Напиши мне текстовый запрос, и я сгенерирую для тебя изображение."
    )

# Обработчик текстовых сообщений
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
    
    try:
        await status_msg.delete()
    except Exception:
        pass

async def main():
    print("Бот запускается...")
    await bot.delete_webhook(drop_pending_updates=True)
    print("Бот успешно запущен на хостинге!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
