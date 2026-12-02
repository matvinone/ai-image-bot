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
        # Шаг 1: Создание задачи
        try:
            # Передаются только api_key и prompt — без лишних параметров
            create_payload = {
                "api_key": CHAD_API_KEY,
                "prompt": prompt
            }
            logging.info(f"Создаем задачу генерации для: {prompt}")
            
            async with session.post(create_url, json=create_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                resp_text = await resp.text()
                if resp.status != 200:
                    logging.error(f"Ошибка API (HTTP {resp.status}): {resp_text}")
                    return None, f"Ошибка создания задачи (HTTP {resp.status}): {resp_text[:150]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, f"Не получен ID задачи: {data}"

        except Exception as e:
            return None, f"Ошибка сети при обращении к API: {e}"

        # Шаг 2: Проверка статуса выполнения
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for attempt in range(1, 31):
            await asyncio.sleep(2)
            try:
                logging.info(f"Проверка #{attempt} (content_id={content_id})")
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status == 200:
                        status_data = await resp.json()
                        status = status_data.get("status")

                        if status == "completed":
                            output = status_data.get("output", [])
                            if output and len(output) > 0:
                                return output[0], None
                            return None, "Генерация завершена, но результат отсутствует."
                        
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Генерация завершилась ошибкой."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания генерации."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Привет!**\n\n"
        "Отправьте текстовое описание, и я сгенерирую изображение.",
        parse_mode="Markdown"
    )

@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip() if message.text else ""
    if not prompt or prompt.startswith("/"):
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
        await message.answer(f"❌ Не удалось отправить результат: `{e}`", parse_mode="Markdown")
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
