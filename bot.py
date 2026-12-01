import os
import asyncio
import logging
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def call_chad_endpoint(session: aiohttp.ClientSession, url: str, payload: dict) -> tuple[str | None, str | None]:
    try:
        headers = {"Content-Type": "application/json"}
        async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=90)) as response:
            content_type = response.headers.get("Content-Type", "")
            if "application/json" not in content_type:
                text_preview = await response.text()
                return None, f"HTML response from {url}: {text_preview[:80]}"
            
            data = await response.json()
            logging.info(f"Response from {url} [{response.status}]: {data}")

            if response.status == 200:
                if data.get("is_success") is True or data.get("status") == "success":
                    img_url = data.get("image_url") or data.get("url") or data.get("results")
                    if isinstance(img_url, list) and len(img_url) > 0:
                        img_url = img_url[0]
                    if img_url:
                        return str(img_url), None
                
                err = data.get("error_message") or data.get("message") or data.get("detail") or str(data)
                return None, err
            else:
                err = data.get("error_message") or data.get("detail") or str(data)
                return None, f"HTTP {response.status}: {err}"
    except Exception as e:
        return None, str(e)

async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    endpoints = [
        ("https://ask.chadgpt.ru/api/public/image-create", {"api_key": CHAD_API_KEY, "prompt": prompt}),
        ("https://ask.chadgpt.ru/api/public/flux-schnell/generate", {"api_key": CHAD_API_KEY, "prompt": prompt}),
        ("https://ask.chadgpt.ru/api/public/dalle-3", {"api_key": CHAD_API_KEY, "prompt": prompt}),
    ]

    last_error = "Не удалось выполнить запрос"
    async with aiohttp.ClientSession() as session:
        for url, payload in endpoints:
            img_url, err = await call_chad_endpoint(session, url, payload)
            if img_url:
                return img_url, None
            last_error = err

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

    try:
        image_url, error = await request_image_generation(prompt)

        if image_url:
            await message.reply_photo(
                photo=image_url,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Не удалось сгенерировать:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот запущен и готов к работе!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
