# from pydoc import html

# from aiogram.enums import ParseMode

from data import getAllDataAsync
import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from config_reader import config
from aiogram.client.default import DefaultBotProperties
from bristol import bristol_scraper
from aiogram.utils.formatting import Text, Bold

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
import locations
from geo import resolve_address
from magnit_stores import find_stores, format_store
from config_reader import config


# Включаем логирование, чтобы не пропустить важные сообщения
logging.basicConfig(level=logging.INFO)
# Объект бота
bot = Bot(token=config.bot_token.get_secret_value(), default=DefaultBotProperties(parse_mode='HTML'))
#bot = Bot(token="")
# Диспетчер
dp = Dispatcher()


@dp.startup()
async def _warm_bristol():
    # Фоном, чтобы не задерживать старт поллинга
    asyncio.create_task(bristol_scraper.warmup())

@dp.shutdown()
async def _close_bristol():
    await bristol_scraper.close()

# Хэндлер на команду /start
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("<i><b>Hello</b>!</i>")



@dp.message(Command("address"))
async def cmd_address(message: types.Message):
    text = message.text.partition(" ")[2].strip()
    if not text:
        cur = locations.get(message.from_user.id)
        if cur:
            await message.answer(f"Текущий адрес: <b>{cur['address']}</b>\n"
                                 f"Сменить: /address город, улица, дом")
        else:
            await message.answer("Укажите адрес: /address Архангельск, ул. Папанина, 24")
        return

    await message.answer("Ищу адрес и ближайшие магазины…")
    loop = asyncio.get_running_loop()
    point = await loop.run_in_executor(
        None, lambda: resolve_address(text, config.yandex_geocoder_key))
    if not point:
        await message.answer("Адрес не найден. Формат: город, улица, дом")
        return

    stores = await loop.run_in_executor(
        None, lambda: find_stores(point["lat"], point["lon"]))
    if not stores:
        await message.answer("Магазинов Магнита рядом не найдено (пробовал до 10 км).")
        return

    locations.set_address(message.from_user.id, point["display_name"],
                          point["lat"], point["lon"])

    buttons = [[InlineKeyboardButton(
        text=format_store(s)[:64],
        callback_data=f"mg:{s['code']}:{s['type_v2']}")] for s in stores[:5]]
    await message.answer(
        f"Адрес: <b>{point['display_name']}</b>\nВыберите магазин Магнита:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@dp.callback_query(F.data.startswith("mg:"))
async def pick_magnit(cb: CallbackQuery):
    _, code, type_v2 = cb.data.split(":")
    loop = asyncio.get_running_loop()
    point = locations.get(cb.from_user.id)
    stores = await loop.run_in_executor(
        None, lambda: find_stores(point["lat"], point["lon"])) if point else []
    addr = next((s["address"] for s in stores if s["code"] == code), code)
    locations.set_store(cb.from_user.id, "magnit", code, type_v2, addr)
    await cb.message.edit_text(f"Магнит выбран: <b>{addr}</b>\n"
                               f"Теперь просто отправьте название товара.")
    await cb.answer()

@dp.message(F.text)
async def echo_with_time(message: types.Message):
    res = await getAllDataAsync(message.text, message.from_user.id)
    for i in range(len(res)):
        res_str = "<u><b>"+str(list(res.keys())[i])+"</b></u>\n"
        res_list = list(res.values())[i]
        for j in range(len(res_list)):
            res_str += str(res_list[j][0]) + "\nЦена:" + str(res_list[j][1]) + " руб.\n\n"
        if len(res_str) > 4096:
            for x in range(0, len(res_str), 4096):
                await message.answer(res_str[x:x + 4096], parse_mode="HTML")
        else:
            await message.answer(res_str, parse_mode="HTML")
        #await message.answer(res_str, parse_mode="HTML")
@dp.message(Command("dice"))
async def cmd_dice(message: types.Message):
    await message.answer_dice(emoji="🎲")
# Запуск процесса поллинга новых апдейтов
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())



