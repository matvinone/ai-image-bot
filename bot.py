import os
import asyncio
import logging
import urllib.parse
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-82deeb8e6257a6f8fcd8234004427ab9a86f4a7a9ef2973a76edd642f6035d32")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Настройки стилей
STYLE_NAMES = {
    "none": "Без стиля (Обычный)",
    "anime": "Аниме",
    "realism": "Фотореализм",
    "cyberpunk": "Киберпанк",
    "digital": "Цифровой арт",
    "cinematic": "Кинематографичный"
}

STYLE_PROMPTS = {
    "none": "",
    "anime": ", anime style, studio ghibli, highly detailed, vibrant colors",
    "realism": ", hyperrealistic, 8k resolution, professional photography, realistic lighting",
    "cyberpunk": ", cyberpunk style, neon lights, futuristic, detailed cityscape",
    "digital": ", digital art, trending on artstation, masterpiece, detailed illustration",
    "cinematic": ", cinematic lighting, dramatic atmosphere, film still, 35mm photograph"
}

DEFAULT_SETTINGS = {
    "style": "none"
}

user_settings = {}

def get_user_config(user_id: int) -> dict:
    if user_id not in user_settings:
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
    return user_settings[user_id]

def build_settings_keyboard(user_id: int) -> InlineKeyboardMarkup:
    cfg = get_user_config(user_id)
    current_style = cfg["style"]

    buttons = []
    style_keys = list(STYLE_NAMES.keys())

    for i in range(0, len(style_keys), 2):
        row = []
        for key in style_keys[i:i+2]:
            label = ("✅ " if current_style == key else "") + STYLE_NAMES[key]
            row.append(InlineKeyboardButton(text=label, callback_data=f"set_style:{key}"))
        buttons.append(row)

    buttons.append([InlineKeyboardButton(text="🔄 Сбросить стиль", callback_data="reset_settings")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

async def translate_to_en(text: str) -> str:
    """Точный перевод на английский язык для идеального следования деталям."""
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    translated = "".join([seg[0] for seg in data[0] if seg[0]])
                    if translated.strip():
                        return translated.strip()
    except Exception as e:
        logging.warning(f"Ошибка перевода: {e}")
    return text

async def process_chad_generation(prompt: str, user_id: int, image_url: str | None = None) -> tuple[str | None, str | None]:
    cfg = get_user_config(user_id)
    en_prompt = await translate_to_en(prompt)
    
    # Добавляем стиль
    full_prompt = en_prompt + STYLE_PROMPTS.get(cfg["style"], "")
    logging.info(f"Запрос от user {user_id}: '{prompt}' -> '{full_prompt}'")

    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": full_prompt,
        "aspect_ratio": "1:1",
        "img_count": 1
    }

    if image_url:
        payload["image_url"] = image_url

    async with aiohttp.ClientSession() as session:
        # Шаг 1. Создание задачи
        try:
            async with session.post(create_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=25)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка создания задачи ({resp.status}): {err_text[:120]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, f"Ответ без content_id: {data}"
        except Exception as e:
            return None, f"Ошибка соединения: {e}"

        # Шаг 2. Опрос готовности
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for attempt in range(1, 35):
            await asyncio.sleep(2)
            try:
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        status_data = await resp.json()
                        status = status_data.get("status")

                        if status == "completed":
                            output = status_data.get("output", [])
                            if output and len(output) > 0:
                                return output[0], None
                            return None, "Изображение готово, но ссылка отсутствует."
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой генерации."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания генерации (70 сек)."

@dp.message(Command("start"))
@dp.message(Command("settings"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    text = (
        "🍌 **Бот Nano Banana Pro готов к работе!**\n\n"
        f"• **Текущий стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "✨ **Возможности:**\n"
        "1. **Создание:** отправьте текст (например: `собака лабрадор ловит снежинки`).\n"
        "2. **Изменение фото:** отправьте фотографию с подписью к ней.\n\n"
        "👇 _Вы можете выбрать стиль генерации кнопками:_"
    )
    await message.answer(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("set_style:") | (F.data == "reset_settings"))
async def callback_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    cfg = get_user_config(user_id)
    data = callback.data

    if data.startswith("set_style:"):
        cfg["style"] = data.split(":")[1]
    elif data == "reset_settings":
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
        cfg = user_settings[user_id]

    text = (
        "🍌 **Бот Nano Banana Pro готов к работе!**\n\n"
        f"• **Текущий стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "✨ **Возможности:**\n"
        "1. **Создание:** отправьте текст (например: `собака лабрадор ловит снежинки`).\n"
        "2. **Изменение фото:** отправьте фотографию с подписью к ней.\n\n"
        "👇 _Вы можете выбрать стиль генерации кнопками:_"
    )

    try:
        await callback.message.edit_text(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("Стиль изменен!")

@dp.message(F.photo)
async def photo_modify_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply(
            "⚠️ Пожалуйста, добавьте к фото **подпись с заданием**.\n\n"
            "Пример: прикрепите фото и напишите: _«убери фон»_ или _«сделай в стиле киберпанк»_.",
            parse_mode="Markdown"
        )
        return

    user_id = message.from_user.id
    status_msg = await message.reply("🎨 Обрабатываю ваше фото, пожалуйста, подождите...")

    try:
        photo = message.photo[-1]
        file_info = await bot.get_file(photo.file_id)
        telegram_file_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_info.file_path}"

        result_url, error = await process_chad_generation(prompt, user_id, image_url=telegram_file_url)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"✨ **Результат:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Не удалось обработать фото:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.reply(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

@dp.message(F.text)
async def text_generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id
    status_msg = await message.answer("🎨 Генерирую изображение, пожалуйста, подождите...")

    try:
        result_url, error = await process_chad_generation(prompt, user_id)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"✨ **Результат:**\n_{prompt}_",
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
    logging.info("Бот Nano Banana Pro успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
