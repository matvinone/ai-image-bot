import os
import asyncio
import logging
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Хранилище пользовательских настроек (в памяти)
# user_id -> {"model": ..., "ratio": ..., "count": ..., "style": ...}
user_settings: dict[int, dict] = {}

DEFAULT_SETTINGS = {
    "model": "flux-1-schnell",  # flux-1-schnell, flux-1-dev, midjourney, dalle-3, stable-diffusion-xl
    "ratio": "1:1",             # 1:1, 16:9, 9:16, 4:3, 3:4
    "count": 1,                 # 1, 2, 4
    "style": "none"             # none, realistic, anime, 3d, cinematic, digital
}

MODEL_NAMES = {
    "flux-1-schnell": "⚡ FLUX 1 Schnell",
    "flux-1-dev": "✨ FLUX 1 Dev",
    "midjourney": "🎨 Midjourney v6",
    "dalle-3": "🤖 DALL-E 3",
    "stable-diffusion-xl": "🔮 SDXL"
}

STYLE_NAMES = {
    "none": "Без стиля",
    "realistic": "📷 Фотореализм",
    "cinematic": "🎬 Кино",
    "anime": "🌸 Аниме",
    "3d": "🧊 3D Render",
    "digital": "🖌️ Digital Art"
}

STYLE_PROMPTS = {
    "none": "",
    "realistic": ", ultra realistic 8k photo, highly detailed, professional photography, studio lighting",
    "cinematic": ", cinematic lighting, dramatic atmosphere, movie still, 8k resolution, photorealistic",
    "anime": ", anime style, studio ghibli, makoto shinkai aesthetic, vivid colors, highly detailed",
    "3d": ", 3d render, octane render, unreal engine 5, ray tracing, ultra detailed",
    "digital": ", digital art, concept art, fantasy illustration, masterpiece, sharp focus"
}

def get_user_config(user_id: int) -> dict:
    if user_id not in user_settings:
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
    return user_settings[user_id]

def build_settings_keyboard(user_id: int) -> InlineKeyboardMarkup:
    cfg = get_user_config(user_id)
    
    kb = [
        # Выбор модели
        [InlineKeyboardButton(text="🧠 Модель:", callback_data="none")],
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['model'] == 'flux-1-schnell' else ''}FLUX Schnell",
                callback_data="set_model:flux-1-schnell"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['model'] == 'flux-1-dev' else ''}FLUX Dev",
                callback_data="set_model:flux-1-dev"
            ),
        ],
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['model'] == 'midjourney' else ''}Midjourney",
                callback_data="set_model:midjourney"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['model'] == 'dalle-3' else ''}DALL-E 3",
                callback_data="set_model:dalle-3"
            ),
        ],
        # Соотношение сторон
        [InlineKeyboardButton(text="📐 Соотношение сторон:", callback_data="none")],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cfg['ratio'] == '1:1' else ''}1:1 (Квадрат)", callback_data="set_ratio:1:1"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['ratio'] == '16:9' else ''}16:9 (Широкий)", callback_data="set_ratio:16:9"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['ratio'] == '9:16' else ''}9:16 (Сторис)", callback_data="set_ratio:9:16"),
        ],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cfg['ratio'] == '4:3' else ''}4:3", callback_data="set_ratio:4:3"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['ratio'] == '3:4' else ''}3:4", callback_data="set_ratio:3:4"),
        ],
        # Количество картинок
        [InlineKeyboardButton(text="🔢 Количество изображений:", callback_data="none")],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cfg['count'] == 1 else ''}1 шт", callback_data="set_count:1"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['count'] == 2 else ''}2 шт", callback_data="set_count:2"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['count'] == 4 else ''}4 шт", callback_data="set_count:4"),
        ],
        # Стиль
        [InlineKeyboardButton(text="🎭 Стиль:", callback_data="none")],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cfg['style'] == 'none' else ''}Обычный", callback_data="set_style:none"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['style'] == 'realistic' else ''}Фото", callback_data="set_style:realistic"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['style'] == 'cinematic' else ''}Кино", callback_data="set_style:cinematic"),
        ],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cfg['style'] == 'anime' else ''}Аниме", callback_data="set_style:anime"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['style'] == '3d' else ''}3D", callback_data="set_style:3d"),
            InlineKeyboardButton(text=f"{'✅ ' if cfg['style'] == 'digital' else ''}Арт", callback_data="set_style:digital"),
        ],
        [
            InlineKeyboardButton(text="🔄 Сбросить настройки", callback_data="reset_settings")
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)

