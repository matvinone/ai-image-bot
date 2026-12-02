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

async def generate_nano_banana_pro(prompt: str) -> tuple[str | None, str | None]:
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    async with aiohttp.ClientSession() as session:
        # 1. Создание задачи генерации на русском языке
        try:
            create_payload = {
                "api_key": CHAD_API_KEY,
                "prompt": prompt
            }
            async with session.post(create_url, json=create_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка создания задачи (HTTP {resp.status}): {err_text[:100]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, "API не вернул идентификатор задачи."
        except Exception as e:
            return None, f"Сетевая ошибка при создании: {e}"

        # 2. Ожидание результата генерации
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for _ in range(30):
            await asyncio.sleep(2)
            try:
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        status_data = await resp.json()
                        status = status_data.get("status")

                        if status == "completed":
                            output = status_data.get("output", [])
                            if output:
                                return output[0], None
                            return None, "Изображение создано, но ссылка отсутствует."
                        
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой рендеринга."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности изображения."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот для генерации изображений Nano Banana Pro.**\n\n"
        "Напишите мне любое описание на русском языке, и я сгенерирую картинку!",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🍌🎨 **Nano Banana Pro** генерирует изображение, подождите...")

    try:
        image_url, error = await generate_nano_banana_pro(prompt)

        if image_url:
            await message.reply_photo(
                photo=image_url,
                caption=f"🍌 **Nano Banana Pro**\n\n✨ _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки фото: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот Nano Banana Pro запущен и готов к работе!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
