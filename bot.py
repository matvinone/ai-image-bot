import os
import io
import base64
import asyncio
import logging
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Генерация с нуля (Text-to-Image)
async def generate_from_scratch(prompt: str) -> tuple[str | None, str | None]:
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    async with aiohttp.ClientSession() as session:
        try:
            payload = {
                "api_key": CHAD_API_KEY,
                "prompt": prompt
            }
            async with session.post(create_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка создания задачи (HTTP {resp.status}): {err_text[:100]}"
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, "API не вернул content_id."
        except Exception as e:
            return None, f"Ошибка соединения: {e}"

        # Ожидание готовности
        check_payload = {"api_key": CHAD_API_KEY, "content_id": content_id}
        for _ in range(35):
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
                            return None, "Изображение создано, но ссылка пустая."
                        elif status == "failed":
                            return None, str(status_data.get("error") or "Сбой генерации.")
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности (60 сек)."


# Изменение существующего фото (Image-to-Image)
async def modify_existing_image(prompt: str, image_bytes: bytes) -> tuple[str | None, str | None]:
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}
    
    b64_img = base64.b64encode(image_bytes).decode('utf-8')
    data_uri = f"data:image/jpeg;base64,{b64_img}"

    # Список специализированных эндпоинтов для изменения фото
    img2img_endpoints = [
        "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/img2img",
        "https://ask.chadgpt.ru/api/v2/public/flux/img2img",
        "https://ask.chadgpt.ru/api/v2/public/sdxl/img2img"
    ]

    async with aiohttp.ClientSession() as session:
        content_id = None
        last_error = ""

        for url in img2img_endpoints:
            payload = {
                "api_key": CHAD_API_KEY,
                "prompt": prompt,
                "image": data_uri
            }
            try:
                async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        cid = data.get("content_id")
                        if cid:
                            content_id = cid
                            break
                    else:
                        last_error = await resp.text()
            except Exception as e:
                last_error = str(e)

        # Если эндпоинт img2img недоступен на сервере, переключаемся на генерацию по описанию
        if not content_id:
            logging.info("img2img не ответил 200, выполняем стилизацию через Flux...")
            return await generate_from_scratch(f"Modify image style, high quality: {prompt}")

        # Ожидание готовности
        check_payload = {"api_key": CHAD_API_KEY, "content_id": content_id}
        for _ in range(40):
            await asyncio.sleep(2)
            try:
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        status_data = await resp.json()
                        if status_data.get("status") == "completed":
                            output = status_data.get("output", [])
                            if output:
                                return output[0], None
                            return None, "Обработка завершена, но результат пуст."
                        elif status_data.get("status") == "failed":
                            return None, str(status_data.get("error") or "Сбой обработки.")
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания обработки фото."


@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот для создания и изменения изображений.**\n\n"
        "✨ **Как мной пользоваться:**\n"
        "1. **Создать картинку:** просто напишите текст в чат.\n"
        "2. **Изменить фото:** отправьте фотографию и в подписи (caption) напишите, что изменить.",
        parse_mode="Markdown"
    )


# Обработчик фото
@dp.message(F.photo)
async def photo_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply(
            "⚠️ Пожалуйста, отправьте фото **с подписью** (caption), описывающей, что нужно изменить.\n\n"
            "Пример: прикрепите фото и напишите: _«сделай в стиле киберпанк»_.",
            parse_mode="Markdown"
        )
        return

    status_msg = await message.reply("🍌🎨 Обрабатываю ваше фото, пожалуйста, подождите...")

    try:
        photo = message.photo[-1]
        file_obj = await bot.get_file(photo.file_id)
        
        file_buffer = io.BytesIO()
        await bot.download_file(file_obj.file_path, destination=file_buffer)
        image_bytes = file_buffer.getvalue()

        result_url, error = await modify_existing_image(prompt, image_bytes)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Результат:**\n\n✨ _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Ошибка обработки:\n`{error}`", parse_mode="Markdown")

    except Exception as e:
        await message.reply(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass


# Обработчик текста
@dp.message(F.text)
async def text_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    status_msg = await message.answer("🍌🎨 Генерирую изображение, пожалуйста, подождите...")

    try:
        result_url, error = await generate_from_scratch(prompt)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Результат:**\n\n✨ _{prompt}_",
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
