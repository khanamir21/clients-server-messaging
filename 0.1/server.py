import json
import os
import random
import socket
import threading
import time
from datetime import datetime
from common import send_msg, recv_msg

HOST = "0.0.0.0"
PORT = 9000
DATA_DIR = "data"
CLIENT_DIR = "clients"
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(CLIENT_DIR, exist_ok=True)
clients = {}
clients_lock = threading.Lock()
seq_lock = threading.Lock()


def business_date():
    return datetime.now().strftime("%Y-%m-%d")


# ==========================================================
# DAILY MESSAGE FILE
# ==========================================================
def get_message_file():
    return os.path.join(DATA_DIR, f"{business_date()}.log")


# ==========================================================
# SEQUENCE MANAGEMENT
# ==========================================================
def load_last_sequence():
    filename = get_message_file()
    if not os.path.exists(filename):
        return 0
    last_seq = 0
    with open(filename, "r") as f:
        for line in f:
            try:
                msg = json.loads(line)
                if msg.get("type") == "DATA":
                    last_seq = msg["seq"]
            except Exception:
                pass
    return last_seq


current_seq_date = business_date()
current_seq = load_last_sequence()


def next_sequence():
    global current_seq
    global current_seq_date
    with seq_lock:
        today = business_date()
        #
        # Reset sequence when business day changes
        #
        if today != current_seq_date:
            print(f"Business day changed {current_seq_date} -> {today}")
            current_seq = 0
            current_seq_date = today
        current_seq += 1
        return current_seq


# ==========================================================
# MESSAGE PERSISTENCE
# ==========================================================
def save_message(msg):
    filename = get_message_file()
    with open(filename, "a") as f:
        f.write(json.dumps(msg))
        f.write("\n")


def load_messages_after(last_seq):
    messages = []
    filename = get_message_file()
    if not os.path.exists(filename):
        return messages
    with open(filename, "r") as f:
        for line in f:
            try:
                msg = json.loads(line)
                if msg.get("type") != "DATA":
                    continue
                if msg["seq"] > last_seq:
                    messages.append(msg)
            except Exception:
                pass
    return messages


# ==========================================================
# CLIENT STATE
# ==========================================================
def client_state_file(client_id):
    return os.path.join(CLIENT_DIR, f"{client_id}.json")


def save_client_state(client_id, last_seq, business_date_value):
    state = {
        "client_id": client_id,
        "last_seq": last_seq,
        "business_date": business_date_value,
        "updated": datetime.now().isoformat(),
    }
    with open(client_state_file(client_id), "w") as f:
        json.dump(state, f, indent=2)


# ==========================================================
# SNAPSHOT
# ==========================================================
def build_snapshot():
    #
    # Replace with actual state source
    #
    return {"IBM": 100, "MSFT": 200, "AAPL": 300, "GOOG": 400}


def send_full_load(sock):
    send_msg(sock, {"type": "FULL_LOAD_BEGIN"})
    #
    # Current snapshot
    #
    send_msg(
        sock,
        {
            "type": "SNAPSHOT",
            "snapshot_seq": current_seq,
            "business_date": business_date(),
            "data": build_snapshot(),
        },
    )
    #
    # Replay today's messages
    #
    filename = get_message_file()
    if os.path.exists(filename):
        with open(filename, "r") as f:
            for line in f:
                try:
                    msg = json.loads(line)
                    if msg.get("type") == "DATA":
                        send_msg(sock, msg)
                except:
                    pass
    send_msg(sock, {"type": "FULL_LOAD_END"})


def replay_all_messages(sock):
    filename = get_message_file()
    if not os.path.exists(filename):
        return
    count = 0
    with open(filename, "r") as f:
        for line in f:
            try:
                msg = json.loads(line)
                if msg.get("type") == "DATA":
                    send_msg(sock, msg)
                    count += 1
            except:
                pass
    print(f"Replayed {count} messages")


