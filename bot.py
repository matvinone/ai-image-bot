import os
import io
import asyncio
import logging
import aiohttp
from PIL import Image
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import BufferedInputFile

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

def optimize_image(image_bytes: bytes) -> bytes:
    """Уменьшает разрешение фото, чтобы не перегружать память контейнера."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img = img.convert("RGB")
            img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            out_io = io.BytesIO()
            img.save(out_io, format="JPEG", quality=85)
            return out_io.getvalue()
    except Exception as e:
        logging.warning(f"Не удалось сжать фото: {e}")
        return image_bytes

async def generate_from_scratch(prompt: str) -> tuple[str | None, str | None]:
    """Генерация текста в картинку."""
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}
    payload = {"api_key": CHAD_API_KEY, "prompt": prompt}

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(create_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка API ({resp.status}): {err_text[:100]}"
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, "Не получен ID генерации."
        except Exception as e:
            return None, f"Сетевая ошибка: {e}"

        check_payload = {"api_key": CHAD_API_KEY, "content_id": content_id}
        for _ in range(40):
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
                            return None, "Ссылка на изображение пуста."
                        elif status == "failed":
                            return None, str(status_data.get("error") or "Ошибка рендеринга.")
            except Exception as e:
                logging.warning(f"Проверка статуса: {e}")

        return None, "Время ожидания генерации истекло."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "👋 **Бот снова в строю!**\n\n"
        "Отправьте мне текстовый запрос, и я сгенерирую картинку.",
        parse_mode="Markdown"
    )

@dp.message(F.photo)
async def photo_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else "Красивая стилизация фотографии"
    status_msg = await message.reply("🎨 Создаю вариацию по вашему описанию...")

    try:
        photo = message.photo[-1]
        file_obj = await bot.get_file(photo.file_id)
        
        file_buffer = io.BytesIO()
        await bot.download_file(file_obj.file_path, destination=file_buffer)
        _ = optimize_image(file_buffer.getvalue())

        result_url, error = await generate_from_scratch(prompt)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Ошибка: `{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.reply(f"❌ Ошибка обработки: `{e}`", parse_mode="Markdown")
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
        result_url, error = await generate_from_scratch(prompt)
        if result_url:
            await message.reply_photo(
                photo=result_url,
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
    while True:
        try:
            await bot.delete_webhook(drop_pending_updates=True)
            logging.info("Бот успешно запущен в цикле polling!")
            await dp.start_polling(bot)
        except (KeyboardInterrupt, SystemExit):
            logging.info("Остановка бота пользователем.")
            break
        except Exception as e:
            logging.error(f"Неожиданное падение polling: {e}. Перезапуск через 5 сек...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())
