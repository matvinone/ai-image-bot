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
    # Список актуальных эндпоинтов Chad API
    endpoints = [
        "https://api.chadgpt.ru/image-create",
        "https://api.chadgpt.ru/dalle",
        "https://api.chadgpt.ru/midjourney"
    ]
    
    headers = {"Content-Type": "application/json"}
    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }

    last_error = ""

    async with aiohttp.ClientSession() as session:
        for url in endpoints:
            try:
                logging.info(f"Пробуем адрес: {url}")
                async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=90)) as resp:
                    logging.info(f"Ответ от {url}: {resp.status}")
                    
                    if resp.status == 200:
                        data = await resp.json()
                        logging.info(f"JSON: {data}")
                        
                        if data.get("is_success") and data.get("image_url"):
                            return data.get("image_url"), None
                        elif data.get("image_url"):
                            return data.get("image_url"), None
                        elif data.get("url"):
                            return data.get("url"), None
                        else:
                            last_error = data.get("error_message") or str(data)
                    else:
                        try:
                            data = await resp.json()
                            last_error = data.get("error_message") or data.get("detail") or f"HTTP {resp.status}"
                        except Exception:
                            text = await resp.text()
                            last_error = f"HTTP {resp.status}: {text[:80]}"
            except Exception as e:
                logging.warning(f"Ошибка запроса к {url}: {e}")
                last_error = str(e)

    return None, last_error

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Привет!**\n\n"
        "Я бот для генерации изображений через ваш аккаунт Chad AI.\n"
        "Напишите любой запрос, и я нарисую картинку!",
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
                caption=f"✨ **Результат по запросу:**\n_{prompt}_",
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
