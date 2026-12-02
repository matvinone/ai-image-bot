import os
import io
import asyncio
import logging
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-82deeb8e6257a6f8fcd8234004427ab9a86f4a7a9ef2973a76edd642f6035d32")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Настройки пользователей
user_settings: dict[int, dict] = {}

DEFAULT_SETTINGS = {
    "ratio": "1:1"  # Допустимые значения: "1:1", "16:9", "9:16", "4:3", "3:4"
}

def get_user_config(user_id: int) -> dict:
    if user_id not in user_settings:
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
    return user_settings[user_id]

def build_settings_keyboard(user_id: int) -> InlineKeyboardMarkup:
    cfg = get_user_config(user_id)
    kb = [
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['ratio'] == '1:1' else ''}1:1 (Квадрат)",
                callback_data="set_ratio:1:1"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['ratio'] == '16:9' else ''}16:9 (Широкий)",
                callback_data="set_ratio:16:9"
            ),
        ],
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['ratio'] == '9:16' else ''}9:16 (Вертикальный)",
                callback_data="set_ratio:9:16"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['ratio'] == '4:3' else ''}4:3",
                callback_data="set_ratio:4:3"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['ratio'] == '3:4' else ''}3:4",
                callback_data="set_ratio:3:4"
            ),
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)

async def upload_temp_image(image_bytes: bytes) -> str | None:
    """Загрузка изображения на временный хостинг для создания публичной ссылки."""
    try:
        url = "https://litterbox.catbox.moe/resources/internals/api.php"
        data = aiohttp.FormData()
        data.add_field("reqtype", "fileupload")
        data.add_field("time", "1h")
        data.add_field("fileToUpload", image_bytes, filename="input.jpg", content_type="image/jpeg")

        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=data, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status == 200:
                    res_text = (await resp.text()).strip()
                    if res_text.startswith("http"):
                        return res_text
    except Exception as e:
        logging.error(f"Ошибка загрузки фото: {e}")
    return None

async def generate_nano_banana_pro(prompt: str, ratio: str = "1:1", input_image_url: str | None = None) -> tuple[str | None, str | None]:
    """Вызов Nano Banana Pro через Chad API без лишних параметров во избежание ошибки 422."""
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    # Эндпоинты Nano Banana Pro на ChadGPT
    primary_url = "https://ask.chadgpt.ru/api/v2/public/nano-banana-pro/imagine"
    fallback_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"

    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }

    # Добавляем изображение, если это режим редактирования
    if input_image_url:
        payload["image_url"] = input_image_url

    async with aiohttp.ClientSession() as session:
        content_id = None
        
        # 1. Запуск задачи
        for endpoint in [primary_url, fallback_url]:
            try:
                logging.info(f"Отправка запроса в {endpoint}...")
                async with session.post(endpoint, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    resp_json = await resp.json()
                    if resp.status == 200 and resp_json.get("content_id"):
                        content_id = resp_json.get("content_id")
                        logging.info(f"Задача создана успешно, content_id: {content_id}")
                        break
                    else:
                        logging.warning(f"Ошибка на {endpoint} (HTTP {resp.status}): {resp_json}")
            except Exception as e:
                logging.warning(f"Ошибка вызова {endpoint}: {e}")

        if not content_id:
            return None, "Не удалось создать задачу генерации. Проверьте баланс и ключ API."

        # 2. Ожидание готовности результата
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for attempt in range(1, 40):
            await asyncio.sleep(2.5)
            try:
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
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой рендеринга."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса #{attempt}: {e}")

        return None, "Превышено время ожидания готовности изображения (90 сек)."

@dp.message(Command("start"))
@dp.message(Command("settings"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    cfg = get_user_config(user_id)
    text = (
        "🍌 **Nano Banana Pro (Chad AI)**\n\n"
        "✨ **Возможности:**\n"
        "1. **Генерация с нуля:** просто отправьте текстовый запрос на русском языке.\n"
        "2. **Изменение фото:** отправьте фотографию и в подписи (caption) укажите, что изменить.\n\n"
        f"📐 Текущее соотношение сторон: `{cfg['ratio']}`"
    )
    await message.answer(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("set_ratio:"))
async def ratio_callback_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    cfg = get_user_config(user_id)
    cfg["ratio"] = callback.data.split(":")[1]

    text = (
        "🍌 **Nano Banana Pro (Chad AI)**\n\n"
        "✨ **Возможности:**\n"
        "1. **Генерация с нуля:** просто отправьте текстовый запрос на русском языке.\n"
        "2. **Изменение фото:** отправьте фотографию и в подписи (caption) укажите, что изменить.\n\n"
        f"📐 Текущее соотношение сторон: `{cfg['ratio']}`"
    )
    try:
        await callback.message.edit_text(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer(f"Выбран формат {cfg['ratio']}")

# Обработка отправки фото для изменения
@dp.message(F.photo)
async def photo_modify_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply("⚠️ Пожалуйста, отправьте фото **с подписью**, описывающей, что нужно изменить.")
        return

    user_id = message.from_user.id
    cfg = get_user_config(user_id)
    status_msg = await message.reply("🍌🎨 **Nano Banana Pro** изменяет изображение, подождите...")

    try:
        # Скачиваем фото из Telegram
        photo = message.photo[-1]
        file_info = await bot.get_file(photo.file_id)
        file_buffer = io.BytesIO()
        await bot.download_file(file_info.file_path, destination=file_buffer)
        image_bytes = file_buffer.getvalue()

        # Создаём публичную ссылку
        hosted_url = await upload_temp_image(image_bytes)
        if not hosted_url:
            await message.reply("❌ Не удалось загрузить исходное фото для обработки.")
            return

        result_url, error = await generate_nano_banana_pro(prompt, ratio=cfg["ratio"], input_image_url=hosted_url)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Nano Banana Pro**\n\n📝 _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Ошибка: `{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.reply(f"❌ Непредвиденная ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

# Генерация по обычному текстовому описанию
@dp.message(F.text)
async def text_generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id
    cfg = get_user_config(user_id)
    status_msg = await message.answer("🍌🎨 **Nano Banana Pro** создаёт изображение...")

    try:
        result_url, error = await generate_nano_banana_pro(prompt, ratio=cfg["ratio"])

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Nano Banana Pro**\n\n✨ _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Ошибка генерации: `{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.reply(f"❌ Непредвиденная ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Бот на базе Nano Banana Pro успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
