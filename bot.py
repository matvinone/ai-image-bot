import os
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

# Настройки для пользователей
user_settings: dict[int, dict] = {}

DEFAULT_SETTINGS = {
    "style": "none"  # none, realistic, cinematic, anime, 3d, digital
}

STYLE_NAMES = {
    "none": "Без стиля",
    "realistic": "📷 Фотореализм",
    "cinematic": "🎬 Кинокадр",
    "anime": "🌸 Аниме",
    "3d": "🧊 3D Render",
    "digital": "🖌️ Digital Art"
}

STYLE_PROMPTS = {
    "none": "",
    "realistic": ", фотореализм, гипердетализация, студийный свет, 8k",
    "cinematic": ", кинематографичное освещение, глубина резкости, кинокадр",
    "anime": ", аниме стиль, студия ghibli, сочные цвета, высокая детализация",
    "3d": ", 3d рендер, unreal engine 5, объемный свет, детализированная текстура",
    "digital": ", цифровой рисунок, концепт арт, шедевр, плавные тени"
}

def get_user_config(user_id: int) -> dict:
    if user_id not in user_settings:
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
    return user_settings[user_id]

def build_settings_keyboard(user_id: int) -> InlineKeyboardMarkup:
    cfg = get_user_config(user_id)
    kb = [
        [InlineKeyboardButton(text="🎭 Выберите стиль генерации:", callback_data="none")],
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['style'] == 'none' else ''}Обычный",
                callback_data="set_style:none"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['style'] == 'realistic' else ''}Фото",
                callback_data="set_style:realistic"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['style'] == 'cinematic' else ''}Кино",
                callback_data="set_style:cinematic"
            ),
        ],
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['style'] == 'anime' else ''}Аниме",
                callback_data="set_style:anime"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['style'] == '3d' else ''}3D",
                callback_data="set_style:3d"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['style'] == 'digital' else ''}Digital Art",
                callback_data="set_style:digital"
            ),
        ],
        [
            InlineKeyboardButton(text="🔄 Сбросить стиль", callback_data="reset_settings")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)

async def process_chad_generation(prompt: str, user_id: int, image_url: str | None = None) -> tuple[str | None, str | None]:
    """Создание задачи генерации или изменения фото через Chad API."""
    cfg = get_user_config(user_id)
    full_prompt = prompt + STYLE_PROMPTS.get(cfg["style"], "")

    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": full_prompt
    }
    if image_url:
        payload["image_url"] = image_url

    async with aiohttp.ClientSession() as session:
        try:
            logging.info(f"Создание задачи в Chad API: {full_prompt}")
            async with session.post(create_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=25)) as resp:
                data = await resp.json()
                if resp.status != 200 or not data.get("content_id"):
                    err = data.get("error_message") or data.get("message") or f"HTTP {resp.status}"
                    return None, f"Ошибка создания задачи: {err}"
                content_id = data["content_id"]
        except Exception as e:
            return None, f"Ошибка подключения к сервису: {e}"

        # Ожидание готовности
        check_payload = {"api_key": CHAD_API_KEY, "content_id": content_id}

        for _ in range(30):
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
                            return None, "Изображение создано, но ссылка отсутствует."
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой генерации."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности."

@dp.message(Command("start"))
@dp.message(Command("settings"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    text = (
        "🍌 **Панель генерации Nano Banana Pro (Chad AI)**\n\n"
        f"• **Текущий стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "✨ **Как пользоваться:**\n"
        "1. **Создание:** просто напишите текст того, что хотите нарисовать.\n"
        "2. **Изменение фото:** отправьте фото с описанием того, что нужно изменить (в подписи к фото).\n\n"
        "👇 _Нажмите на кнопки ниже, чтобы переключить стиль:_"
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
        "🍌 **Панель генерации Nano Banana Pro (Chad AI)**\n\n"
        f"• **Текущий стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "✨ **Как пользоваться:**\n"
        "1. **Создание:** просто напишите текст того, что хотите нарисовать.\n"
        "2. **Изменение фото:** отправьте фото с описанием того, что нужно изменить (в подписи к фото).\n\n"
        "👇 _Нажмите на кнопки ниже, чтобы переключить стиль:_"
    )

    try:
        await callback.message.edit_text(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("Стиль обновлен!")

@dp.callback_query(F.data == "none")
async def none_callback(callback: CallbackQuery):
    await callback.answer()

# Обработчик отправки фото (редактирование и стилизация)
@dp.message(F.photo)
async def photo_modify_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply(
            "⚠️ Пожалуйста, добавьте к фото **подпись с описанием изменений**.\n\n"
            "Пример: отправьте картинку и напишите в подписи: _«перерисуй в стиле киберпанк»_."
        )
        return

    user_id = message.from_user.id
    status_msg = await message.reply("🍌🎨 **Nano Banana Pro** обрабатывает фото, подождите...")

    try:
        photo = message.photo[-1]
        file_info = await bot.get_file(photo.file_id)
        telegram_file_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_info.file_path}"

        result_url, error = await process_chad_generation(prompt, user_id, image_url=telegram_file_url)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Nano Banana Pro (Изменение)**\n\n📝 _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка: `{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

# Обработчик обычного текста (генерация с нуля)
@dp.message(F.text)
async def text_generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id
    status_msg = await message.answer("🍌🎨 **Nano Banana Pro** генерирует изображение, подождите...")

    try:
        result_url, error = await process_chad_generation(prompt, user_id)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Nano Banana Pro**\n\n✨ _{prompt}_",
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
    logging.info("Бот Nano Banana Pro на базе Chad API успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
