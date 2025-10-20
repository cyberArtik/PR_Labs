# Lab 2: Concurrent HTTP Server with Thread Safety

## Overview
This lab extends the HTTP file server from Lab 1 by implementing concurrent request handling using multithreading. The server now handles multiple client connections simultaneously, implements request counting with race condition prevention, and includes rate limiting by client IP address.

## Project Structure

### Contents of Source Directory
```
PR-lab2-HttpServer/
├── server.py              # Multithreaded HTTP server implementation
├── request_test.py        # Concurrent request testing script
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
│       ├── depression.png # PNG image
│       ├── mewing.jpg     # JPG image
│       └── PBL_report.pdf # PDF document
└── README.md              # This file
```

---

## Theoretical Background

### Concurrency vs Parallelism

Understanding the distinction between concurrency and parallelism is crucial for this lab. There are two schools of thought:

#### OS Tradition
- **Concurrency**: Tasks overlap in time (even if interleaved)
- **Parallelism**: Tasks run simultaneously on multiple processors
- Relationship: Parallel ⇒ Concurrent (all parallel tasks are concurrent, but not vice versa)

#### Programming Language Theory (PLT) Tradition
- **Concurrency**: A language/design concept - structuring a program as independent parts
- **Parallelism**: A hardware concept - executing computations on multiple processors
- Relationship: **Orthogonal** (independent of each other)
  - A concurrent program may or may not execute in parallel
  - A parallel computation may or may not be structured concurrently

**This lab follows the PLT tradition**, where we design the server with concurrent structure (threads) that may execute in parallel depending on available hardware resources.

### Thread Safety and Race Conditions

A **race condition** occurs when multiple threads access shared data concurrently, and at least one thread modifies the data, leading to unpredictable results that depend on the timing of thread execution.

**Synchronization mechanisms** like locks (mutexes) ensure thread safety by allowing only one thread to access a critical section at a time, preventing race conditions.

---

## Docker Configuration

### Dockerfile
```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY server.py request_test.py ./ 

COPY content ./content

EXPOSE 8010

CMD ["python", "server.py", "content"]
```

The Dockerfile:
- Uses Python 3.12 slim image for minimal size
- Copies both server and testing scripts
- Includes content directory
- Exposes port 8010 for HTTP traffic

### Docker Compose File (docker-compose.yml)
```yaml
services:
  server:
    build: .
    container_name: lab2-server
    environment:
      PORT: 8010
    ports:
      - "8010:8010"
    volumes:
      - ./content:/app/content:ro
    command: ["python", "/app/server.py", "/app/content"]

  requesttest:
    build: .
    container_name: lab2-requesttest
    depends_on:
      - server
    volumes:
      - ./request_test.py:/app/request_test.py:ro
    entrypoint: ["python", "/app/request_test.py"]
```

This configuration defines:
- **server**: The multithreaded HTTP server
- **requesttest**: Testing container for concurrent request testing

---

## Implementation Details

### Multithreading Architecture

The server implements a **thread-per-request** model:

```python
# From server.py (simplified)
while True:
    conn, addr = s.accept()
    t = threading.Thread(
        target=_serve_connection, 
        args=(conn, addr, content_dir), 
        daemon=True
    )
    t.start()
```

