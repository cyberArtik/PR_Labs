import os, sys, socket, mimetypes
from urllib.parse import unquote, quote
import threading
import time
from typing import Dict, List

# config
HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "8001"))
ALLOWED_EXTENSIONS = {".html", ".png", ".jpg", ".jpeg", ".pdf"}
MAX_WORKERS = int(os.environ.get("MAX_WORKERS", "16"))
COUNTS: Dict[str, int] = {}
COUNTS_LOCK = threading.Lock()
REQUESTS_PER_SECOND = 100
TIME_WINDOW = 1.0

client_requests: Dict[str, List[float]] = {}
requests_lock = threading.Lock()

# ensure common types exist
mimetypes.init()
mimetypes.add_type("application/pdf", ".pdf")
mimetypes.add_type("image/png", ".png")
mimetypes.add_type("text/html; charset=utf-8", ".html")

def file_size(num_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if num_bytes < 1024.0:
            return f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} TB"

def _bump_count(path_key: str):
    with COUNTS_LOCK:
        current = COUNTS.get(path_key, 0)
        time.sleep(0.1)
        COUNTS[path_key] = current + 1

def respond(conn, status, headers, body):
    head = [f"HTTP/1.1 {status}".encode()]
    for k, v in headers.items():
        head.append(f"{k}: {v}".encode())
    head.append(b"")
    head.append(b"")
    conn.sendall(b"\r\n".join(head) + body)

def _is_subpath(child: str, parent: str) -> bool:
    child_real = os.path.realpath(child)
    parent_real = os.path.realpath(parent)
    try:
        return os.path.commonpath([child_real, parent_real]) == parent_real
    except ValueError:
        return False

def allow_request(ip: str) -> bool:
    now = time.time()
    with requests_lock:
        if ip not in client_requests:
            client_requests[ip] = []
        timestamps = client_requests[ip]
        client_requests[ip] = [t for t in timestamps if now - t < TIME_WINDOW]
        if len(client_requests[ip]) < REQUESTS_PER_SECOND:
            client_requests[ip].append(now)
            return True
        return False

