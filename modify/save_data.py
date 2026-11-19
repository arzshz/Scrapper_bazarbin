import logging
import os

from pymongo import MongoClient
from telethon import TelegramClient

from db_data import get_data
from secret import *
from log import add_log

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
    channel = await client.get_entity(CHANNEL_USERNAME)  # or channel ID

    async for message in client.iter_messages(channel, limit=None):
        msg = message.text
        if not msg:
            logger.info(f"Ignored - {message.id}")
            continue
        if not (msg.startswith("دلار (USD)") or msg.startswith("USDT (تتر)")):
            logger.info(f"Ignored - {message.id}")
            continue

        msg_id = str(message.id)

        # Re-running the importer must not create duplicates.
        if collection.find_one({"message_id": msg_id}, {"_id": 1}):
            logger.info(f"{msg_id} - already saved")
            continue

        data_dict = get_data(msg)
        dt = message.date
        start = dt.replace(second=0, microsecond=0)
        end = start.replace(second=59, microsecond=999999)

        # Backfill the message id on a document created from the JSON channel
        # in the same minute, but never overwrite the id of another text post.
        update_result = collection.update_one(
            {
                "timestamp": {"$gte": start, "$lte": end},
                "message_id": {"$exists": False},
            },
            {"$set": {"message_id": msg_id}},
        )

        if update_result.matched_count == 0:
            data_dict["message_id"] = msg_id
            data_dict["timestamp"] = dt
            result = collection.insert_one(data_dict)
            logger.info(f"{msg_id} - status={result.acknowledged}")
            print(f"{msg_id} - status={result.acknowledged}")
        else:
            logger.info(f"{msg_id} - result={update_result.modified_count}")
            print(f"{msg_id} - result={update_result.modified_count}")

    print("All messages saved to MongoDB.")


if __name__ == "__main__":
    if not API_ID or not API_HASH:
        raise RuntimeError("API_ID and API_HASH must be set in .env")
    try:
        with client:
            client.loop.run_until_complete(main())
    except Exception as e:
        logger.exception("save_data failed")
        add_log(f"save_data failed: {e}", is_scraper=True)
        raise
