import argparse
import json
import logging
import os
import socket
import threading
import time
from pathlib import Path
from common import send_msg, recv_msg

# ============================================================
# TRACE LOGGING
# ============================================================
TRACE_LEVEL = 5
logging.addLevelName(TRACE_LEVEL, "TRACE")


def trace(self, message, *args, **kwargs):
    if self.isEnabledFor(TRACE_LEVEL):
        self._log(TRACE_LEVEL, message, args, **kwargs)


logging.Logger.trace = trace


# ============================================================
# ARGUMENTS
# ============================================================
def parse_arguments():
    parser = argparse.ArgumentParser(description="Message Bus Client")
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--server-ip", default="127.0.0.1")
    parser.add_argument("--server-port", type=int, default=9000)
    parser.add_argument(
        "--datadir", default=os.environ.get("MESSAGE_CLIENT_DATA_DIR", "./data/client")
    )
    parser.add_argument("--debug", choices=["info", "debug", "trace"], default="info")
    return parser.parse_args()


ARGS = parse_arguments()
CLIENT_ID = ARGS.client_id
HOST = ARGS.server_ip
PORT = ARGS.server_port
DATA_DIR = ARGS.datadir


# ============================================================
# LOGGING
# ============================================================
def configure_logging(level):
    if level == "trace":
        log_level = TRACE_LEVEL
    elif level == "debug":
        log_level = logging.DEBUG
    else:
        log_level = logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


configure_logging(ARGS.debug)
logger = logging.getLogger("message_client")
# ============================================================
# DIRECTORIES
# ============================================================
Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
STATE_FILE = os.path.join(DATA_DIR, f"{CLIENT_ID}.state")
MESSAGE_LOG_FILE = os.path.join(DATA_DIR, f"{CLIENT_ID}.messages.log")
logger.info("Client ID: %s", CLIENT_ID)
logger.info("Server: %s:%s", HOST, PORT)
logger.info("Data Dir: %s", DATA_DIR)
logger.info("State File: %s", STATE_FILE)
logger.info("Message File: %s", MESSAGE_LOG_FILE)


# ============================================================
# STATE FILE
# ============================================================
def load_state():
    if not os.path.exists(STATE_FILE):
        return {"last_seq": 0, "business_date": ""}
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except Exception as ex:
        logger.error("Unable to read state file: %s", ex)
        return {"last_seq": 0, "business_date": ""}


def save_state(seq, business_date):
    with open(STATE_FILE, "w") as f:
        json.dump({"last_seq": seq, "business_date": business_date}, f, indent=2)


# ============================================================
# MESSAGE FILE
# ============================================================
def clear_message_log():
    logger.info("Clearing message file")
    with open(MESSAGE_LOG_FILE, "w"):
        pass


def append_message(msg):
    with open(MESSAGE_LOG_FILE, "a") as f:
        f.write(json.dumps(msg))
        f.write("\n")


def load_cache_from_file():
    cache = {}
    if not os.path.exists(MESSAGE_LOG_FILE):
        return cache
    count = 0
    with open(MESSAGE_LOG_FILE, "r") as f:
        for line in f:
            try:
                msg = json.loads(line)
                if msg.get("type") == "DATA":
                    cache[msg["symbol"]] = msg["price"]
                    count += 1
            except Exception:
                pass
    logger.info("Loaded %s records from cache file", count)
    return cache


def get_last_message_seq():
    if not os.path.exists(MESSAGE_LOG_FILE):
        return 0
    if os.path.getsize(MESSAGE_LOG_FILE) == 0:
        return 0
    last_seq = 0
    with open(MESSAGE_LOG_FILE, "r") as f:
        for line in f:
            try:
                msg = json.loads(line)
                if msg.get("type") == "DATA":
                    last_seq = msg["seq"]
            except Exception:
                pass
    return last_seq


# ============================================================
# HEARTBEAT
# ============================================================
def heartbeat_thread(sock):
    while True:
        try:
            send_msg(sock, {"type": "HEARTBEAT"})
        except:
            return
        time.sleep(30)


