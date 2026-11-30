import json
import struct


def send_msg(sock, msg):
    data = json.dumps(msg).encode("utf-8")

    header = struct.pack(">I", len(data))

    sock.sendall(header)
    sock.sendall(data)


def recv_exact(sock, n):
    data = b""

    while len(data) < n:
        chunk = sock.recv(n - len(data))

        if not chunk:
            return None

        data += chunk

    return data


def recv_msg(sock):
    header = recv_exact(sock, 4)

    if not header:
        return None

    msg_len = struct.unpack(">I", header)[0]

    body = recv_exact(sock, msg_len)

    if not body:
        return None

    return json.loads(body.decode("utf-8"))
