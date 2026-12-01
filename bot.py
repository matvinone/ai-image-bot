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
    # Список всех возможных актуальных вариантов API Chad
    variants = [
        # Вариант 1: Официальный быстрый эндпоинт (midjourney/flux)
        {
            "url": "https://ask.chadgpt.ru/api/public/midjourney/create",
            "headers": {"Content-Type": "application/json"},
            "payload": {
                "api_key": CHAD_API_KEY,
                "prompt": prompt
            }
        },
        # Вариант 2: Стандартный эндпоинт генерации
        {
            "url": "https://ask.chadgpt.ru/api/public/image-create",
            "headers": {"Content-Type": "application/json"},
            "payload": {
                "api_key": CHAD_API_KEY,
                "prompt": prompt,
                "width": 1024,
                "height": 1024
            }
        },
        # Вариант 3: OpenAI-совместимый v1
        {
            "url": "https://ask.chadgpt.ru/v1/images/generations",
            "headers": {
                "Authorization": f"Bearer {CHAD_API_KEY}",
                "Content-Type": "application/json"
            },
            "payload": {
                "prompt": prompt,
                "model": "flux-schnell",
                "n": 1,
                "size": "1024x1024"
            }
        }
    ]

    last_error = "Неизвестная ошибка"

    async with aiohttp.ClientSession() as session:
        for idx, variant in enumerate(variants, start=1):
            try:
                print(f"Попытка запроса #{idx} к {variant['url']}...")
                async with session.post(
                    variant["url"],
                    json=variant["payload"],
                    headers=variant["headers"],
                    timeout=aiohttp.ClientTimeout(total=90)
                ) as response:
                    print(f"Ответ #{idx} (HTTP {response.status})")
                    try:
                        data = await response.json()
                    except Exception:
                        data_text = await response.text()
                        print(f"Не JSON: {data_text[:200]}")
                        last_error = f"HTTP {response.status}: {data_text[:100]}"
                        continue

                    print(f"Тело ответа #{idx}: {data}")

                    if response.status == 200:
                        # 1. Формат Chad API: {"is_success": true, "image_url": "..."}
                        if data.get("is_success") and data.get("image_url"):
                            return data.get("image_url"), None
                        
                        # 2. Формат OpenAI: {"data": [{"url": "..."}]}
                        if "data" in data and isinstance(data["data"], list) and len(data["data"]) > 0:
                            img = data["data"][0].get("url") or data["data"][0].get("b64_json")
                            if img:
                                return img, None
                        
                        # 3. Прямые поля url / response / result
                        for key in ["image_url", "url", "response", "result", "file_url"]:
                            if data.get(key) and isinstance(data[key], str) and data[key].startswith("http"):
                                return data[key], None

                        last_error = data.get("error_message") or data.get("message") or str(data)
                    else:
                        error_detail = data.get("error_message") or data.get("error", {}).get("message") or data.get("detail") or str(data)
                        last_error = f"HTTP {response.status}: {error_detail}"

            except Exception as e:
                print(f"Ошибка в попытке #{idx}: {e}")
                last_error = str(e)

    return None, last_error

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
        await message.answer(f"❌ Не удалось сгенерировать:\n`{error}`", parse_mode="Markdown")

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
