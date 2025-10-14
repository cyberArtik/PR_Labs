# Lab 1: HTTP File Server with TCP Sockets

## Overview
This lab implements a simple HTTP file server using TCP sockets in Python, similar to Python's built-in `http.server`. The server handles HTTP requests, serves files from a specified directory, and includes support for directory listings and a custom HTTP client.

## Project Structure

### Contents of Source Directory
The project directory contains all necessary files for running the HTTP server and client:

```
PR-lab1-HttpServer/
├── server.py              # HTTP server implementation
├── client.py              # Custom HTTP client
├── Dockerfile             # Docker container configuration
├── docker-compose.yml     # Docker Compose orchestration
├── content/               # Directory served by the server
│   ├── index.html         # Main landing page
│   ├── intelectual.html   # Secondary page
│   ├── culture.jpg        # Image file
│   ├── BlueAndRed.pdf     # PDF document
│   ├── my-net-report.pdf  # PDF document
│   ├── room.pdf           # PDF document
│   └── topsecret/         # Subdirectory
│       ├── fact.html      # Secret page
│       ├── pumpkin.png    # PNG image
│       └── mewing.jpg     # JPG image
├── downloads/             # Client download destination
└── README.md              # This file
```

![Project structure](Readme_src/structure.png)

---

## Docker Configuration

### Docker Compose File (docker-compose.yml)
```yaml
services:
  server:
    build: .
    container_name: my-pr-server
    environment:
      PORT: 8000
    ports:
      - "8000:8000"
    volumes:
      - ./content:/app/content:ro
      - ./server.py:/app/server.py:ro
    command: ["python", "server.py", "content"]
    stdin_open: true
    tty: true

  client:
    build: .
    container_name: my-pr-client
    entrypoint: ["python", "client.py"]
    volumes:
      - ./downloads:/app/downloads
      - ./client.py:/app/client.py:ro
    network_mode: "service:server"
    depends_on:
      - server
```

This configuration defines two services:
- **server**: Builds the container, maps port 8000, and mounts the content directory
- **client**: Uses the same image, shares the server's network, and mounts the downloads directory

### Dockerfile
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY server.py client.py ./
EXPOSE 8000
```

The Dockerfile uses Python 3.12 slim image to keep the container size minimal. It sets up the working directory, copies the server and client scripts, and exposes port 8000 for HTTP traffic.

---

## Running the Server

### Starting the Container
The server is started using Docker Compose with the build flag:

```bash
docker-compose up --build server
```

![Starting the server](Readme_src/server-start.png)

This command:
- Builds the Docker image from the Dockerfile
- Creates and starts the container
- Maps port 8000 to the host machine
- Displays server logs in the terminal

### Server Command with Directory Argument
Inside the container, the server runs with:

```bash
python server.py content
```

The `content` parameter specifies which directory's contents should be served. The server reads this directory and makes its contents available via HTTP requests.

### Served Directory Contents
The served directory contains various file types that demonstrate the server's capabilities:

![Contents of served directory](Readme_src/content-directory.png)

The directory includes:
- **HTML files** that can be rendered in browsers
- **PNG and JPG images** that can be displayed directly or embedded in HTML pages
- **PDF documents** that open in the browser's PDF viewer
- **Subdirectories** that generate directory listing pages

---

## HTTP Request Handling

### 404 Not Found - Inexistent File
When requesting a file that doesn't exist, the server returns an HTTP 404 status code:

![404 Error Page](Readme_src/404-error.png)

The server checks if the requested file exists in the served directory. If not found, it returns a 404 status with appropriate headers and displays a user-friendly error message with a dark hacker-themed design.

### HTML File with Embedded Image
The server successfully serves HTML files and resolves relative image paths:

![HTML Page with Image - Main](Readme_src/index-page.png)

When an HTML file is requested:
1. The server parses the HTTP GET request
2. Reads the file from disk
3. Returns it with `Content-Type: text/html` header
4. The browser renders the HTML and makes subsequent requests for embedded resources
5. The server handles image requests separately with the proper MIME type

The main page features a dark hacker aesthetic with:
- Terminal green (#00ff41) color scheme
- Monospace font for authentic code/terminal feel
- HTTP fun fact about status code 418
- Links to all available documents and subdirectories

### PDF File
PDF files are served with the correct content type, allowing browsers to display them inline:

![PDF File Display](Readme_src/pdf-display.png)

The server:
- Sets `Content-Type: application/pdf` header
- Reads the file in binary mode
- Sends the content in the response body
- The browser's built-in PDF viewer renders the document

### PNG/JPG Image File
Image files are served directly with appropriate headers:

![Image Display](Readme_src/image-display.png)

For image files, the server:
- Sets `Content-Type: image/png` or `image/jpeg` header
- Reads the image in binary mode
- Sends it to the browser for display

---

## Custom HTTP Client Implementation

### Running the Client
The custom HTTP client is invoked with the following command syntax:

```bash
docker-compose run --rm client HOST PORT URL_PATH
```

Example commands:
```bash
# Download HTML file (prints to console)
docker-compose run --rm client localhost 8000 /

# Download PDF file
docker-compose run --rm client localhost 8000 /BlueAndRed.pdf

