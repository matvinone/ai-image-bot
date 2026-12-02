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

user_settings: dict[int, dict] = {}

DEFAULT_SETTINGS = {
    "style": "none"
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
    "realistic": ", ultra realistic 8k photo, professional photography, studio lighting",
    "cinematic": ", cinematic lighting, dramatic atmosphere, movie still, 8k resolution",
    "anime": ", anime style, studio ghibli aesthetic, vivid colors, detailed",
    "3d": ", 3d render, octane render, unreal engine 5, ultra detailed",
    "digital": ", digital art, concept art, masterpiece, sharp focus"
}

def get_user_config(user_id: int) -> dict:
    if user_id not in user_settings:
        user_settings[user_id] = DEFAULT_SETTINGS.copy()
    return user_settings[user_id]

def build_settings_keyboard(user_id: int) -> InlineKeyboardMarkup:
    cfg = get_user_config(user_id)
    kb = [
        [InlineKeyboardButton(text="🎭 Выберите стиль:", callback_data="none")],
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

async def process_chad_generation(prompt: str, user_id: int, image_url: str | None = None) -> tuple[str | None, str | None]:
    cfg = get_user_config(user_id)
    final_prompt = prompt + STYLE_PROMPTS.get(cfg["style"], "")
    
    headers = {"Content-Type": "application/json"}
    
    # 1. Сначала пробуем быстрый синхронный метод генерации/модификации
    direct_url = "https://ask.chadgpt.ru/api/public/image-create"
    direct_payload = {
        "api_key": CHAD_API_KEY,
        "prompt": final_prompt
    }
    if image_url:
        direct_payload["image_url"] = image_url

    async with aiohttp.ClientSession() as session:
        try:
            logging.info(f"Запрос к {direct_url} с промптом: {final_prompt}")
            async with session.post(direct_url, json=direct_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=40)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    logging.info(f"Ответ direct API: {data}")
                    img = data.get("image_url") or data.get("url") or data.get("results")
                    if isinstance(img, list) and img:
                        img = img[0]
                    if img:
                        return str(img), None
        except Exception as e:
            logging.warning(f"Прямой метод не вернул результат, переходим к асинхронному: {e}")

        # 2. Асинхронный метод через очередь задач
        create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
        check_url = "https://ask.chadgpt.ru/api/v2/public/check"

        create_payload = {
            "api_key": CHAD_API_KEY,
            "prompt": final_prompt,
            "aspect_ratio": "1:1",
            "img_count": 1
        }
        if image_url:
            create_payload["image_url"] = image_url

        try:
            logging.info(f"Создание задачи в очереди: {final_prompt}")
            async with session.post(create_url, json=create_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка API ({resp.status}): {err_text[:100]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, f"Не получен ID задачи: {data}"
                logging.info(f"Задача создана, content_id = {content_id}")
        except Exception as e:
            return None, f"Ошибка отправки задачи: {e}"

        # Ожидание готовности
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for attempt in range(1, 30):
            await asyncio.sleep(2)
            try:
                logging.info(f"Проверка готовности задачи #{attempt} ({content_id})...")
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        status_data = await resp.json()
                        status = status_data.get("status")
                        logging.info(f"Статус задачи: {status}")

                        if status == "completed":
                            output = status_data.get("output", [])
                            if output:
                                return output[0], None
                            return None, "Изображение сгенерировано, но список пуст."
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой генерации."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка при опросе статуса: {e}")

        return None, "Превышено время ожидания готовности изображения."

@dp.message(Command("start"))
@dp.message(Command("settings"))
async def start_handler(message: types.Message):
    user_id = message.from_user.id
    cfg = get_user_config(user_id)

    text = (
        "🍌 **Бот Nano Banana Pro (Chad AI)**\n\n"
        f"• **Текущий стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "✨ **Возможности:**\n"
        "1. **Генерация:** напишите любой текст (например: `собака в космосе`).\n"
        "2. **Изменение фото:** отправьте фото с подписью (например: `убери фон`, `сделай в стиле аниме`).\n\n"
        "👇 _Выберите стиль кнопками ниже:_"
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
        "🍌 **Бот Nano Banana Pro (Chad AI)**\n\n"
        f"• **Текущий стиль:** `{STYLE_NAMES.get(cfg['style'])}`\n\n"
        "✨ **Возможности:**\n"
        "1. **Генерация:** напишите любой текст (например: `собака в космосе`).\n"
        "2. **Изменение фото:** отправьте фото с подписью (например: `убери фон`, `сделай в стиле аниме`).\n\n"
        "👇 _Выберите стиль кнопками ниже:_"
    )

    try:
        await callback.message.edit_text(text, reply_markup=build_settings_keyboard(user_id), parse_mode="Markdown")
    except Exception:
        pass
    await callback.answer("Стиль обновлен!")

@dp.callback_query(F.data == "none")
async def none_callback(callback: CallbackQuery):
    await callback.answer()

@dp.message(F.photo)
async def photo_modify_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply(
            "⚠️ Пожалуйста, добавьте к фото **подпись с заданием**.\n\n"
            "Пример: отправьте картинку и напишите в описании: _«Убери кошку с картинки»_ или _«Сделай в стиле киберпанк»_."
        )
        return

    user_id = message.from_user.id
    status_msg = await message.reply("🎨 Обрабатываю фото, пожалуйста, подождите...")

    try:
        photo = message.photo[-1]
        file_info = await bot.get_file(photo.file_id)
        telegram_file_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_info.file_path}"

        result_url, error = await process_chad_generation(prompt, user_id, image_url=telegram_file_url)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"✨ **Результат обработки:**\n_{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.reply(f"❌ Не удалось обработать фото:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.reply(f"❌ Ошибка отправки: `{e}`", parse_mode="Markdown")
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
