import os
import io
import base64
import asyncio
import logging
import random
import urllib.parse
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import BufferedInputFile

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def translate_to_en(text: str) -> str:
    """Перевод текста на английский язык."""
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return "".join([part[0] for part in data[0] if part[0]])
    except Exception as e:
        logging.warning(f"Ошибка перевода: {e}")
    return text

async def process_img2img(prompt: str, image_bytes: bytes) -> tuple[bytes | None, str | None]:
    """Передача изображения через Base64 Data-URI напрямую в нейросеть."""
    en_prompt = await translate_to_en(prompt)
    seed = random.randint(1000, 9999999)
    
    # Кодируем изображение в base64
    b64_img = base64.b64encode(image_bytes).decode('utf-8')
    data_uri = f"data:image/jpeg;base64,{b64_img}"
    
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(en_prompt)
    params = {
        "image": data_uri,
        "model": "flux",
        "seed": str(seed),
        "width": "1024",
        "height": "1024",
        "nologo": "true"
    }

    try:
        async with aiohttp.ClientSession() as session:
            # Сначала пробуем POST с data-uri
            async with session.post("https://image.pollinations.ai/prompt/", json={"prompt": en_prompt, "image": data_uri, "model": "flux", "seed": seed, "nologo": True}, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 3000:
                        return data, None

            # Если POST не поддержан, вызываем GET с кодированным URL
            async with session.get(url, params={"model": "flux", "seed": seed, "nologo": "true"}, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 3000:
                        return data, None
                return None, f"Ошибка сервиса генерации (HTTP {resp.status})"
    except asyncio.TimeoutError:
        return None, "Превышено время ожидания ответа нейросети."
    except Exception as e:
        return None, f"Ошибка сети: {e}"

async def generate_text2img(prompt: str) -> tuple[bytes | None, str | None]:
    """Генерация с нуля по тексту."""
    en_prompt = await translate_to_en(prompt)
    seed = random.randint(1000, 9999999)
    encoded = urllib.parse.quote(en_prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?model=flux&seed={seed}&width=1024&height=1024&nologo=true"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 3000:
                        return data, None
                return None, f"Ошибка генерации (HTTP {resp.status})"
    except Exception as e:
        return None, str(e)

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Бот готов к работе!**\n\n"
        "• Отправьте **текст**, чтобы создать изображение с нуля.\n"
        "• Отправьте **фото с подписью**, чтобы изменить его.",
        parse_mode="Markdown"
    )

@dp.message(F.photo)
async def photo_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply("⚠️ Пожалуйста, добавьте подпись к фото с описанием того, что нужно сделать.")
        return

    status_msg = await message.reply("🎨 Обрабатываю ваше фото...")

    try:
        photo = message.photo[-1]
        file_obj = await bot.get_file(photo.file_id)
        
        file_buffer = io.BytesIO()
        await bot.download_file(file_obj.file_path, destination=file_buffer)
        image_bytes = file_buffer.getvalue()

        result_bytes, error = await process_img2img(prompt, image_bytes)

        if result_bytes:
            photo_file = BufferedInputFile(file=result_bytes, filename="result.jpg")
            await message.reply_photo(
                photo=photo_file,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Не удалось обработать: `{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.reply(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

@dp.message(F.text)
async def text_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    status_msg = await message.answer("🎨 Генерирую изображение...")

    try:
        result_bytes, error = await generate_text2img(prompt)

        if result_bytes:
            photo_file = BufferedInputFile(file=result_bytes, filename="result.jpg")
            await message.reply_photo(
                photo=photo_file,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка: `{error}`", parse_mode="Markdown")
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
