import os
import asyncio
import logging
import aiohttp
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logging.basicConfig(level=logging.INFO)

# Ваши ключи
TELEGRAM_BOT_TOKEN = "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc"
CHAD_API_KEY = "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720"

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Функция запроса к официальному API Chad
async def request_image_generation(prompt: str) -> tuple[str | None, str | None]:
    url = "https://ask.chadgpt.ru/api/public/midjourney/create"
    headers = {"Content-Type": "application/json"}
    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=180)) as resp:
                logging.info(f"Chad API статус: {resp.status}")
                
                try:
                    data = await resp.json()
                except Exception:
                    raw_text = await resp.text()
                    return None, f"Ошибка ответа (HTTP {resp.status}): {raw_text[:120]}"

                logging.info(f"Chad API ответ: {data}")

                if resp.status == 200:
                    if data.get("is_success") and data.get("image_url"):
                        return data.get("image_url"), None
                    
                    err = data.get("error_message") or data.get("message") or str(data)
                    return None, f"Ошибка API: {err}"
                else:
                    err = data.get("error_message") or data.get("detail") or str(data)
                    return None, f"HTTP {resp.status}: {err}"

    except asyncio.TimeoutError:
        return None, "Превышено время ожидания ответа от нейросети (таймаут)."
    except Exception as e:
        return None, f"Сетевая ошибка: {e}"

# Команда /start
@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 Привет! Я бот для генерации изображений на базе нейросети Chad.\n\n"
        "Напиши мне, что ты хочешь увидеть (например: `кот космонавт на луне, реализм 4k`), и я нарисую картинку!"
    )

# Обработка любого текстового описания
@dp.message()
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt:
        return

    status_msg = await message.answer("🎨 Генерирую изображение, это займет около 15–30 секунд...")

    try:
        image_url, error = await request_image_generation(prompt)

        if image_url:
            await message.reply_photo(
                photo=image_url,
                caption=f"✨ **Результат по запросу:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Не удалось сгенерировать изображение.\nПричина: `{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот запущен и ожидает сообщений!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
