import os
import asyncio
import logging
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc"
CHAD_API_KEY = "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720"

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    headers_bearer = {
        "Authorization": f"Bearer {CHAD_API_KEY}",
        "Content-Type": "application/json"
    }
    
    headers_json = {
        "Content-Type": "application/json"
    }

    # Варианты официальных эндпоинтов Chad
    configs = [
        # 1. Официальный Chad Image API (Flux-1-schnell)
        {
            "url": "https://ask.chadgpt.ru/api/public/flux-1-schnell/imagine",
            "headers": headers_json,
            "payload": {
                "api_key": CHAD_API_KEY,
                "prompt": prompt
            }
        },
        # 2. OpenAI-совместимый эндпоинт Chad API v1
        {
            "url": "https://ask.chadgpt.ru/api/v1/images/generations",
            "headers": headers_bearer,
            "payload": {
                "prompt": prompt,
                "model": "flux-1-schnell",
                "n": 1,
                "size": "1024x1024"
            }
        }
    ]

    last_error = ""

    async with aiohttp.ClientSession() as session:
        for cfg in configs:
            url = cfg["url"]
            try:
                logging.info(f"Запрос к {url}")
                async with session.post(url, json=cfg["payload"], headers=cfg["headers"], timeout=aiohttp.ClientTimeout(total=120)) as resp:
                    logging.info(f"Статус от {url}: {resp.status}")
                    
                    try:
                        data = await resp.json()
                    except Exception:
                        text = await resp.text()
                        logging.warning(f"Не JSON ответ: {text[:100]}")
                        last_error = f"HTTP {resp.status}: {text[:80]}"
                        continue

                    logging.info(f"Ответ API: {data}")

                    if resp.status == 200:
                        # Извлечение ссылки на изображение из ответа
                        if data.get("image_url"):
                            return data.get("image_url"), None
                        elif data.get("url"):
                            return data.get("url"), None
                        elif data.get("data") and isinstance(data["data"], list) and len(data["data"]) > 0:
                            return data["data"][0].get("url"), None
                        elif data.get("is_success") and data.get("image_url"):
                            return data.get("image_url"), None
                        else:
                            last_error = data.get("error_message") or str(data)
                    else:
                        last_error = data.get("error_message") or data.get("detail") or data.get("message") or f"HTTP {resp.status}"

            except Exception as e:
                logging.warning(f"Ошибка при обращении к {url}: {e}")
                last_error = str(e)

    return None, last_error

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Привет!**\n\n"
        "Я бот для создания изображений через Chad API.\n"
        "Отправьте мне текстовое описание, и я нарисую картинку.",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение через Chad API, пожалуйста, подождите...")

    try:
        image_url, error = await request_image_generation(prompt)

        if image_url:
            await message.reply_photo(
                photo=image_url,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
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
