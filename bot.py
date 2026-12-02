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
    """Перевод запроса на английский язык для идеальной передачи деталей в Pro-модель."""
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    translated = "".join([segment[0] for segment in data[0] if segment[0]])
                    return translated
    except Exception as e:
        logging.warning(f"Ошибка автоперевода: {e}")
    return text

async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    # Эндпоинты для флагманской Pro-модели (Flux 1 Dev / Pro)
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-dev/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    # Улучшаем понимание деталей моделью
    detailed_prompt = await translate_to_en(prompt)
    logging.info(f"Оригинал: {prompt} | Перевод для Pro-модели: {detailed_prompt}")

    async with aiohttp.ClientSession() as session:
        # Шаг 1: Создание задачи в Pro-модели
        try:
            create_payload = {
                "api_key": CHAD_API_KEY,
                "prompt": detailed_prompt
            }
            async with session.post(create_url, json=create_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка создания задачи (HTTP {resp.status}): {err_text[:120]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, f"Не получен ID задачи: {data}"

        except Exception as e:
            return None, f"Ошибка при подключении к API: {e}"

        # Шаг 2: Ожидание готовности (Pro-генерация обычно занимает 8–18 секунд)
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for attempt in range(1, 45):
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
                            return None, "Генерация завершена, но список файлов пуст."
                        
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой при рендеринге."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности изображения."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот для генерации изображений на движке Nano Banana Pro (Flux Dev).**\n\n"
        "Отправьте мне любое подробное описание на русском языке, и я сгенерирую арт с максимальной детализацией!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🍌🎨 **Nano Banana Pro** создаёт изображение в высоком качестве, пожалуйста, подождите...")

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
    logging.info("Бот на базе Nano Banana Pro успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
