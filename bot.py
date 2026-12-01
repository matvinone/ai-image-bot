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
    # Актуальный OpenAI-совместимый эндпоинт Chad API
    url = "https://api.chadgpt.ru/v1/images/generations"
    headers = {
        "Authorization": f"Bearer {CHAD_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "prompt": prompt,
        "model": "flux-schnell",
        "n": 1,
        "size": "1024x1024"
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url, 
                json=payload, 
                headers=headers, 
                timeout=aiohttp.ClientTimeout(total=120)
            ) as response:
                try:
                    data = await response.json()
                except Exception:
                    text_resp = await response.text()
                    return None, f"Ошибка сервера ({response.status}): {text_resp[:200]}"
                
                print(f"[API Status {response.status}]: {data}")

                if response.status == 200:
                    # Разбор стандартного ответа OpenAI API: {"data": [{"url": "..."}]}
                    if "data" in data and isinstance(data["data"], list) and len(data["data"]) > 0:
                        img_url = data["data"][0].get("url") or data["data"][0].get("b64_json")
                        if img_url:
                            return img_url, None
                    
                    # Запасной разбор альтернативных ключей
                    img_url = data.get("image_url") or data.get("url") or data.get("response")
                    if img_url:
                        return img_url, None
                        
                    return None, f"Не удалось извлечь изображение из ответа: {data}"
                else:
                    error_msg = data.get("error", {}).get("message") or data.get("error_message") or data.get("detail") or str(data)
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
