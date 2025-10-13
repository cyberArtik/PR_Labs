import os
import sys
import socket
from urllib.parse import quote

SAVE_DIR = "./downloads"


def save_to_disk(name: str, content: bytes) -> str:
    os.makedirs(SAVE_DIR, exist_ok=True)
    filename = os.path.basename(name) or "file"
    path = os.path.join(SAVE_DIR, filename)
    with open(path, "wb") as f:
        f.write(content)
    return path


def read_all(sock: socket.socket) -> bytes:
    chunks = []
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        chunks.append(chunk)
    return b"".join(chunks)


def main():
    if len(sys.argv) < 4:
        print(f"Usage: python {sys.argv[0]} <host> <port> <file_or_path>")
        sys.exit(1)

    host = sys.argv[1]
    port = int(sys.argv[2])
    req = sys.argv[3]
    if not req.startswith("/"):
        req = "/" + req

    request = (
        f"GET {quote(req)} HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Connection: close\r\n\r\n"
    ).encode()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((host, port))
        s.sendall(request)
        raw = read_all(s)

    sep = b"\r\n\r\n"
    i = raw.find(sep)
    if i == -1:
        print("Invalid HTTP response")
        sys.exit(1)

    headers_raw = raw[:i]
    body = raw[i + len(sep):]
    header_lines = headers_raw.decode("iso-8859-1").splitlines()
    status = header_lines[0] if header_lines else "HTTP/1.1 ???"
    print(status)

    headers = {}
    for line in header_lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    ctype = headers.get("content-type", "application/octet-stream").lower()

    if not status.startswith("HTTP/1.1 200"):
        try:
            print(body.decode())
        except:
            pass
        return

    if ctype.startswith("text/html"):
        print(body.decode("utf-8", errors="replace"))
    else:
        path = save_to_disk(req, body)
        print(f"Saved to {path}")


if __name__ == "__main__":
    main()
