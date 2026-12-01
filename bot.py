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
    endpoints = [
        # Вариант 1: Стандартный OpenAI-совместимый эндпоинт Chad API v1
        {
            "url": "https://ask.chadgpt.ru/api/v1/images/generations",
            "headers": {
                "Authorization": f"Bearer {CHAD_API_KEY}",
                "Content-Type": "application/json"
            },
            "payload": {
                "prompt": prompt,
                "model": "dall-e-3",
                "n": 1,
                "size": "1024x1024"
            }
        },
        # Вариант 2: Публичный эндпоинт Chad Flux
        {
            "url": "https://ask.chadgpt.ru/api/public/flux/imagine",
            "headers": {"Content-Type": "application/json"},
            "payload": {
                "api_key": CHAD_API_KEY,
                "prompt": prompt
            }
        }
    ]

    last_error = "Неизвестная ошибка"

    async with aiohttp.ClientSession() as session:
        for ep in endpoints:
            try:
                print(f"[API Request] Отправка запроса на: {ep['url']}")
                async with session.post(
                    ep["url"], 
                    json=ep["payload"], 
                    headers=ep["headers"], 
                    timeout=aiohttp.ClientTimeout(total=120)
                ) as response:
                    print(f"[API Status]: {response.status}")
                    
                    if response.status == 200:
                        data = await response.json()
                        print(f"[API Response 200]: {data}")
                        
                        # Обработка формата OpenAI { data: [{ url: "..." }] }
                        if "data" in data and isinstance(data["data"], list) and len(data["data"]) > 0:
                            img_url = data["data"][0].get("url") or data["data"][0].get("b64_json")
                            if img_url:
                                return img_url, None

                        # Обработка прямого формата Chad
                        img_url = data.get("image_url") or data.get("url") or data.get("response") or data.get("result")
                        if img_url:
                            return img_url, None

                        return None, f"Не удалось найти URL в ответе: {data}"
                    
                    elif response.status == 404:
                        last_error = f"404 Not Found на {ep['url']}"
                        continue
                    else:
                        data = await response.json()
                        last_error = data.get("error_message") or data.get("message") or data.get("detail") or str(data)
                        return None, last_error

            except Exception as e:
                print(f"[Exception on {ep['url']}]: {e}")
                last_error = str(e)

    return None, last_error

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer("👋 Привет! Напиши текстовое описание, и я создам картинку.")

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение, пожалуйста, подождите...")
    image_url, error = await request_image_generation(prompt)

    if image_url:
        await message.reply_photo(photo=image_url, caption=f"✨ **Результат:**\n_{prompt}_", parse_mode="Markdown")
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
