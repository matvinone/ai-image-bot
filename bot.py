import os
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

async def process_nano_banana_image(prompt: str, image_url: str | None = None) -> tuple[str | None, str | None]:
    """
    Генерация нового изображения или изменение существующего (image-to-image).
    """
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    create_payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }

    # Если передано изображение для изменения
    if image_url:
        create_payload["image_url"] = image_url

    async with aiohttp.ClientSession() as session:
        # 1. Создание задачи
        try:
            async with session.post(create_url, json=create_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=25)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка создания задачи (HTTP {resp.status}): {err_text[:120]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, "API не вернул идентификатор задачи."
        except Exception as e:
            return None, f"Ошибка соединения: {e}"

        # 2. Ожидание готовности результата
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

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
                            return None, "Изображение создано, но ссылка отсутствует."
                        
                        elif status == "failed":
                            err_msg = status_data.get("error") or status_data.get("message") or "Сбой рендеринга."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки статуса: {e}")

        return None, "Превышено время ожидания готовности изображения."

@dp.message(Command("start"))
async def start_handler(message: types.Message):
    await message.answer(
        "🍌 **Привет! Я бот Nano Banana Pro для создания и изменения изображений.**\n\n"
        "✨ **Что я умею:**\n"
        "1. **Генерация с нуля:** просто отправьте текстовое описание.\n"
        "2. **Изменение картинок:** отправьте мне фото и в подписи (caption) напишите, как его изменить "
        "(например: _«сделай в стиле киберпанк»_ или _«добавь снег и новогоднюю шапку»_).",
        parse_mode="Markdown"
    )

# Обработчик изображений (редактирование фото)
@dp.message(F.photo)
async def photo_modify_handler(message: types.Message):
    prompt = message.caption.strip() if message.caption else ""
    if not prompt:
        await message.reply(
            "⚠️ Пожалуйста, отправьте фото **с подписью**, где указано, что нужно изменить.\n\n"
            "Пример: отправьте фото и подпишите: _«перерисуй в стиле аниме»_."
        )
        return

    status_msg = await message.reply("🍌🎨 **Nano Banana Pro** обрабатывает ваше фото, подождите...")

    try:
        # Получаем прямую ссылку на фото через сервер Telegram
        photo = message.photo[-1]
        file_info = await bot.get_file(photo.file_id)
        telegram_file_url = f"https://api.telegram.org/file/bot{TELEGRAM_BOT_TOKEN}/{file_info.file_path}"

        result_url, error = await process_nano_banana_image(prompt, image_url=telegram_file_url)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Nano Banana Pro (Изменение)**\n\n✨ _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка обработки изображения:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

# Обработчик обычного текста (генерация с нуля)
@dp.message(F.text)
async def generate_text_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    status_msg = await message.answer("🍌🎨 **Nano Banana Pro** генерирует изображение, подождите...")

    try:
        result_url, error = await process_nano_banana_image(prompt)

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
    logging.info("Бот Nano Banana Pro запущен и готов к работе!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
