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

async def generate_from_scratch(prompt: str) -> tuple[str | None, str | None]:
    """Генерация с нуля (текст -> картинка)."""
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(create_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка API (HTTP {resp.status}): {err_text[:100]}"
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, "Не получен ID задачи генерации."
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
                            return None, "Картинка создана, но ссылка пустая."
                        elif status == "failed":
                            return None, str(status_data.get("error") or "Ошибка рендеринга.")
            except Exception as e:
                logging.warning(f"Ошибка проверки: {e}")

        return None, "Превышено время ожидания генерации."


async def modify_existing_image(prompt: str, image_bytes: bytes) -> tuple[str | None, str | None]:
    """Редактирование/стилизация присланного фото через передачу данных изображения."""
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    # Кодируем картинку в base64 data-uri
    base64_img = base64.b64encode(image_bytes).decode("utf-8")
    data_uri = f"data:image/jpeg;base64,{base64_img}"

    # Пробуем эндпоинты модификации изображений
    endpoints = [
        "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine",
        "https://ask.chadgpt.ru/api/v2/public/midjourney/imagine"
    ]

    async with aiohttp.ClientSession() as session:
        content_id = None
        last_error = ""

        for url in endpoints:
            payload = {
                "api_key": CHAD_API_KEY,
                "prompt": prompt,
                "image": data_uri,
                "image_url": data_uri,
                "init_image": data_uri
            }
            try:
                logging.info(f"Отправка фото на обработку в {url}...")
                async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=25)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        cid = data.get("content_id")
                        if cid:
                            content_id = cid
                            break
                    else:
                        last_error = f"HTTP {resp.status}"
            except Exception as e:
                last_error = str(e)

        if not content_id:
            return None, f"Не удалось передать фото в нейросеть: {last_error}"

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

        return None, "Время ожидания обработки фото истекло."


@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот для генерации и изменения картинок.**\n\n"
        "✨ **Как мной пользоваться:**\n"
        "1. **Создать картинку:** просто напишите текст (например: *«рыжий кот в космосе»*).\n"
        "2. **Изменить ваше фото:** отправьте фотографию и **в подписи к ней** напишите, что изменить (например: *«сделай в стиле аниме»* или *«добавь снег и новогоднюю шапку»*).",
        parse_mode="Markdown"
    )


# Обработчик входящих фото (редактирование)
@dp.message(F.photo)
async def photo_modify_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply(
            "⚠️ Пожалуйста, пришлите фото **с описанием в подписи (caption)**, как именно его изменить.\n\n"
            "Пример: прикрепите фото и напишите под ним: _«сделай в стиле киберпанк»_.",
            parse_mode="Markdown"
        )
        return

    status_msg = await message.reply("🍌🎨 Скачиваю и обрабатываю ваше фото, подождите...")

    try:
        # Скачиваем файл напрямую в память
        photo = message.photo[-1]
        file_obj = await bot.get_file(photo.file_id)
        
        file_buffer = io.BytesIO()
        await bot.download_file(file_obj.file_path, destination=file_buffer)
        image_bytes = file_buffer.getvalue()

        logging.info(f"Фото успешно скачано ({len(image_bytes)} байт), отправляем в API...")
        result_url, error = await modify_existing_image(prompt, image_bytes)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Результат изменения фото:**\n\n✨ _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Не удалось изменить фото:\n`{error}`", parse_mode="Markdown")

    except Exception as e:
        logging.error(f"Исключение при обработке фото: {e}")
        await message.reply(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass


# Обработчик обычного текста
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