# Download image from subdirectory
docker-compose run --rm client localhost 8000 /topsecret/pumpkin.png
```

### Client Execution and Output
![Client command execution](screenshots/downloaded.png)

The client:
1. Establishes a TCP connection to the server
2. Sends a properly formatted HTTP GET request
3. Receives and parses the HTTP response
4. Handles different content types appropriately:
   - **HTML content**: Prints the response body to the console
   - **Binary files (PNG, PDF, JPG)**: Saves to the downloads directory
5. Displays download progress and confirmation messages

### Downloaded Files Result
After execution, the client successfully downloads files to the specified directory:

![Downloaded files](Readme_src/downloads-folder.png)

The client:
- Preserves original filenames
- Handles binary file transfers correctly
- Creates the save directory if it doesn't exist
- Provides feedback on successful downloads

---

## Directory Listing Feature

### Main Directory Listing
When a directory path is requested, the server generates an HTML page displaying the directory contents:

![Main directory listing](Readme_src/intelectual.png)

The generated page:
- Lists all files and subdirectories with sizes and modification dates
- Each entry is a clickable link for navigation or download
- Uses dark hacker theme matching the main site design
- Shows `[DIR]` and `[FILE]` prefixes for clarity
- Displays human-readable file sizes (B, KB, MB, GB)

### Subdirectory Listing
The server handles nested directories, allowing users to browse subdirectories:

The implementation:
- Maintains proper path resolution through nested directories
- Preserves parent directory links for easy navigation
- Handles relative paths in hyperlinks correctly
- Supports unlimited nesting depth
- Consistent dark theme across all directory listings

### Secret Directory Content
The `topsecret/` subdirectory contains a special page with red/pink hacker theme:

![Secret page](Readme_src/topsecret-page.png)

This demonstrates:
- Custom HTML pages in subdirectories
- Image embedding from the same directory
- Different color scheme (red/pink) for restricted areas
- Links to other images and navigation

---

## Features Implemented

### Required Features ✅
- [x] HTTP server using TCP sockets
- [x] Parse HTTP requests and generate responses
- [x] Support for HTML, PNG, and PDF file types
- [x] 404 error handling for missing files
- [x] Docker Compose configuration
- [x] Serve files from command-line specified directory

### Bonus Features ✅
- [x] **HTTP Client Implementation (+2 points)**
  - Command-line URL fetching
  - HTML printing to console
  - Binary file downloads (PNG, PDF, JPG)
  - Proper directory structure for downloads

- [x] **Directory Listing (+2 points)**
  - Auto-generated HTML for directories
  - File sizes and modification dates
  - Clickable navigation links
  - Parent directory support
  - Dark hacker-themed design

- [x] **Nested Directory Support**
  - Browse subdirectories recursively
  - Proper path resolution
  - Directory listing generation at any depth

### Additional Enhancements 🌟
- Dark hacker aesthetic design (terminal green theme)
- Responsive HTML pages with custom CSS
- HTTP fun facts and educational content
- Secret area with alternative red theme
- Support for JPG images in addition to PNG
- Secure path traversal prevention
- Human-readable file sizes in listings

---

## Technical Implementation Details

### Server Features
- **Protocol**: HTTP/1.1 over TCP sockets
- **Port**: 8000 (configurable via environment variable)
- **Request Method**: GET only
- **Response Codes**: 200 OK, 301 Moved Permanently, 404 Not Found, 400 Bad Request, 405 Method Not Allowed
- **MIME Types**: text/html, image/png, image/jpeg, application/pdf
- **Security**: Path traversal protection, extension whitelist

### Client Features
- **Connection**: TCP socket to specified host:port
- **Request Format**: HTTP/1.1 GET requests
- **Response Parsing**: Headers and body separation
- **Content Handling**: 
  - HTML: Print to stdout
  - Binary: Save to disk
- **Error Handling**: Invalid responses, connection failures

---

## Testing the Server

### Browser Tests
1. **Main page**: http://localhost:8000/
2. **HTML with image**: http://localhost:8000/index.html
3. **Intellectual page**: http://localhost:8000/intelectual.html
4. **PDF file**: http://localhost:8000/BlueAndRed.pdf
5. **Image file**: http://localhost:8000/culture.jpg
6. **404 error**: http://localhost:8000/nonexistent.txt
7. **Directory listing**: http://localhost:8000/topsecret/
8. **Secret page**: http://localhost:8000/topsecret/fact.html

### Client Tests
```bash
# HTML content
docker-compose run --rm client localhost 8000 /

# PDF download
docker-compose run --rm client localhost 8000 /BlueAndRed.pdf

# Image download
docker-compose run --rm client localhost 8000 /culture.jpg

# Subdirectory file
docker-compose run --rm client localhost 8000 /topsecret/pumpkin.png

# Directory listing
docker-compose run --rm client localhost 8000 /topsecret/
```

---

## Author Information
- **Name**: Ilico Artemie
- **Group**: FAF-231
- **Lab**: PR Laboratory Work 1


## Cleanup

To stop and remove containers:
```bash
docker-compose down
```

To remove downloaded files:
```bash
rm -rf downloads/*
```

---

## Conclusion

This laboratory work successfully demonstrates:
- Understanding of HTTP protocol fundamentals
- TCP socket programming in Python
- Request/response cycle implementation
- File I/O and MIME type handling
- Directory traversal and listing generation
- Client-server architecture
- Containerization with Docker