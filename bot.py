import os
import asyncio
import logging
import urllib.parse
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def translate_to_en(text: str) -> str:
    """Перевод для лучшего понимания сложных Pro-промптов."""
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    translated = "".join([seg[0] for seg in data[0] if seg[0]])
                    return translated
    except Exception as e:
        logging.warning(f"Ошибка перевода: {e}")
    return text

async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    # Список Pro-моделей по приоритету
    candidate_endpoints = [
        "https://ask.chadgpt.ru/api/v2/public/flux-pro/imagine",
        "https://ask.chadgpt.ru/api/v2/public/midjourney/imagine",
        "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    ]
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    detailed_prompt = await translate_to_en(prompt)
    logging.info(f"Запрос: {prompt} -> Pro-Prompt: {detailed_prompt}")

    async with aiohttp.ClientSession() as session:
        content_id = None
        last_error = ""

        # Шаг 1: Поиск и запуск на доступном Pro-эндпоинте
        for url in candidate_endpoints:
            try:
                logging.info(f"Пробуем запуск на: {url}")
                payload = {
                    "api_key": CHAD_API_KEY,
                    "prompt": detailed_prompt
                }
                async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        cid = data.get("content_id")
                        if cid:
                            content_id = cid
                            logging.info(f"Успешный старт на {url}, content_id: {content_id}")
                            break
                    elif resp.status == 404:
                        continue
                    else:
                        err_text = await resp.text()
                        last_error = f"HTTP {resp.status}: {err_text[:100]}"
            except Exception as e:
                last_error = str(e)

        if not content_id:
            return None, last_error or "Не удалось запустить задачу генерации."

        # Шаг 2: Ожидание готовности
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for attempt in range(1, 40):
            await asyncio.sleep(2)
            try:
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status == 200:
                        status_data = await resp.json()
                        status = status_data.get("status")

                        if status == "completed":
                            output = status_data.get("output", [])
                            if output and len(output) > 0:
                                return output[0], None
                            return None, "Генерация завершена, но нет ссылки на файл."
                        
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Ошибка рендеринга."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности (80 сек)."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот на движке Nano Banana Pro.**\n\n"
        "Отправьте мне любое текстовое описание, и я сгенерирую детализированное изображение!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🍌🎨 **Nano Banana Pro** генерирует изображение в высоком качестве, подождите...")

    try:
        image_url, error = await request_image_generation(prompt)

        if image_url:
            await message.reply_photo(
                photo=image_url,
                caption=f"🍌 **Nano Banana Pro**\n\n✨ _{prompt}_",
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
    logging.info("Бот Nano Banana Pro запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