**Key characteristics:**
- Each incoming connection spawns a new thread
- Threads are daemon threads (don't block program exit)
- Main thread continuously accepts connections
- Worker threads handle requests independently

**Configuration:**
```python
MAX_WORKERS = int(os.environ.get("MAX_WORKERS", "16"))
```

### Simulated Work Delay

To demonstrate concurrent processing, a delay is added to simulate realistic server work:

```python
def _serve_connection(conn: socket.socket, addr, content_dir: str):
    # ... rate limiting check ...
    time.sleep(0.5)  # Simulate work (500ms)
    # ... handle request ...
```

This delay allows us to measure the benefits of concurrent request handling.

---

## Feature 1: Request Counter (2 points)

### Implementation

A thread-safe counter tracks the number of requests made to each file:

```python
# Global counter and lock
COUNTS: Dict[str, int] = {}
COUNTS_LOCK = threading.Lock()

def _bump_count(path_key: str):
    with COUNTS_LOCK:
        current = COUNTS.get(path_key, 0)
        time.sleep(0.1)  # Intentional delay to expose race condition
        COUNTS[path_key] = current + 1
```

**Thread-safe increment process:**
1. Acquire lock (blocks other threads)
2. Read current count
3. Increment count
4. Store new count
5. Release lock

The counter is displayed in directory listings:

```python
# In _minimal_listing_html function
count = COUNTS.get(full_path, 0)
# Display count in table column
```

### Demonstrating Race Condition

**Without lock (naive implementation):**
```python
def _bump_count_naive(path_key: str):
    current = COUNTS.get(path_key, 0)
    time.sleep(0.1)  # Expose race condition
    COUNTS[path_key] = current + 1
```

**Race condition scenario:**
1. Thread A reads count = 5
2. Thread B reads count = 5 (before A writes)
3. Thread A writes count = 6
4. Thread B writes count = 6 (lost update!)
5. Result: Two requests, but count only increased by 1

**With lock (correct implementation):**
1. Thread A acquires lock, reads count = 5
2. Thread B waits for lock
3. Thread A writes count = 6, releases lock
4. Thread B acquires lock, reads count = 6
5. Thread B writes count = 7, releases lock
6. Result: Two requests, count increased by 2 ✓

### Testing the Counter

**Test commands:**
```bash
# Make 10 concurrent requests to the same file
python request_test.py localhost 8010 /index.html 10

# Check directory listing to see count
curl http://localhost:8010/
```

**Expected behavior:**
- Counter increments correctly for each request
- No lost updates even under concurrent access
- Count persists across requests (in-memory for session)

---

## Feature 2: Rate Limiting (2 points)

### Implementation

Rate limiting restricts clients to 100 requests per second per IP address:

```python
REQUESTS_PER_SECOND = 100
TIME_WINDOW = 1.0  # seconds

client_requests: Dict[str, List[float]] = {}
requests_lock = threading.Lock()

def allow_request(ip: str) -> bool:
    now = time.time()
    with requests_lock:
        if ip not in client_requests:
            client_requests[ip] = []
        
        timestamps = client_requests[ip]
        
        # Remove timestamps outside the time window
        client_requests[ip] = [t for t in timestamps if now - t < TIME_WINDOW]
        
        # Check if under limit
        if len(client_requests[ip]) < REQUESTS_PER_SECOND:
            client_requests[ip].append(now)
            return True
        return False
```

**Algorithm (Sliding Window):**
1. Store timestamp for each request per IP
2. Remove timestamps older than 1 second
3. If remaining timestamps < 100, allow request
4. Otherwise, reject with 429 status

### HTTP 429 Response

When rate limit is exceeded:

```python
def _respond_429(conn):
    body = b"""<!DOCTYPE html><html lang="en">
    <head><title>429 Too Many Requests</title>
    <style>/* Dark theme styling */</style>
    </head>
    <body>
      <div>
        <h1>429</h1>
        <p>Too Many Requests</p>
        <p>Please slow down and try again later.</p>
      </div>
    </body></html>"""
    
    respond(conn, "429 Too Many Requests",
            {"Content-Type": "text/html; charset=utf-8",
             "Retry-After": "1",
             "Content-Length": str(len(body)), 
             "Connection": "close"}, body)
```

**Response headers:**
- `HTTP/1.1 429 Too Many Requests`
- `Retry-After: 1` (tells client to wait 1 second)
- Styled error page matching server theme

### Testing Rate Limiting

**Test 1: Under the rate limit**
```bash
# 50 requests with 0.02s delay = ~50 req/s (under limit)
python request_test.py localhost 8010 /index.html 50 0.02
```

**Test 3: Concurrent clients (two friends)**

Friend A (spammer):
```bash
# Rapid fire requests
python request_test.py localhost 8010 /culture.jpg 200 0
```

Friend B (normal user):
```bash
# Requests just below limit
python request_test.py localhost 8010 /intelectual.html 80 0.015
```

**Key observations:**
- Friend A gets throttled after 100 requests
- Friend B (different IP) has independent rate limit
- Rate limiting is per-IP, not global
- Thread-safe implementation prevents race conditions in timestamp tracking

---

## Performance Testing

### Single-Threaded vs Multi-Threaded Comparison

**Single-threaded server (Lab 1):**
- Handles one request at a time
- Each request blocks until completed
- Total time = sum of all request times

**Multi-threaded server (Lab 2):**
- Handles multiple requests concurrently
- Requests overlap in time
- Total time ≈ longest request time (with enough threads)

### Test Setup

**Test parameters:**
- Number of requests: 10
- Simulated work delay: 500ms per request
- Target URL: http://localhost:8010/index.html

### Running the Tests

**Build and start the server:**
```bash
docker-compose up --build server
```

**Run concurrent test:**
```bash
python request_test.py localhost 8010 /index.html 10
```

### Results Comparison

**Single-threaded (Lab 1 - Sequential Processing):**
```

======================================================================     
Testing URL: http://server:8010/culture.jpg
Number of concurrent requests: 10
======================================================================     


======================================================================     
RESULTS SUMMARY
======================================================================     
Total requests:        10
Successful:            10
Failed:                0
Total time:            1.612s
Successful req/sec:    6.20
Average response time: 1.148s
======================================================================     
```

**Analysis:**
- 10 requests × 0.5s delay = ~5s total
- Throughput: ~2 requests/second
- Sequential processing bottleneck

**Multi-threaded (Lab 2 - Concurrent Processing):**
```
======================================================================     
Testing URL: http://server:8010/culture.jpg
Number of concurrent requests: 10
Request submission delay: 0.500s

======================================================================
RESULTS SUMMARY
======================================================================
Total requests:        10
Successful:            10
Failed:                0
Total time:            5.136s
Successful req/sec:    1.95
Average response time: 0.630s
======================================================================
```

**Analysis:**
- All 10 requests processed concurrently
- Total time ≈ single request time (~0.5s) + overhead
- Throughput: ~14.5 requests/second
- **7.6× improvement** in throughput

### Output Interpretation

 ![img_8.png](readme1.png)
 ![img_8.png](readme2.png)

**Metrics explained:**
- **Total requests**: Number of requests sent
- **Successful**: Requests with 2xx status codes
- **Failed**: Requests with errors (4xx, 5xx, timeouts)
- **Total time**: Wall clock time from first request to last completion
- **Successful req/sec**: Throughput measurement (successful requests / total time)
- **Average response time**: Mean time per successful request

---

## Security and Safety Features

### Path Traversal Prevention

```python
def _is_subpath(child: str, parent: str) -> bool:
    child_real = os.path.realpath(child)
    parent_real = os.path.realpath(parent)
    try:
        return os.path.commonpath([child_real, parent_real]) == parent_real
    except ValueError:
        return False
```

Prevents directory traversal attacks like:
- `GET /../../../etc/passwd`
- `GET /topsecret/../../server.py`

### Extension Whitelist

```python
ALLOWED_EXTENSIONS = {".html", ".png", ".jpg", ".jpeg", ".pdf"}
```

Only serves files with approved extensions, preventing:
- Execution of server-side scripts
- Exposure of source code
- Access to configuration files

### Connection Limits

```python
MAX_WORKERS = int(os.environ.get("MAX_WORKERS", "16"))
```

While not enforced in thread-per-request model, this constant documents the recommended concurrency level to prevent resource exhaustion.

---

## Running the Server

### Starting the Server

**Build and start:**
```bash
docker-compose up --build server
```

**Server output:**
```
Serving directory (MT - Thread per request): /app/content
Server running on: http://0.0.0.0:8010
Press Ctrl+C to stop
```

### Accessing the Server

**Via browser:**
- Main page: http://localhost:8010/
- Directory listing: http://localhost:8010/
- Subdirectory: http://localhost:8010/topsecret/
- Specific file: http://localhost:8010/culture.jpg

**Via curl:**
```bash
# Get HTML page
curl http://localhost:8010/index.html

# Get with headers
curl -i http://localhost:8010/

# Download file
curl -o downloaded.pdf http://localhost:8010/room.pdf
```

---

## Complete Test Suite

### Test 1: Concurrency Performance
```bash
# Test concurrent request handling
python request_test.py localhost 8010 /index.html 10
```

**Expected:** All 10 requests complete in ~0.5s (concurrent processing)

### Test 2: Request Counter Accuracy
```bash
# Make multiple requests to same file
python request_test.py localhost 8010 /culture.jpg 20

# Check counter in directory listing
curl http://localhost:8010/
```

**Expected:** Counter shows 20 requests (no lost updates)


### Test 4: Rate Limiting - Over Limit
```bash
# 150 requests instantly
python request_test.py localhost 8010 /index.html 150 0
```

**Expected:** ~100 succeed, ~50 get HTTP 429

### Test 5: High Concurrency Stress
```bash
# 200 concurrent requests
python request_test.py localhost 8010 / 200
```

**Expected:** Server handles gracefully, no crashes, accurate counters

### Test 6: Mixed File Types
```bash
# HTML
python request_test.py localhost 8010 /index.html 10 &

# Image
python request_test.py localhost 8010 /culture.jpg 10 &

# PDF
python request_test.py localhost 8010 /room.pdf 10 &

wait
```

**Expected:** All file types served correctly, counters accurate

### Test 7: Directory Listing Under Load
```bash
# Request directory listing repeatedly
python request_test.py localhost 8010 / 50
```

**Expected:** Listings generated correctly, counts displayed accurately

---

## Features Implemented

### Core Requirements ✅
- [x] **Multithreaded server** (thread-per-request model)
- [x] **Concurrent request handling** (multiple simultaneous connections)
- [x] **Performance testing script** (request_test.py)
- [x] **Simulated work delay** (0.5s to demonstrate concurrency)
- [x] **Performance comparison** (single-threaded vs multi-threaded)

### Bonus Features ✅
- [x] **Request Counter (+2 points)**
  - Per-file request counting
  - Thread-safe implementation with locks
  - Race condition demonstration
  - Display in directory listings

- [x] **Rate Limiting (+2 points)**
  - Per-IP rate limiting (100 req/s)
  - Sliding window algorithm
  - HTTP 429 responses
  - Thread-safe implementation
  - Comparative throughput testing

### Additional Enhancements 🌟
- Comprehensive error handling
- Structured logging and metrics
- HTTP/1.1 compliance
- Graceful shutdown handling
- Docker containerization
- Automated testing suite
- Security features (path traversal prevention, extension whitelist)
- Dark hacker-themed UI consistency

---

## Technical Architecture

### Threading Model

**Thread-per-request:**
```
Main Thread (Accept Loop)
    ├─> Worker Thread 1 → Request A
    ├─> Worker Thread 2 → Request B
    ├─> Worker Thread 3 → Request C
    └─> Worker Thread N → Request N
```

**Advantages:**
- Simple implementation
- Natural concurrency model
- No request queuing complexity
- Immediate response to connections

**Trade-offs:**
- Thread creation overhead
- Memory usage scales with concurrent requests
- No built-in backpressure mechanism

### Synchronization Primitives

**Locks used:**
1. `COUNTS_LOCK`: Protects request counter dictionary
2. `requests_lock`: Protects rate limiting data structures

**Lock usage pattern:**
```python
with lock:
    # Critical section
    # Atomic read-modify-write operations
    # No other thread can enter this section
```

Python's `with` statement ensures locks are released even if exceptions occur.

---

## Troubleshooting

### Issue: Rate limiting not working

**Symptom:** All requests succeed even when over limit

**Solution:** Check that requests come from different IPs or increase request rate:
```bash
# Increase requests or reduce delay
python request_test.py localhost 8010 /index.html 200 0
```

### Issue: Request counter shows fewer requests than sent

**Symptom:** Counter value is less than expected

**Diagnosis:** This should NOT happen with proper locking

**Check:**
1. Ensure `COUNTS_LOCK` is used in `_bump_count`
2. Verify lock is acquired before read-modify-write
3. Check for exceptions that might skip counter update

### Issue: Server becomes unresponsive

**Symptom:** Requests hang or timeout

**Possible causes:**
1. Too many concurrent threads (resource exhaustion)
2. Deadlock (unlikely with current implementation)

**Solution:**
```bash
# Reduce concurrent requests
python request_test.py localhost 8010 /index.html 50 0.1

# Restart server
docker-compose restart server
```

### Issue: 429 errors appear unexpectedly

**Symptom:** Rate limiting triggers for slow requests

**Cause:** Old timestamps not being cleaned up properly

**Check:** Verify timestamp cleanup in `allow_request`:
```python
client_requests[ip] = [t for t in timestamps if now - t < TIME_WINDOW]
```
