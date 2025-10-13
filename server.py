import os
import sys
import socket
import mimetypes
import datetime
from urllib.parse import unquote, quote
from typing import Optional

PORT = int(os.environ.get("PORT", "8000"))
ALLOWED_EXTENSIONS = {".html", ".png", ".pdf", ".jpg"}

mimetypes.init()
mimetypes.add_type("application/pdf", ".pdf")
mimetypes.add_type("image/png", ".png")
mimetypes.add_type("image/jpeg", ".jpg")
mimetypes.add_type("text/html; charset=utf-8", ".html")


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
        f"<title>directory: {req_path}</title>",
        "<style>",
        "*{margin:0;padding:0;box-sizing:border-box}",
        "body{font-family:'Courier New',monospace;background:#0a0a0a;color:#00ff41;padding:40px 20px}",
        ".container{max-width:900px;margin:0 auto}",
        "h1{font-size:2rem;font-weight:300;margin-bottom:10px;letter-spacing:2px}",
        ".subtitle{color:#666;font-size:0.9rem;margin-bottom:30px}",
        "table{width:100%;border-collapse:collapse;margin-top:20px}",
        "th,td{padding:15px;text-align:left;border-bottom:1px solid #1a1a1a}",
        "th{color:#00ff41;font-weight:300;letter-spacing:2px;border-bottom:1px solid #00ff41}",
        "tr:hover{background:#0f0f0f}",
        "a{color:#00ff41;text-decoration:none;transition:all 0.3s}",
        "a:hover{color:#fff;text-shadow:0 0 10px rgba(0,255,65,0.5)}",
        ".up{margin:20px 0;padding:10px;border-left:2px solid #666}",
        ".up a{color:#666}",
        ".up a:hover{color:#00ff41}",
        ".dir::before{content:'[DIR] ';margin-right:8px}",
        ".file::before{content:'[FILE] ';margin-right:8px}",
        ".size{color:#666;font-size:0.85rem}",
        ".modified{color:#666;font-size:0.85rem}",
        "</style>",
        "</head><body>",
        "<div class='container'>",
        f"<h1>// {req_path}</h1>",
        "<div class='subtitle'>directory listing, implemented by Ilico Artemie (Faf-231)</div>",
    ]

    if req_path != "/":
        parent = req_path.rstrip("/").rsplit("/", 1)[0]
        parent = "/" if not parent else parent + "/"
        html.append(f"<div class='up'><a href='{quote(parent)}'>&larr; parent directory</a></div>")

    html.append("<table><thead><tr><th>name</th><th>size</th><th>modified</th></tr></thead><tbody>")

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
            f"<tr><td class='{row_class}'><a href='{href}'>{name}</a></td>"
            f"<td class='size'>{size}</td><td class='modified'>{mtime}</td></tr>"
        )

    html.append("</tbody></table></div></body></html>")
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
    body = """
    <html><head><title>404</title>
    <style>
    *{margin:0;padding:0;box-sizing:border-box}
    body{font-family:'Courier New',monospace;background:#0a0a0a;color:#ff0055;
         text-align:center;padding-top:100px;min-height:100vh}
    h1{font-size:80px;margin-bottom:20px;text-shadow:0 0 20px rgba(255,0,85,0.5)}
    p{font-size:20px;margin:10px;color:#666}
    a{color:#ff0055;text-decoration:none;border:1px solid #ff0055;
      padding:10px 20px;display:inline-block;margin-top:30px;transition:all 0.3s}
    a:hover{background:#ff0055;color:#0a0a0a;box-shadow:0 0 20px rgba(255,0,85,0.5)}
    </style></head>
    <body>
      <h1>404</h1>
      <p>file not found</p>
      <a href="/">return.home()</a>
    </body></html>
    """.encode('utf-8')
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