def _respond_429(conn):
    body = b"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
    <title>429 Too Many Requests</title>
    <style>
    *{margin:0;padding:0;box-sizing:border-box}
    body{font-family:'Courier New',monospace;background:#0a0a0a;color:#ff9900;
         display:flex;justify-content:center;align-items:center;height:100vh;text-align:center}
    h1{font-size:80px;margin-bottom:20px;text-shadow:0 0 20px rgba(255,153,0,0.5)}
    p{font-size:20px;margin:10px;color:#666}
    a{color:#ff9900;text-decoration:none;font-weight:bold}
    </style></head><body>
      <div>
        <h1>429</h1>
        <p>Too Many Requests</p>
        <p>Please slow down and try again later.</p>
      </div>
    </body></html>"""
    respond(conn, "429 Too Many Requests",
            {"Content-Type": "text/html; charset=utf-8",
             "Retry-After": "1",
             "Content-Length": str(len(body)), "Connection": "close"}, body)

def _minimal_listing_html(req_path: str, abs_dir: str) -> bytes:
    import datetime as _dt
    try:
        entries = sorted(os.listdir(abs_dir))
    except OSError:
        return b"<html><body><h1>Forbidden</h1></body></html>"

    lines = [
        "<!DOCTYPE html>", "<html lang='en'><head>",
        "<meta charset='utf-8'/>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'/>",
        f"<title>// {req_path}</title>",
        "<style>*{margin:0;padding:0;box-sizing:border-box}",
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
        "</style></head><body><div class='container'>",
        f"<h1>// {req_path}</h1>",
        "<div class='subtitle'>directory listing, implemented by Ilico Artemie (Faf-231)</div>",
    ]

    if req_path != "/":
        parent = req_path.rstrip("/").rsplit("/", 1)[0]
        parent = "/" if not parent else parent + "/"
        lines.append(f"<div class='up'><a href='{quote(parent)}'>&larr; parent directory</a></div>")

    lines.append("<table><thead><tr><th>name</th><th>size</th><th>modified</th></tr></thead><tbody>")

    for name in entries:
        path = os.path.join(abs_dir, name)
        if os.path.isdir(path):
            href = quote(name) + "/"
            size = "—"
            row_class = "dir"
        else:
            href = quote(name)
            size = file_size(os.path.getsize(path))
            row_class = "file"
        mtime = _dt.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
        lines.append(f"<tr><td class='{row_class}'><a href='{href}'>{name}</a></td>"
                     f"<td class='size'>{size}</td><td class='modified'>{mtime}</td></tr>")

    lines.append("</tbody></table></div></body></html>")
    return "\n".join(lines).encode("utf-8")

def _respond_301(conn, location: str):
    body = (f'<html><body>Moved: <a href="{location}">{location}</a></body></html>').encode("utf-8")
    respond(conn, "301 Moved Permanently",
            {"Location": location, "Content-Type": "text/html; charset=utf-8",
             "Content-Length": str(len(body)), "Connection": "close"}, body)

def _respond_404(conn):
    body = b"""
    <html><head><title>404</title>
    <style>*{margin:0;padding:0;box-sizing:border-box}
    body{font-family:'Courier New',monospace;background:#0a0a0a;color:#ff0055;
         text-align:center;padding-top:100px;min-height:100vh}
    h1{font-size:80px;margin-bottom:20px;text-shadow:0 0 20px rgba(255,0,85,0.5)}
    p{font-size:20px;margin:10px;color:#666}
    a{color:#ff0055;text-decoration:none;border:1px solid #ff0055;
      padding:10px 20px;display:inline-block;margin-top:30px;transition:all 0.3s}
    a:hover{background:#ff0055;color:#0a0a0a;box-shadow:0 0 20px rgba(255,0,85,0.5)}
    </style></head>
    <body><h1>404</h1><p>file not found</p><a href='/'>return.home()</a></body></html>
    """
    respond(conn, "404 Not Found", {"Content-Type": "text/html; charset=utf-8",
                                    "Content-Length": str(len(body)), "Connection": "close"}, body)

def _serve_connection(conn: socket.socket, addr, content_dir: str):
    try:
        client_ip = addr[0]
        if not allow_request(client_ip):
            _respond_429(conn)
            return

        time.sleep(0.5)  # simulate work
        data = conn.recv(4096)
        if not data:
            return

        line = data.split(b"\r\n", 1)[0].decode(errors="replace")
        parts = line.split()
        if len(parts) != 3:
            respond(conn, "400 Bad Request", {"Content-Type": "text/plain", "Connection": "close"}, b"Bad Request")
            return

        method, target, version = parts
        if method != "GET":
            respond(conn, "405 Method Not Allowed",
                    {"Allow": "GET", "Content-Type": "text/plain", "Connection": "close"},
                    b"Only GET is allowed")
            return

        target = "/" if not target.startswith("/") else unquote(target)
        _bump_count(target)

        requested_rel = "" if target == "/" else target.lstrip("/")
        requested_abs = os.path.realpath(os.path.join(content_dir, requested_rel))

        if not _is_subpath(requested_abs, content_dir):
            _respond_404(conn)
            return

        if os.path.isdir(requested_abs):
            if not target.endswith("/"):
                _respond_301(conn, target + "/")
                return
            body = _minimal_listing_html(target, requested_abs)
            respond(conn, "200 OK", {"Content-Type": "text/html; charset=utf-8",
                                      "Content-Length": str(len(body)), "Connection": "close"}, body)
            return

        if not os.path.isfile(requested_abs):
            _respond_404(conn)
            return

        ext = os.path.splitext(requested_abs)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            _respond_404(conn)
            return

        mime_type, _ = mimetypes.guess_type(requested_abs)
        if mime_type is None:
            _respond_404(conn)
            return

        with open(requested_abs, "rb") as f:
            body = f.read()
        respond(conn, "200 OK", {"Content-Type": mime_type,
                                  "Content-Length": str(len(body)), "Connection": "close"}, body)
    finally:
        try: conn.close()
        except Exception: pass

def main():
    if len(sys.argv) != 2:
        print("Usage: python server.py <directory>")
        sys.exit(1)

    content_dir = os.path.abspath(sys.argv[1])
    if not os.path.isdir(content_dir):
        print(f"Error: Directory '{content_dir}' does not exist.")
        sys.exit(1)

    print(f"Serving directory (MT - Thread per request): {content_dir}")
    print(f"Server running on: http://0.0.0.0:{PORT}")
    print("Press Ctrl+C to stop")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))
        s.listen()

        try:
            while True:
                conn, addr = s.accept()
                t = threading.Thread(target=_serve_connection, args=(conn, addr, content_dir), daemon=True)
                t.start()
        except KeyboardInterrupt:
            print("\nShutting down server...")
            sys.exit(0)

if __name__ == "__main__":
    main()
