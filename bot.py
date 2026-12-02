import os
import io
import base64
import asyncio
import logging
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

logging.basicConfig(level=logging.INFO)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9082324468:AAHUJXUbWQgsjPwaCtEyoUn5oTtxkmSSTGc")
CHAD_API_KEY = os.getenv("CHAD_API_KEY", "chad-25627aaef302e1c8383931e598a0b7ca90842357d3212210db9169653d993720")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

class EditPhotoState(StatesGroup):
    waiting_for_prompt = State()

async def call_chad_generation(prompt: str, image_base64: str | None = None) -> tuple[str | None, str | None]:
    """
    Отправка задачи в API и опрос статуса до готовности.
    """
    create_url = "https://ask.chadgpt.ru/api/v2/public/flux-1-schnell/imagine"
    check_url = "https://ask.chadgpt.ru/api/v2/public/check"
    headers = {"Content-Type": "application/json"}

    payload = {
        "api_key": CHAD_API_KEY,
        "prompt": prompt
    }

    if image_base64:
        # Передаем картинку в формате Data URI
        payload["image"] = f"data:image/jpeg;base64,{image_base64}"

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(create_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=25)) as resp:
                if resp.status != 200:
                    err_text = await resp.text()
                    return None, f"Ошибка API ({resp.status}): {err_text[:120]}"
                
                data = await resp.json()
                content_id = data.get("content_id")
                if not content_id:
                    return None, "Сервер не вернул номер задачи (content_id)."
        except Exception as e:
            return None, f"Ошибка сети при отправке: {e}"

        # Ожидание готовности
        check_payload = {
            "api_key": CHAD_API_KEY,
            "content_id": content_id
        }

        for _ in range(40):
            await asyncio.sleep(2)
            try:
                async with session.post(check_url, json=check_payload, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        res = await resp.json()
                        status = res.get("status")

                        if status == "completed":
                            output = res.get("output", [])
                            if output:
                                return output[0], None
                            return None, "Генерация завершена, но ссылка не получена."
                        
                        elif status == "failed":
                            err_msg = res.get("error") or res.get("message") or "Сбой генерации на сервере."
                            return None, str(err_msg)
            except Exception as e:
                logging.warning(f"Ошибка проверки: {e}")

        return None, "Превышено время ожидания готовности изображения."

async def download_photo_as_base64(photo_file_id: str) -> str:
    """Скачивает фото из Telegram и переводит в Base64."""
    file = await bot.get_file(photo_file_id)
    file_bytes = io.BytesIO()
    await bot.download_file(file.file_path, destination=file_bytes)
    return base64.b64encode(file_bytes.getvalue()).decode('utf-8')

@dp.message(Command("start"))
async def start_cmd(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🍌 **Бот генерации и редактирования изображений**\n\n"
        "• **Создать с нуля:** просто отправьте текстовый запрос.\n"
        "• **Изменить картинку:** отправьте фото с описанием изменений в подписи, либо отправьте фото, а текст напишите следующим сообщением.",
        parse_mode="Markdown"
    )

# 1. Получение фото
@dp.message(F.photo)
async def photo_handler(message: types.Message, state: FSMContext):
    photo = message.photo[-1]
    prompt = message.caption.strip() if message.caption else ""

    if prompt:
        # Если к фото сразу прикреплен текст
        await process_photo_request(message, photo.file_id, prompt)
    else:
        # Если фото без текста — сохраняем и ждем текст следующим сообщением
        await state.update_data(photo_file_id=photo.file_id)
        await state.set_state(EditPhotoState.waiting_for_prompt)
        await message.reply(
            "🖼️ Фото получено! Теперь напишите, **что нужно изменить** на этом изображении:",
            parse_mode="Markdown"
        )

# 2. Получение текста для ранее загруженного фото
@dp.message(EditPhotoState.waiting_for_prompt, F.text)
async def photo_prompt_followup_handler(message: types.Message, state: FSMContext):
    data = await state.get_data()
    photo_file_id = data.get("photo_file_id")
    await state.clear()

    if not photo_file_id:
        await message.answer("Фото не найдено. Пожалуйста, отправьте изображение заново.")
        return

    await process_photo_request(message, photo_file_id, message.text.strip())

async def process_photo_request(message: types.Message, photo_file_id: str, prompt: str):
    status_msg = await message.reply("🍌🎨 Обрабатываю ваше изображение, пожалуйста, подождите...")
    try:
        img_b64 = await download_photo_as_base64(photo_file_id)
        result_url, error = await call_chad_generation(prompt, image_base64=img_b64)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Результат изменения:**\n✨ _{prompt}_",
                parse_mode="Markdown"
            )
        else:
            await message.answer(f"❌ Ошибка обработки:\n`{error}`", parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка: `{e}`", parse_mode="Markdown")
    finally:
        try:
            await status_msg.delete()
        except Exception:
            pass

# 3. Обычная генерация по тексту (без фото)
@dp.message(F.text)
async def text_handler(message: types.Message):
    prompt = message.text.strip()
    if not prompt or prompt.startswith("/"):
        return

    status_msg = await message.answer("🍌🎨 Генерирую изображение, пожалуйста, подождите...")
    try:
        result_url, error = await call_chad_generation(prompt)

        if result_url:
            await message.reply_photo(
                photo=result_url,
                caption=f"🍌 **Результат:**\n✨ _{prompt}_",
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