async def generate_chad_images(prompt: str, user_id: int) -> tuple[list[str], str | None]:
    """Отправка запроса на создание и ожидание генерации через Chad API v2."""
    cfg = get_user_config(user_id)
    
    # Применяем модификатор стиля к запросу
    styled_prompt = prompt + STYLE_PROMPTS.get(cfg["style"], "")
    
    # Определение эндпоинта модели
    model_slug = cfg["model"]
    create_url = f"https://ask.chadgpt.ru/api/v2/public/{model_slug}/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    create_payload = {
        "api_key": CHAD_API_KEY,
        "prompt": styled_prompt,
        "aspect_ratio": cfg["ratio"],
        "img_count": cfg["count"]
    }

    async with aiohttp.ClientSession() as session:
        try:
            logging.info(f"Запрос генерации к {create_url}: {create_payload}")
            async with session.post(create_url, json=create_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=40)) as resp:
                data = await resp.json()
                logging.info(f"Ответ Chad API: {data}")

                if resp.status != 200 or not data.get("content_id"):
                    err = data.get("error_message") or data.get("message") or f"HTTP {resp.status}"
                    return [], f"Ошибка создания задачи: {err}"

                content_id = data["content_id"]

        except Exception as e:
            return [], f"Ошибка подключения к Chad API: {e}"

        # Ожидание готовности (проверка каждые 2.5 сек, до 90 сек)
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for attempt in range(1, 36):
            await asyncio.sleep(2.5)
            try:
                logging.info(f"Проверка готовности #{attempt} (id={content_id})...")
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                    if resp.status == 200:
                        status_data = await resp.json()
                        status = status_data.get("status")

                        if status == "completed":
                            output = status_data.get("output", [])
                            if output:
                                return output, None
                            return [], "Генерация завершилась, но список изображений пуст."
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Генерация не удалась."
                            return [], f"Ошибка нейросети: {err_msg}"
            except Exception as e:
                logging.warning(f"Ошибка при проверке статуса: {e}")

        return [], "Превышено время ожидания готовности изображения (90 сек)."

# Меню /settings и /start
@dp.message(Command("settings"))
@dp.message(Command("start"))
async def start_and_settings_handler(message: types.Message):
    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    text = (
        "⚙️ **Панель настроек генерации Chad AI**\n\n"
        f"• **Модель:** `{MODEL_NAMES.get(cfg['model'])}`\n"
        f"• **Формат:** `{cfg['ratio']}`\n"
        f"• **Количество картинок:** `{cfg['count']} шт.`\n"
        f"• **Стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "👇 _Нажмите на кнопки ниже, чтобы изменить параметры, а затем просто отправьте текст для генерации:_"
    )
    await message.answer(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")

# Обработка нажатий на инлайн-кнопки
@dp.callback_query(F.data.startswith("set_") | (F.data == "reset_settings"))
async def callback_settings_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    cfg = get_user_config(user_id)
    data = callback.data

    if data.startswith("set_model:"):
        cfg["model"] = data.split(":")[1]
    elif data.startswith("set_ratio:"):
        cfg["ratio"] = data.split(":")[1]
    elif data.startswith("set_count:"):
        cfg["count"] = int(data.split(":")[1])
    elif data.startswith("set_style:"):
        cfg["style"] = data.split(":")[1]
    elif data == "reset_settings":
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
        cfg = user_settings[user_id]

    text = (
        "⚙️ **Панель настроек генерации Chad AI**\n\n"
        f"• **Модель:** `{MODEL_NAMES.get(cfg['model'])}`\n"
        f"• **Формат:** `{cfg['ratio']}`\n"
        f"• **Количество картинок:** `{cfg['count']} шт.`\n"
        f"• **Стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "👇 _Нажмите на кнопки ниже, чтобы изменить параметры, а затем просто отправьте текст для генерации:_"
    )

    try:
        await callback.message.edit_text(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("Настройки обновлены!")

# Обработка текстовых запросов
@dp.message(F.text)
async def generate_message_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    status_msg = await message.answer(
        f"🎨 Генерирую через **{MODEL_NAMES.get(cfg['model'])}** ({cfg['ratio']}, {cfg['count']} шт.)...\n"
        "⏳ _Пожалуйста, подождите 10–25 секунд..._",
        parse_mode="Markdown"
    )

    try:
        images, error = await generate_chad_images(prompt, user_id)

        if images:
            caption = (
                f"✨ **Результат:**\n_{prompt}_\n\n"
                f"🧠 Модель: `{MODEL_NAMES.get(cfg['model'])}` | Формат: `{cfg['ratio']}`"
            )
            
            if len(images) == 1:
                await message.reply_photo(photo=images[0], caption=caption, parse_mode="Markdown")
            else:
                media_group = [
                    types.InputMediaPhoto(media=url, caption=caption if idx == 0 else "", parse_mode="Markdown")
                    for idx, url in enumerate(images)
                ]
                await message.reply_media_group(media=media_group)
        else:
            await message.reply(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")

    except Exception as e:
        await message.reply(f"❌ Непредвиденная ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Chad AI Бот с кнопками настроек запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
