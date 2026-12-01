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
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    async with aiohttp.ClientSession() as session:
        # Шаг 1. Создаем задачу на генерацию
        try:
            create_payload = {
                "api_key": CHAD_API_KEY,
                "prompt": prompt,
                "aspect_ratio": "1:1",
                "img_count": 1
            }
            async with session.post(create_url, json=create_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка запуска генерации ({resp.status}): {err_text[:100]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, f"Не получен content_id: {data}"

        except Exception as e:
            return None, f"Ошибка при создании задачи: {e}"

        # Шаг 2. Ожидаем завершения генерации (опрос каждые 2 секунды, до 60 секунд)
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for _ in range(30):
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
                            return None, "Статус completed, но список изображений пуст."
                        
                        elif status == "failed":
                            err = status_data.get("error") or status_data.get("message") or "Генерация завершилась с ошибкой"
                            return None, str(err)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности изображения."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Привет!**\n\n"
        "Я бот для генерации изображений нейросетью **FLUX** через Chad API.\n\n"
        "Напишите текстовый запрос (например: `рыжий кот в очках читает книгу`), и я создам картинку!",
        parse_mode="Markdown"
    )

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
            await message.answer(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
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
