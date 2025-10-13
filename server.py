import os
import sys
import socket
import mimetypes
import datetime
from urllib.parse import unquote, quote
from typing import Optional

# --- BASIC CONFIG ---
PORT = int(os.environ.get("PORT", "8000"))
ALLOWED_EXTENSIONS = {".html", ".png", ".pdf"}

# Ensure some common mime types
mimetypes.init()
mimetypes.add_type("application/pdf", ".pdf")
mimetypes.add_type("image/png", ".png")
mimetypes.add_type("text/html; charset=utf-8", ".html")


# --- HELPERS ---
def human_readable_size(n: int) -> str:
    """Convert bytes to KB/MB/GB for display."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def search_file(base_dir: str, target: str) -> Optional[str]:
    """Look for file recursively starting from base_dir."""
    for dirpath, _, filenames in os.walk(base_dir):
        if target in filenames:
            return os.path.join(dirpath, target)
    return None


def send_response(conn, status: str, headers: dict, body: bytes):
    """Send raw HTTP response."""
    head_lines = [f"HTTP/1.1 {status}".encode()]
    for k, v in headers.items():
        head_lines.append(f"{k}: {v}".encode())
    head_lines.append(b"")
    head_lines.append(b"")
    conn.sendall(b"\r\n".join(head_lines) + body)


def is_inside(child: str, parent: str) -> bool:
    """Ensure no path traversal outside root."""
    child_real = os.path.realpath(child)
    parent_real = os.path.realpath(parent)
    try:
        return os.path.commonpath([child_real, parent_real]) == parent_real
    except ValueError:
        return False


# --- HTML LISTING ---
def directory_listing(req_path: str, abs_dir: str) -> bytes:
    try:
        items = sorted(os.listdir(abs_dir))
    except OSError:
        return b"<html><body><h1>Forbidden</h1></body></html>"

    html = [
        "<!DOCTYPE html>",
        "<html lang='en'>",
        "<head>",
        "<meta charset='utf-8'/>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'/>",
        "<link rel='preconnect' href='https://fonts.googleapis.com'>",
        "<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>",
        "<link href='https://fonts.googleapis.com/css2?family=Rubik:wght@400;700&display=swap' rel='stylesheet'>",
        f"<title>File Browser - {req_path}</title>",
        "<style>",
        "body{margin:0;padding:20px;font-family:'Rubik',sans-serif;background:#FAF6F0;color:#3E2F2F}",
        "h1{font-size:28px;margin-bottom:8px;color:#7A4E48}",
        "table{width:100%;border-collapse:collapse;margin-top:12px;background:white;box-shadow:0 4px 16px rgba(0,0,0,.1)}",
        "th,td{padding:12px;border-bottom:1px solid #EEE}",
        "th{text-align:left;background:#F4E7E0;color:#6E413B}",
        "tr:hover{background:#FBF2EE}",
        "a{text-decoration:none;color:#B84E5E}",
        "a:hover{text-decoration:underline}",
        ".up a::before{content:'⬆  '}",
        ".dir a::before{content:'📁  '}",
        ".file a::before{content:'📄  '}",
        "</style>",
        "</head><body>",
        "<h1>📂 Simple File Browser</h1>",
    ]

    if req_path != "/":
        parent = req_path.rstrip("/").rsplit("/", 1)[0]
        parent = "/" if not parent else parent + "/"
        html.append(f"<div class='up'><a href='{quote(parent)}'>Parent Directory</a></div>")

    html.append("<table><thead><tr><th>Name</th><th>Size</th><th>Modified</th></tr></thead><tbody>")

    for name in items:
        path = os.path.join(abs_dir, name)
        if os.path.isdir(path):
            href = quote(name) + "/"
            size = "—"
            row_class = "dir"
        else:
            href = quote(name)
            size = human_readable_size(os.path.getsize(path))
            row_class = "file"

        mtime = datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
        html.append(
            f"<tr class='{row_class}'><td><a href='{href}'>{name}</a></td>"
            f"<td>{size}</td><td>{mtime}</td></tr>"
        )

    html.append("</tbody></table></body></html>")
    return "\n".join(html).encode("utf-8")


# --- ERROR RESPONSES ---
def respond_301(conn, location: str):
    body = f"<html><body>Moved to <a href='{location}'>{location}</a></body></html>".encode()
    send_response(conn, "301 Moved Permanently", {
        "Location": location,
        "Content-Type": "text/html; charset=utf-8",
        "Content-Length": str(len(body)),
        "Connection": "close",
    }, body)


def respond_404(conn):
    body = b"""
    <html><head><title>404 Not Found</title>
    <style>
    body{background:#FAF6F0;color:#B84E5E;font-family:'Rubik',sans-serif;
         text-align:center;padding-top:100px}
    h1{font-size:80px;margin:0}
    p{font-size:20px}
    a{color:#7A4E48;text-decoration:none}
    a:hover{text-decoration:underline}
    </style></head>
    <body>
      <h1>404</h1>
      <p>File not found</p>
      <p><a href="/">Go Home</a></p>
    </body></html>
    """
    send_response(conn, "404 Not Found", {
        "Content-Type": "text/html; charset=utf-8",
        "Content-Length": str(len(body)),
        "Connection": "close",
    }, body)


# --- MAIN SERVER LOOP ---
def main():
    if len(sys.argv) != 2:
        print(f"Usage: python {sys.argv[0]} <directory>")
        sys.exit(1)

    root = os.path.abspath(sys.argv[1])
    if not os.path.isdir(root):
        print(f"Directory '{root}' not found.")
        sys.exit(1)

    print(f"Serving: {root}")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", PORT))
    s.listen(1)

    print(f"Server running at: http://localhost:{PORT}")
    while True:
        conn, addr = s.accept()
        try:
            request = conn.recv(4096)
            line = request.split(b"\r\n", 1)[0].decode(errors="replace")
            print(f"{addr}: {line}")

            parts = line.split()
            if len(parts) != 3:
                send_response(conn, "400 Bad Request", {"Connection": "close"}, b"Bad Request")
                continue

            method, path, version = parts
            if method != "GET":
                send_response(conn, "405 Method Not Allowed", {"Allow": "GET"}, b"Only GET allowed")
                continue

            if not path.startswith("/"):
                path = "/"
            path = unquote(path)
            rel_path = path.lstrip("/")
            abs_path = os.path.realpath(os.path.join(root, rel_path))

            # Traversal check
            if not is_inside(abs_path, root):
                respond_404(conn)
                continue

            if os.path.isdir(abs_path):
                if not path.endswith("/"):
                    respond_301(conn, path + "/")
                    continue
                body = directory_listing(path, abs_path)
                send_response(conn, "200 OK", {
                    "Content-Type": "text/html; charset=utf-8",
                    "Content-Length": str(len(body)),
                    "Connection": "close"
                }, body)
                continue

            if not os.path.isfile(abs_path):
                filename = os.path.basename(rel_path)
                found = search_file(root, filename)
                if found:
                    abs_path = found
                else:
                    respond_404(conn)
                    continue

            ext = os.path.splitext(abs_path)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                respond_404(conn)
                continue

            mime, _ = mimetypes.guess_type(abs_path)
            if mime is None:
                respond_404(conn)
                continue

            with open(abs_path, "rb") as f:
                content = f.read()

            send_response(conn, "200 OK", {
                "Content-Type": mime,
                "Content-Length": str(len(content)),
                "Connection": "close"
            }, content)
            print(f"Served: {rel_path}")

        except Exception as e:
            print(f"Error: {e}")
        finally:
            conn.close()


if __name__ == "__main__":
    main()
