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

# Хранилище настроек пользователей
user_settings: dict[int, dict] = {}

DEFAULT_SETTINGS = {
    "ratio": "1:1",
    "style": "none"
}

STYLE_NAMES = {
    "none": "Обычный",
    "photo": "📷 Фото",
    "cinema": "🎬 Кино",
    "anime": "🌸 Аниме",
    "3d": "🧊 3D",
    "art": "🖌️ Арт"
}

STYLE_PROMPTS = {
    "none": "",
    "photo": ", реалистичное фото, гипердетализация, студийное освещение, 8k",
    "cinema": ", кинематографичный кадр из фильма, драматичный свет, глубина резкости",
    "anime": ", аниме стиль, студия ghibli, насыщенные цвета, высокая детализация",
    "3d": ", 3d рендер, unreal engine 5, объемный свет, детальная текстура",
    "art": ", цифровой рисунок, концепт арт, шедевр, плавные тени"
}

def get_user_config(user_id: int) -> dict:
    if user_id not in user_settings:
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
    return user_settings[user_id]

def build_menu(user_id: int) -> InlineKeyboardMarkup:
    cfg = get_user_config(user_id)
    cur_r = cfg["ratio"]
    cur_s = cfg["style"]

    kb = [
        [InlineKeyboardButton(text="📐 Формат кадра:", callback_data="noop")],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cur_r == '1:1' else ''}1:1 Квадрат", callback_data="r:1:1"),
            InlineKeyboardButton(text=f"{'✅ ' if cur_r == '16:9' else ''}16:9 Горизонт", callback_data="r:16:9"),
            InlineKeyboardButton(text=f"{'✅ ' if cur_r == '9:16' else ''}9:16 Сторис", callback_data="r:9:16"),
        ],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cur_r == '4:3' else ''}4:3", callback_data="r:4:3"),
            InlineKeyboardButton(text=f"{'✅ ' if cur_r == '3:4' else ''}3:4", callback_data="r:3:4"),
        ],
        [InlineKeyboardButton(text="🎭 Стиль:", callback_data="noop")],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cur_s == 'none' else ''}Обычный", callback_data="s:none"),
            InlineKeyboardButton(text=f"{'✅ ' if cur_s == 'photo' else ''}Фото", callback_data="s:photo"),
            InlineKeyboardButton(text=f"{'✅ ' if cur_s == 'cinema' else ''}Кино", callback_data="s:cinema"),
        ],
        [
            InlineKeyboardButton(text=f"{'✅ ' if cur_s == 'anime' else ''}Аниме", callback_data="s:anime"),
            InlineKeyboardButton(text=f"{'✅ ' if cur_s == '3d' else ''}3D", callback_data="s:3d"),
            InlineKeyboardButton(text=f"{'✅ ' if cur_s == 'art' else ''}Арт", callback_data="s:art"),
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)

async def generate_image(prompt: str, user_id: int) -> tuple[str | None, str | None]:
    cfg = get_user_config(user_id)
    full_prompt = prompt + STYLE_PROMPTS.get(cfg["style"], "")

    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": full_prompt,
        "aspect_ratio": cfg["ratio"]
    }

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(create_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                data = await resp.json()
                if resp.status != 200 or not data.get("content_id"):
                    err = data.get("error_message") or data.get("message") or f"HTTP {resp.status}"
                    return None, f"Ошибка создания: {err}"
                content_id = data["content_id"]
        except Exception as e:
            return None, f"Сетевая ошибка: {e}"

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
                            return None, "Изображение создано, но ссылка пуста."
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой генерации."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности (70 сек)."

def get_menu_text(user_id: int) -> str:
    cfg = get_user_config(user_id)
    return (
        "🎨 **Генератор изображений (Chad API)**\n\n"
        f"• **Формат:** `{cfg['ratio']}`\n"
        f"• **Стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "👇 _Выберите нужные параметры кнопками ниже, а затем просто отправьте текст для генерации:_"
    )

@dp.message(Command("start"))
@dp.message(Command("settings"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    await message.answer(get_menu_text(user_id), reply_markup=build_menu(user_id), parse_mode="Markdown")

@dp.callback_query(F.data.startswith("r:") | F.data.startswith("s:"))
async def callback_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    cfg = get_user_config(user_id)
    data = callback.data

    if data.startswith("r:"):
        cfg["ratio"] = data.split(":")[1]
    elif data.startswith("s:"):
        cfg["style"] = data.split(":")[1]

    try:
        await callback.message.edit_text(get_menu_text(user_id), reply_markup=build_menu(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("Настройки обновлены!")

@dp.callback_query(F.data == "noop")
async def noop_handler(callback: CallbackQuery):
    await callback.answer()

@dp.message(F.text)
async def generate_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    status_msg = await message.answer("🎨 Создаю изображение, пожалуйста, подождите...")

    try:
        image_url, error = await generate_image(prompt, user_id)

        if image_url:
            caption = (
                f"✨ **Результат:**\n_{prompt}_\n\n"
                f"📐 Формат: `{cfg['ratio']}` | 🎭 Стиль: `{STYLE_NAMES.get(cfg['style'])}`"
            )
            await message.reply_photo(photo=image_url, caption=caption, parse_mode="Markdown")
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
    logging.info("Бот успешно запущен и готов к работе!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
