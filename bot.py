import os
import asyncio
import logging
import urllib.parse
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, BufferedInputFile

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()

# Настройки пользователя по умолчанию
user_settings: dict[int, dict] = {}

DEFAULT_SETTINGS = {
    "model": "flux",        # flux, turbo, realistic
    "ratio": "1:1",         # 1:1, 16:9, 9:16, 4:3
    "style": "none"         # none, photo, anime, cinematic
}

MODEL_NAMES = {
    "flux": "⚡ Flux Schnell (высокая точность)",
    "turbo": "🚀 Turbo Fast (мгновенно)",
    "realistic": "📸 Realism Pro (фотореализм)"
}

STYLE_NAMES = {
    "none": "Стандартный",
    "photo": "Реалистичное фото",
    "anime": "Аниме / Арт",
    "cinematic": "Кинематографичный"
}

STYLE_PROMPTS = {
    "none": "",
    "photo": ", professional 8k photograph, highly detailed, realistic lighting, 35mm lens, sharp focus",
    "anime": ", vibrant anime style, detailed digital art, makoto shinkai aesthetic, vivid colors",
    "cinematic": ", cinematic lighting, dramatic atmosphere, movie still, unreal engine 5 render, depth of field"
}

def get_user_config(user_id: int) -> dict:
    if user_id not in user_settings:
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
    return user_settings[user_id]

def build_settings_keyboard(user_id: int) -> InlineKeyboardMarkup:
    cfg = get_user_config(user_id)
    
    # Кнопки моделей
    m_flux = "✅ Flux" if cfg["model"] == "flux" else "Flux"
    m_turbo = "✅ Turbo" if cfg["model"] == "turbo" else "Turbo"
    m_real = "✅ Realism" if cfg["model"] == "realistic" else "Realism"
    
    # Кнопки форматов
    r_1_1 = "✅ 1:1" if cfg["ratio"] == "1:1" else "1:1"
    r_16_9 = "✅ 16:9" if cfg["ratio"] == "16:9" else "16:9"
    r_9_16 = "✅ 9:16" if cfg["ratio"] == "9:16" else "9:16"
    r_4_3 = "✅ 4:3" if cfg["ratio"] == "4:3" else "4:3"
    
    # Кнопки стилей
    s_none = "✅ Стандарт" if cfg["style"] == "none" else "Стандарт"
    s_photo = "✅ Фото" if cfg["style"] == "photo" else "Фото"
    s_anime = "✅ Аниме" if cfg["style"] == "anime" else "Аниме"
    s_cine = "✅ Кино" if cfg["style"] == "cinematic" else "Кино"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="— ВЫБОР МОДЕЛИ —", callback_data="none")],
        [
            InlineKeyboardButton(text=m_flux, callback_data="set_model:flux"),
            InlineKeyboardButton(text=m_turbo, callback_data="set_model:turbo"),
            InlineKeyboardButton(text=m_real, callback_data="set_model:realistic"),
        ],
        [InlineKeyboardButton(text="— СООТНОШЕНИЕ СТОРОН —", callback_data="none")],
        [
            InlineKeyboardButton(text=r_1_1, callback_data="set_ratio:1:1"),
            InlineKeyboardButton(text=r_16_9, callback_data="set_ratio:16:9"),
            InlineKeyboardButton(text=r_9_16, callback_data="set_ratio:9:16"),
            InlineKeyboardButton(text=r_4_3, callback_data="set_ratio:4:3"),
        ],
        [InlineKeyboardButton(text="— СТИЛЬ РИСУНКА —", callback_data="none")],
        [
            InlineKeyboardButton(text=s_none, callback_data="set_style:none"),
            InlineKeyboardButton(text=s_photo, callback_data="set_style:photo"),
            InlineKeyboardButton(text=s_anime, callback_data="set_style:anime"),
            InlineKeyboardButton(text=s_cine, callback_data="set_style:cinematic"),
        ],
        [InlineKeyboardButton(text="🔄 Сбросить по умолчанию", callback_data="reset_settings")]
    ])
    return keyboard

async def translate_to_en(text: str) -> str:
    """Точный перевод запроса на английский язык."""
    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    translated = "".join([s[0] for s in data[0] if s[0]])
                    if translated.strip():
                        return translated.strip()
    except Exception as e:
        logging.warning(f"Ошибка перевода: {e}")
    return text

def get_dimensions(ratio: str) -> tuple[int, int]:
    mapping = {
        "1:1": (1024, 1024),
        "16:9": (1280, 720),
        "9:16": (720, 1280),
        "4:3": (1024, 768)
    }
    return mapping.get(ratio, (1024, 1024))

async def generate_image(prompt: str, user_id: int) -> tuple[bytes | None, str | None]:
    cfg = get_user_config(user_id)
    w, h = get_dimensions(cfg["ratio"])
    
    # 1. Переводим и обогащаем промпт
    translated_prompt = await translate_to_en(prompt)
    styled_prompt = translated_prompt + STYLE_PROMPTS.get(cfg["style"], "")
    encoded = urllib.parse.quote(styled_prompt)
    
    # Подбираем движок генерации
    model_param = "flux"
    if cfg["model"] == "turbo":
        model_param = "turbo"
    elif cfg["model"] == "realistic":
        model_param = "flux-realism"

    seed = os.urandom(4).hex()
    url = f"https://image.pollinations.ai/prompt/{encoded}?model={model_param}&width={w}&height={h}&seed={seed}&nologo=true"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "image/*"
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    if len(data) > 3000:
                        return data, None
                    return None, "Получен поврежденный файл изображения."
                return None, f"Ошибка сервиса генерации: HTTP {resp.status}"
    except asyncio.TimeoutError:
        return None, "Превышено время ожидания ответа от нейросети."
    except Exception as e:
        return None, f"Ошибка соединения: {e}"

@dp.message(Command("start"))
@dp.message(Command("settings"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    text = (
        "🎨 **Панель генератора изображений**\n\n"
        f"• **Модель:** `{MODEL_NAMES.get(cfg['model'])}`\n"
        f"• **Формат:** `{cfg['ratio']}`\n"
        f"• **Стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "👇 _Нажимайте на кнопки, чтобы сменить параметры, либо просто напишите текст запроса:_"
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
        "🎨 **Панель генератора изображений**\n\n"
        f"• **Модель:** `{MODEL_NAMES.get(cfg['model'])}`\n"
        f"• **Формат:** `{cfg['ratio']}`\n"
        f"• **Стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "👇 _Нажимайте на кнопки, чтобы сменить параметры, либо просто напишите текст запроса:_"
    )

    try:
        await callback.message.edit_text(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("Настройки обновлены!")

@dp.callback_query(F.data == "none")
async def empty_callback(callback: CallbackQuery):
    await callback.answer()

@dp.message(F.text)
async def text_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    status_msg = await message.answer(
        f"🎨 Генерирую через **{cfg['model'].upper()}** ({cfg['ratio']})...\n"
        "⏳ _Пожалуйста, подождите несколько секунд..._",
        parse_mode="Markdown"
    )

    try:
        image_bytes, error = await generate_image(prompt, user_id)

        if image_bytes:
            photo = BufferedInputFile(file=image_bytes, filename="generated.jpg")
            caption = (
                f"✨ **Результат:**\n_{prompt}_\n\n"
                f"⚙️ `{cfg['model'].upper()}` | Формат: `{cfg['ratio']}` | Стиль: `{STYLE_NAMES.get(cfg['style'])}`"
            )
            await message.reply_photo(photo=photo, caption=caption, parse_mode="Markdown")
        else:
            await message.reply(f"❌ Ошибка генерации:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.reply(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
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
