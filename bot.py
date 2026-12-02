import os
import io
import asyncio
import logging
import random
import urllib.parse
import aiohttp
from PIL import Image
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import BufferedInputFile

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

async def translate_to_en(text: str) -> str:
    """Перевод запроса на английский язык."""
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

async def upload_image_to_temp_host(image_bytes: bytes) -> str | None:
    """Загружает исходное фото во временное хранилище для передачи в нейросеть."""
    try:
        url = "https://litterbox.catbox.moe/resources/internals/api.php"
        data = aiohttp.FormData()
        data.add_field("reqtype", "fileupload")
        data.add_field("time", "1h")  # Хранить 1 час
        data.add_field("fileToUpload", image_bytes, filename="photo.jpg", content_type="image/jpeg")

        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=data, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status == 200:
                    result_url = await resp.text()
                    if result_url.startswith("http"):
                        return result_url.strip()
    except Exception as e:
        logging.error(f"Ошибка загрузки на хостинг: {e}")
    return None

async def generate_image(prompt: str, image_url: str | None = None) -> tuple[bytes | None, str | None]:
    """Генерация или модификация фото."""
    en_prompt = await translate_to_en(prompt)
    seed = random.randint(1, 99999999)
    encoded_prompt = urllib.parse.quote(en_prompt)

    # Если есть исходное фото — используем img2img режим
    if image_url:
        encoded_img_url = urllib.parse.quote(image_url)
        url = (
            f"https://image.pollinations.ai/prompt/{encoded_prompt}"
            f"?model=flux&image={encoded_img_url}&seed={seed}&nologo=true"
        )
    else:
        url = (
            f"https://image.pollinations.ai/prompt/{encoded_prompt}"
            f"?model=flux&width=1024&height=1024&seed={seed}&nologo=true"
        )

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "image/*"
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=90)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 3000:
                        return data, None
                    return None, "Получен поврежденный файл изображения."
                return None, f"Ошибка сервера нейросети (HTTP {resp.status})"
    except asyncio.TimeoutError:
        return None, "Превышено время ожидания ответа от нейросети."
    except Exception as e:
        return None, f"Ошибка соединения: {e}"

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Бот для обработки и генерации фото**\n\n"
        "• **Создать с нуля:** просто отправьте текст описания.\n"
        "• **Изменить фото:** отправьте фото с текстом того, что нужно добавить или изменить в подписи к фото.",
        parse_mode="Markdown"
    )

@dp.message(F.photo)
async def photo_modify_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply(
            "⚠️ Пожалуйста, отправьте фото **с описанием в подписи**, что именно добавить или изменить.",
            parse_mode="Markdown"
        )
        return

    status_msg = await message.reply("⏳ Анализирую фото и вношу изменения...")

    try:
        # Скачиваем фото из Telegram
        photo = message.photo[-1]
        file_obj = await bot.get_file(photo.file_id)
        
        file_buffer = io.BytesIO()
        await bot.download_file(file_obj.file_path, destination=file_buffer)
        image_bytes = file_buffer.getvalue()

        # Загружаем для передачи в нейросеть
        hosted_url = await upload_image_to_temp_host(image_bytes)
        
        # Запускаем модификацию исходного фото
        image_data, error = await generate_image(prompt, image_url=hosted_url)

        if image_data:
            out_file = BufferedInputFile(file=image_data, filename="modified.jpg")
            await message.reply_photo(
                photo=out_file,
                caption=f"✨ **Результат редактирования:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Не удалось изменить: `{error}`", parse_mode="Markdown")
    except Exception as e:
        logging.error(f"Ошибка: {e}")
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
        image_data, error = await generate_image(prompt)
        if image_data:
            out_file = BufferedInputFile(file=image_data, filename="result.jpg")
            await message.reply_photo(
                photo=out_file,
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
