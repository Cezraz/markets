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

@dp.message(F.text)
async def echo_with_time(message: types.Message):
    res = await getAllDataAsync(message.text)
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