# ============================================================
# HANDSHAKE
# ============================================================
def perform_handshake(sock):

    state = load_state()

    state_seq = state["last_seq"]
    local_date = state["business_date"]

    #
    # Determine cache validity
    #

    message_file_exists = os.path.exists(
        MESSAGE_LOG_FILE
    )

    message_file_size = (
        os.path.getsize(MESSAGE_LOG_FILE)
        if message_file_exists
        else 0
    )

    cache_last_seq = get_last_message_seq()

    logger.info(
        "Startup Validation"
    )

    logger.info(
        "State Seq=%s",
        state_seq
    )

    logger.info(
        "Cache Seq=%s",
        cache_last_seq
    )

    logger.info(
        "Message File Exists=%s",
        message_file_exists
    )

    logger.info(
        "Message File Size=%s",
        message_file_size
    )

    #
    # Send connect
    #

    send_msg(
        sock,
        {
            "type": "CONNECT",
            "client_id": CLIENT_ID,
            "last_seq": state_seq,
            "business_date": local_date
        }
    )

    server_state = recv_msg(sock)

    if not server_state:
        raise RuntimeError(
            "SERVER_STATE not received"
        )

    server_date = (
        server_state["business_date"]
    )

    logger.info(
        "Server Date=%s Local Date=%s",
        server_date,
        local_date
    )

    #
    # VERY IMPORTANT
    #
    # Empty or missing cache file
    # means FULL LOAD
    #

    cache_valid = (
        message_file_exists
        and
        message_file_size > 0
        and
        cache_last_seq > 0
        and
        cache_last_seq == state_seq
    )

    logger.info(
        "Cache Valid=%s",
        cache_valid
    )

    force_full_load = False

    if server_date != local_date:

        logger.info(
            "Business date mismatch"
        )

        force_full_load = True

    if not cache_valid:

        logger.info(
            "Cache invalid"
        )

        force_full_load = True

    #
    # Full load path
    #

    if force_full_load:

        logger.info(
            "FULL LOAD REQUIRED"
        )

        cache_last_seq = 0

        clear_message_log()

        save_state(
            0,
            server_date
        )

        send_msg(
            sock,
            {
                "type":
                    "FULL_LOAD_REQUEST"
            }
        )

        logger.info(
            "FULL_LOAD_REQUEST sent"
        )

    #
    # Resume path
    #

    else:

        logger.info(
            "RESUME mode from seq=%s",
            state_seq
        )

        send_msg(
            sock,
            {
                "type":
                    "RESUME"
            }
        )


# ============================================================
# PROCESS MESSAGE
# ============================================================
def process_snapshot(cache, msg):
    cache.update(msg["data"])
    logger.info("Snapshot received (%s items)", len(msg["data"]))


def process_data(sock, cache, msg):
    logger.trace(json.dumps(msg))
    cache[msg["symbol"]] = msg["price"]
    append_message(msg)
    save_state(msg["seq"], msg["business_date"])
    send_msg(sock, {"type": "ACK", "seq": msg["seq"]})
    logger.info("SEQ=%s SYMBOL=%s PRICE=%s", msg["seq"], msg["symbol"], msg["price"])


# ============================================================
# MAIN
# ============================================================
def main():
    cache = load_cache_from_file()
    while True:
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.connect((HOST, PORT))
            logger.info("Connected to server")
            perform_handshake(sock)
            threading.Thread(target=heartbeat_thread, args=(sock,), daemon=True).start()
            while True:
                msg = recv_msg(sock)
                if not msg:
                    raise ConnectionError("Disconnected")
                msg_type = msg["type"]
                if msg_type == "FULL_LOAD_BEGIN":
                    logger.info("FULL LOAD START")
                    cache.clear()
                elif msg_type == "SNAPSHOT":
                    process_snapshot(cache, msg)
                elif msg_type == "FULL_LOAD_END":
                    logger.info("FULL LOAD END")
                elif msg_type == "DATA":
                    process_data(sock, cache, msg)
                elif msg_type == "HEARTBEAT":
                    logger.debug("Heartbeat received")
                elif msg_type == "HEARTBEAT_ACK":
                    logger.debug("Heartbeat ACK")
        except Exception as ex:
            logger.exception("Connection failure: %s", ex)
            try:
                if sock:
                    sock.close()
            except:
                pass
            logger.info("Reconnect in 5 seconds")
            time.sleep(5)


if __name__ == "__main__":
    main()