def send_full_load(sock):
    send_msg(sock, {"type": "FULL_LOAD_BEGIN"})
    send_msg(
        sock,
        {
            "type": "SNAPSHOT",
            "snapshot_seq": current_seq,
            "business_date": business_date(),
            "data": build_snapshot(),
        },
    )
    replay_all_messages(sock)
    send_msg(sock, {"type": "FULL_LOAD_END"})


# ==========================================================
# BROADCAST
# ==========================================================
def broadcast(msg):
    dead_clients = []
    with clients_lock:
        for client_id, sock in clients.items():
            try:
                send_msg(sock, msg)
            except Exception:
                dead_clients.append(client_id)
    for client_id in dead_clients:
        print("Removing dead client:", client_id)
        with clients_lock:
            clients.pop(client_id, None)


# ==========================================================
# HEARTBEAT THREAD
# ==========================================================
def heartbeat_sender():
    while True:
        time.sleep(30)
        heartbeat = {"type": "HEARTBEAT", "timestamp": datetime.now().isoformat()}
        broadcast(heartbeat)


# ==========================================================
# SIMULATOR
# ==========================================================
def simulator():
    symbols = ["IBM", "MSFT", "AAPL", "GOOG"]
    while True:
        time.sleep(5)
        msg = {
            "type": "DATA",
            "seq": next_sequence(),
            "business_date": business_date(),
            "timestamp": datetime.now().isoformat(),
            "symbol": random.choice(symbols),
            "price": random.randint(100, 500),
        }
        save_message(msg)
        print(f"Generated SEQ={msg['seq']} {msg['symbol']} {msg['price']}")
        broadcast(msg)


# ==========================================================
# CLIENT HANDLER
# ==========================================================
def handle_client(sock, addr):
    client_id = "UNKNOWN"
    try:
        print(f"\nClient connected: {addr}")
        hello = recv_msg(sock)
        if not hello:
            return
        client_id = hello["client_id"]
        last_seq = hello["last_seq"]
        client_date = hello["business_date"]
        print(f"Client={client_id} Date={client_date} Seq={last_seq}")
        with clients_lock:
            clients[client_id] = sock
        #
        # Tell client current business date
        #
        send_msg(sock, {"type": "SERVER_STATE", "business_date": business_date()})
        #
        # Wait for FULL_LOAD_REQUEST
        # or RESUME
        #
        request = recv_msg(sock)
        print("HANDSHAKE REQUEST:", request)
        if not request:
            raise RuntimeError("Handshake failed")
        request_type = request["type"]
        #
        # Full load
        #
        if request_type == "FULL_LOAD_REQUEST":
            print(f"{client_id} requested FULL LOAD")
            save_client_state(client_id, 0, business_date())
            send_full_load(sock)
        #
        # Resume
        #
        elif request_type == "RESUME":
            print(f"{client_id} resume from {last_seq}")
            missed = load_messages_after(last_seq)
            print(f"Sending {len(missed)} replay messages")
            for msg in missed:
                send_msg(sock, msg)
        else:
            raise ValueError(f"Unknown request {request_type}")
        #
        # Main loop
        #
        while True:
            msg = recv_msg(sock)
            if not msg:
                break
            msg_type = msg["type"]
            if msg_type == "ACK":
                save_client_state(client_id, msg["seq"], business_date())
            elif msg_type == "HEARTBEAT":
                send_msg(sock, {"type": "HEARTBEAT_ACK"})
    except Exception as ex:
        print(f"Client {client_id} error:", ex)
    finally:
        with clients_lock:
            clients.pop(client_id, None)
        try:
            sock.close()
        except:
            pass
        print(f"Disconnected: {client_id}")


# ==========================================================
# MAIN
# ==========================================================
def main():
    print(f"Today's file: {get_message_file()}")
    print(f"Starting sequence at: {current_seq}")
    threading.Thread(target=simulator, daemon=True).start()
    threading.Thread(target=heartbeat_sender, daemon=True).start()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen()
    print(f"Server listening on {HOST}:{PORT}")
    while True:
        sock, addr = server.accept()
        threading.Thread(target=handle_client, args=(sock, addr), daemon=True).start()


if __name__ == "__main__":
    main()
