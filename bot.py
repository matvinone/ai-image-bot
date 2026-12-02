import os
import io
import asyncio
import logging
import random
import time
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
    """Перевод промпта на английский для точной обработки нейросетью."""
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return "".join([segment[0] for segment in data[0] if segment[0]])
    except Exception as e:
        logging.warning(f"Ошибка перевода: {e}")
    return text

async def upload_temp_image(image_bytes: bytes) -> str | None:
    """Загрузка изображения на временный публичный хостинг для передачи в AI-пайплайн."""
    try:
        data = aiohttp.FormData()
        data.add_field('file', image_bytes, filename='input.jpg', content_type='image/jpeg')
        async with aiohttp.ClientSession() as session:
            async with session.post("https://tmpfiles.org/api/v1/upload", data=data, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status == 200:
                    res = await resp.json()
                    raw_url = res.get("data", {}).get("url")
                    if raw_url:
                        return raw_url.replace("tmpfiles.org/", "tmpfiles.org/dl/")
    except Exception as e:
        logging.warning(f"Ошибка tmpfiles: {e}")

    # Резервный хостинг Catbox
    try:
        data = aiohttp.FormData()
        data.add_field('reqtype', 'fileupload')
        data.add_field('fileToUpload', image_bytes, filename='input.jpg', content_type='image/jpeg')
        async with aiohttp.ClientSession() as session:
            async with session.post("https://catbox.moe/user/api.php", data=data, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status == 200:
                    url = await resp.text()
                    if url.startswith("http"):
                        return url.strip()
    except Exception as e:
        logging.warning(f"Ошибка catbox: {e}")
        
    return None

async def process_image_to_image(prompt: str, image_bytes: bytes) -> tuple[bytes | None, str | None]:
    """Редактирование существующего фото с сохранением контекста."""
    img_url = await upload_temp_image(image_bytes)
    if not img_url:
        return None, "Не удалось загрузить исходное фото для обработки."

    en_prompt = await translate_to_en(prompt)
    seed = random.randint(100000, 999999999)
    encoded_prompt = urllib.parse.quote(en_prompt)
    encoded_img = urllib.parse.quote(img_url)

    # Параметры Image-to-Image с передачей исходника
    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?image={encoded_img}&model=flux-realism&seed={seed}&width=1024&height=1024&nologo=true"
    )

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Cache-Control": "no-cache"
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 3000:
                        return data, None
                return None, f"Ошибка сервиса генерации (HTTP {resp.status})"
    except asyncio.TimeoutError:
        return None, "Таймаут обработки изображения. Попробуйте еще раз."
    except Exception as e:
        return None, f"Ошибка сети: {e}"

async def generate_text_to_image(prompt: str) -> tuple[bytes | None, str | None]:
    """Генерация с нуля по тексту."""
    en_prompt = await translate_to_en(prompt)
    seed = random.randint(100000, 999999999)
    encoded_prompt = urllib.parse.quote(en_prompt)

    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?model=flux&seed={seed}&width=1024&height=1024&nologo=true"
    )

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Cache-Control": "no-cache"
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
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
        "• **Создать картинку:** отправьте текст описания.\n"
        "• **Изменить фото:** прикрепите фото и напишите в подписи, что изменить или добавить.",
        parse_mode="Markdown"
    )

@dp.message(F.photo)
async def photo_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply("⚠️ Напишите в подписи к фото, что именно нужно изменить или добавить.")
        return

    status_msg = await message.reply("🎨 Изменяю ваше фото, подождите...")

    try:
        photo = message.photo[-1]
        file_obj = await bot.get_file(photo.file_id)
        
        file_buffer = io.BytesIO()
        await bot.download_file(file_obj.file_path, destination=file_buffer)
        input_bytes = file_buffer.getvalue()

        result_bytes, error = await process_image_to_image(prompt, input_bytes)

        if result_bytes:
            photo_file = BufferedInputFile(file=result_bytes, filename="modified.jpg")
            await message.reply_photo(
                photo=photo_file,
                caption=f"✨ **Результат обработки:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Ошибка: `{error}`", parse_mode="Markdown")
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
        result_bytes, error = await generate_text_to_image(prompt)

        if result_bytes:
            photo_file = BufferedInputFile(file=result_bytes, filename="created.jpg")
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
    logging.info("Бот запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
