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
    url = "https://ask.chadgpt.ru/api/v1/images/generations"
    headers = {
        "Authorization": f"Bearer {CHAD_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "prompt": prompt,
        "n": 1,
        "size": "1024x1024"
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                url, 
                json=payload, 
                headers=headers, 
                timeout=aiohttp.ClientTimeout(total=45)
            ) as response:
                try:
                    data = await response.json()
                except Exception:
                    text_resp = await response.text()
                    return None, f"Ошибка {response.status}: {text_resp[:150]}"

                logging.info(f"API Ответ [{response.status}]: {data}")

                if response.status == 200:
                    if "data" in data and isinstance(data["data"], list) and len(data["data"]) > 0:
                        img_url = data["data"][0].get("url") or data["data"][0].get("b64_json")
                        if img_url:
                            return img_url, None

                    img_url = data.get("image_url") or data.get("url")
                    if img_url:
                        return img_url, None

                    return None, f"Не удалось извлечь изображение: {data}"
                else:
                    err = data.get("error", {}).get("message") or data.get("error_message") or data.get("detail") or str(data)
                    return None, f"HTTP {response.status}: {err}"

    except asyncio.TimeoutError:
        return None, "Превышено время ожидания ответа от сервера нейросети."
    except Exception as e:
        return None, f"Ошибка соединения: {e}"

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer("👋 Привет! Напиши текстовый запрос, и я сгенерирую картинку.")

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
        await message.answer(f"❌ Произошла ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот успешно запущен и готов к работе!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
