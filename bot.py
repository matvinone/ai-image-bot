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

async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    # 1. Попытка через официальный OpenAI-совместимый эндпоинт Chad API (Flux/DALL-E)
    url_v1 = "https://api.chadgpt.ru/v1/images/generations"
    headers_v1 = {
        "Authorization": f"Bearer {CHAD_API_KEY}",
        "Content-Type": "application/json"
    }
    payload_v1 = {
        "prompt": prompt,
        "n": 1,
        "size": "1024x1024"
    }

    # 2. Попытка через классический эндпоинт Chad API
    url_classic = "https://api.chadgpt.ru/api/image-create"
    headers_classic = {"Content-Type": "application/json"}
    payload_classic = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }

    async with aiohttp.ClientSession() as session:
        # Пробуем v1 эндпоинт
        try:
            async with session.post(
                url_v1, 
                json=payload_v1, 
                headers=headers_v1, 
                timeout=aiohttp.ClientTimeout(total=90)
            ) as resp:
                text = await resp.text()
                if "application/json" in resp.headers.get("Content-Type", ""):
                    data = await resp.json()
                    logging.info(f"V1 Response [{resp.status}]: {data}")
                    if resp.status == 200 and "data" in data and len(data["data"]) > 0:
                        img_url = data["data"][0].get("url") or data["data"][0].get("b64_json")
                        if img_url:
                            return img_url, None
                    if resp.status != 200:
                        err = data.get("error", {}).get("message") or data.get("message")
                        if err:
                            return None, f"Ошибка API: {err}"
        except Exception as e:
            logging.warning(f"V1 error: {e}")

        # Пробуем классический эндпоинт
        try:
            async with session.post(
                url_classic, 
                json=payload_classic, 
                headers=headers_classic, 
                timeout=aiohttp.ClientTimeout(total=90)
            ) as resp:
                if "application/json" in resp.headers.get("Content-Type", ""):
                    data = await resp.json()
                    logging.info(f"Classic Response [{resp.status}]: {data}")
                    if resp.status == 200 and data.get("is_success"):
                        img_url = data.get("image_url") or data.get("url")
                        if img_url:
                            return img_url, None
                    err = data.get("error_message") or data.get("message") or str(data)
                    return None, f"Ошибка: {err}"
                else:
                    raw_text = await resp.text()
                    return None, f"Неожиданный ответ сервера: {raw_text[:120]}"
        except Exception as e:
            return None, f"Ошибка подключения: {e}"

    return None, "Не удалось получить ответ от сервиса генерации."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer("👋 Привет! Напиши мне, какую картинку ты хочешь получить.")

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение, это займет несколько секунд...")

    try:
        image_url, error = await request_image_generation(prompt)

        if image_url:
            await message.reply_photo(
                photo=image_url,
                caption=f"✨ **Результат по запросу:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Не удалось сгенерировать:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
