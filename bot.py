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

# Хранилище настроек пользователей
user_settings: dict[int, dict] = {}

DEFAULT_SETTINGS = {
    "model": "midjourney",  # midjourney, flux, dalle
    "ratio": "1:1",         # 1:1, 16:9, 9:16, 4:3, 3:4
    "style": "none"         # none, realistic, cinematic, anime, 3d, digital
}

MODEL_NAMES = {
    "midjourney": "🎨 Midjourney v6",
    "flux": "⚡ FLUX",
    "dalle": "🤖 DALL-E 3"
}

STYLE_NAMES = {
    "none": "Обычный",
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
        [InlineKeyboardButton(text="🧠 Выберите нейросеть:", callback_data="none")],
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['model'] == 'midjourney' else ''}Midjourney v6",
                callback_data="set_model:midjourney"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['model'] == 'flux' else ''}FLUX",
                callback_data="set_model:flux"
            ),
            InlineKeyboardButton(
                text=f"{'✅ ' if cfg['model'] == 'dalle' else ''}DALL-E 3",
                callback_data="set_model:dalle"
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

async def generate_chad_image(prompt: str, user_id: int) -> tuple[str | None, str | None]:
    """Генерация через официальный API Chad."""
    cfg = get_user_config(user_id)
    
    # Добавляем стиль и параметры соотношения сторон к промпту
    final_prompt = prompt + STYLE_PROMPTS.get(cfg["style"], "")
    if cfg["model"] == "midjourney" and cfg["ratio"] != "1:1":
        final_prompt += f" --ar {cfg['ratio']}"

    headers = {"Content-Type": "application/json"}
    
    # Официальные эндпоинты Chad API
    if cfg["model"] == "midjourney":
        url = "https://ask.chadgpt.ru/api/public/midjourney-create"
        payload = {
            "api_key": CHAD_API_KEY,
            "prompt": final_prompt
        }
    else:
        url = "https://ask.chadgpt.ru/api/public/image-create"
        payload = {
            "api_key": CHAD_API_KEY,
            "prompt": final_prompt,
            "model": "dall-e-3" if cfg["model"] == "dalle" else "flux"
        }

    try:
        async with aiohttp.ClientSession() as session:
            logging.info(f"Отправка запроса в Chad API: {url}")
            async with session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                data = await resp.json()
                logging.info(f"Ответ от Chad API [{resp.status}]: {data}")

                if resp.status == 200:
                    if data.get("is_success") is not False:
                        img_url = data.get("image_url") or data.get("url") or data.get("response") or data.get("result")
                        if img_url:
                            return img_url, None
                        return None, f"URL картинки не найден в ответе: {data}"
                    else:
                        err = data.get("error_message") or data.get("message") or str(data)
                        return None, err
                else:
                    err = data.get("error_message") or data.get("message") or f"HTTP {resp.status}"
                    return None, err
    except asyncio.TimeoutError:
        return None, "Превышено время ожидания ответа от сервера Chad API."
    except Exception as e:
        return None, f"Ошибка сети: {e}"

@dp.message(Command("settings"))
@dp.message(Command("start"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    text = (
        "⚙️ **Панель настроек генерации Chad AI**\n\n"
        f"• **Модель:** `{MODEL_NAMES.get(cfg['model'])}`\n"
        f"• **Формат:** `{cfg['ratio']}`\n"
        f"• **Стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "👇 _Нажимайте на кнопки, чтобы изменить настройки, затем отправьте текстовое описание для генерации:_"
    )
    await message.answer(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("set_") | (F.data == "reset_settings"))
async def callback_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    cfg = get_user_config(user_id)
    data = callback.data

    if data.startswith("set_model:"):
        cfg["model"] = data.split(":")[1]
    elif data.startswith("set_ratio:"):
        cfg["ratio"] = data.split(":")[1]
    elif data.startswith("set_style:"):
        cfg["style"] = data.split(":")[1]
    elif data == "reset_settings":
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
        cfg = user_settings[user_id]

    text = (
        "⚙️ **Панель настроек генерации Chad AI**\n\n"
        f"• **Модель:** `{MODEL_NAMES.get(cfg['model'])}`\n"
        f"• **Формат:** `{cfg['ratio']}`\n"
        f"• **Стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "👇 _Нажимайте на кнопки, чтобы изменить настройки, затем отправьте текстовое описание для генерации:_"
    )

    try:
        await callback.message.edit_text(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("Настройки обновлены!")

@dp.message(F.text)
async def message_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    status_msg = await message.answer(
        f"🎨 Генерирую через **{MODEL_NAMES.get(cfg['model'])}** ({cfg['ratio']})...\n"
        "⏳ _Пожалуйста, подождите 15–30 секунд..._",
        parse_mode="Markdown"
    )

    try:
        image_url, error = await generate_chad_image(prompt, user_id)

        if image_url:
            caption = (
                f"✨ **Результат:**\n_{prompt}_\n\n"
                f"🧠 Модель: `{MODEL_NAMES.get(cfg['model'])}` | Формат: `{cfg['ratio']}`"
            )
            await message.reply_photo(photo=image_url, caption=caption, parse_mode="Markdown")
        else:
            await message.reply(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")

    except Exception as e:
        await message.reply(f"❌ Ошибка отправки: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Chad AI Бот успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
