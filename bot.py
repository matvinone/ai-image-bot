import os
import asyncio
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    # Точный рабочий эндпоинт Chad API для генерации изображений
    url = "https://ask.chadgpt.ru/api/public/flux-image-create"
    headers = {"Content-Type": "application/json"}
    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url, 
                json=payload, 
                headers=headers, 
                timeout=aiohttp.ClientTimeout(total=120)
            ) as response:
                data = await response.json()
                print(f"[API Status {response.status}]: {data}")
                
                if response.status == 200:
                    img_url = (
                        data.get("image_url") 
                        or data.get("url") 
                        or data.get("response") 
                        or data.get("result")
                    )
                    if img_url:
                        return img_url, None
                    if data.get("is_success") is False:
                        return None, data.get("error_message") or str(data)
                    return None, f"Не удалось извлечь изображение: {data}"
                else:
                    error_msg = data.get("error_message") or data.get("message") or data.get("detail") or str(data)
                    return None, error_msg
    except Exception as e:
        print(f"Exception: {e}")
        return None, str(e)

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer("👋 Привет! Напиши текстовое описание, и я сгенерирую картинку.")

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение, пожалуйста, подождите...")
    image_url, error = await request_image_generation(prompt)

    if image_url:
        await message.reply_photo(
            photo=image_url, 
            caption=f"✨ **Результат:**\n_{prompt}_", 
            parse_mode="Markdown"
        )
    else:
        await message.answer(f"❌ Не удалось сгенерировать изображение.\nПричина: `{error}`", parse_mode="Markdown")
    
    try:
        await status_msg.delete()
    except Exception:
        pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    print("Бот успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
