import ast
import logging
import os

from pymongo import MongoClient
from telethon import TelegramClient

from db_data import to_int, get_data_dict
from log import add_log
from secret import *

usd_dict = {
    "صداقت": "sedaghat",
    "سبزه": "sabze",
    "تهران": "tehran",
    "فردایی": "fardayie",
    "نقدی": "naghdi",
    "بن بست": "bonbast",
    "بن\u200cبست": "bonbast",
}
gold_dict = {
    "اونس طلا": "ounce",
    "مظنه بازار تهران": "tehran_market_price",
    "طلای 18 عیار": "18_karat_gold",
    "سکه قدیم": "old_coin",
    "سکه جدید": "new_coin",
    "نیم سکه": "half_coin",
    "ربع سکه": "quarter_coin",
}
coin_dict = {
    "بیت\u200cکوین": "btc",
    "اتر": "eth",
    "بی\u200cان\u200cبی": "bnb",
    "ماتیک": "pol",
    "فانتوم": "ftm",
    "مونرو": "xmr",
}

# --- Configure logger ---
logging.basicConfig(
    filename=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "scraper.log"
    ),
    level=logging.INFO,  # log level
    format="%(asctime)s - %(levelname)s - %(message)s",
    encoding="utf-8",  # ensure Persian text logs correctly
)
logger = logging.getLogger(__name__)
# --- MongoDB setup ---
mongo_client = MongoClient("mongodb://localhost:27017/")
db = mongo_client["bazarbin_data"]
collection = db["prices"]

# --- Telethon client ---
if PROXY_SERVER and PROXY_PORT:
    client = TelegramClient(
        "scraper", API_ID, API_HASH, proxy=("socks5", PROXY_SERVER, int(PROXY_PORT))
    )
else:
    client = TelegramClient("scraper", API_ID, API_HASH)


async def main():
    await client.start()

    # Get channel entity
    channel = await client.get_entity(CHANNEL_JSON)  # or channel ID

    async for message in client.iter_messages(channel, limit=None):
        msg = message.text
        if not msg:
            logger.info(f"Ignored - {message.id}")
            continue
        if not msg.startswith("{"):
            logger.info(f"Ignored - {message.id}")
            continue

        json_id = str(message.id)
        if collection.find_one({"json_message_id": json_id}, {"_id": 1}):
            logger.info(f"{json_id} - already saved")
            continue

        the_data = ast.literal_eval(msg)
        data_dict = get_json_data(the_data)
        dt = message.date
        start = dt.replace(second=0, microsecond=0)
        end = start.replace(second=59, microsecond=999999)

        # A document for the same minute may already exist:
        # - from this JSON channel -> a distinct post, so insert another one;
        # - from the text channel (has message_id) -> already covered, skip.
        same_minute = list(
            collection.find(
                {"timestamp": {"$gte": start, "$lte": end}},
                {"json_message_id": 1, "message_id": 1},
            )
        )
        if any(doc.get("message_id") for doc in same_minute):
            logger.info(f"{json_id} - covered by text post")
            continue
        if any(doc.get("json_message_id") == json_id for doc in same_minute):
            logger.info(f"{json_id} - already saved")
            continue

        data_dict["json_message_id"] = json_id
        data_dict["timestamp"] = dt
        result = collection.insert_one(data_dict)
        logger.info(f"{json_id} - status={result.acknowledged}")
        print(f"{json_id} - status={result.acknowledged}")

    print("All messages saved to MongoDB.")


def get_json_data(the_data):
    data_dict = get_data_dict()
    data_dict["crypto"] = {}
    for k, v in the_data.items():
        if not isinstance(v, dict):
            continue
        if k == "USD":
            for k1, v1 in v.items():
                if not isinstance(v1, dict):
                    continue
                buy = to_int(v1.get("buy"))
                sell = to_int(v1.get("sell"))
                if "usd" not in data_dict["currency_rates"]:
                    data_dict["currency_rates"]["usd"] = {}
                key = usd_dict.get(k1, k1.strip().lower().replace(" ", "_"))
                data_dict["currency_rates"]["usd"].update(
                    {key: {"buy": buy, "sell": sell}}
                )
        elif k == "USDT":
            for k1, v1 in v.items():
                if not isinstance(v1, dict):
                    continue
                key = k1.strip().lower().replace(" ", "_")
                data_dict["currency_rates"]["usdt"].setdefault(
                    key, {"ask": "", "bid": ""}
                )
                data_dict["currency_rates"]["usdt"][key] = {
                    "ask": to_int(v1.get("sell")),
                    "bid": to_int(v1.get("buy")),
                }
        elif k == "GOLD":
            for k1, v1 in v.items():
                if not isinstance(v1, dict):
                    continue
                price = to_int(str(v1.get("price", "")).replace("$", ""))
                key = gold_dict.get(k1, k1.strip().lower().replace(" ", "_"))
                data_dict["gold_prices"]["tala.ir"].update(
                    {key: {"price": price}}
                )
        elif k == "Cryptocurrency":
            for k1, v1 in v.items():
                if not isinstance(v1, dict):
                    continue
                price = to_int(str(v1.get("price", "")))
                key = coin_dict.get(k1, k1.strip().lower().replace(" ", "_"))
                data_dict["crypto"].update({key: {"price": price}})
    return data_dict


if __name__ == "__main__":
    if not API_ID or not API_HASH:
        raise RuntimeError("API_ID and API_HASH must be set in .env")
    try:
        with client:
            client.loop.run_until_complete(main())
    except Exception as e:
        logger.exception("save_data_json failed")
        add_log(f"save_data_json failed: {e}", is_scraper=True)
        raise
