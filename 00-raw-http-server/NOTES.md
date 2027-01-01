# Component 0: Raw HTTP server

An HTTP server built from raw Python and a `socket`, then compared with `http.server`
and Uvicorn to see how each one hides the raw bytes. The hand-written server is
[`servers/raw_server.py`](servers/raw_server.py).

## The short version

- HTTP is text with rules, sent as raw bytes over a TCP stream.
- `\r\n\r\n` ends the head. `Content-Length` says how many body bytes follow. Without
  these, the reader cannot know where a message stops.
- One `recv()` may return only part of a request, so keep reading in a loop.
- `recv()` returning `b''` means the client has closed its side. Stop reading.
- Check the path first (404), then the method (405).
- One thread per client stops a slow client from blocking the others. Timeouts stop
  slow clients from using up all the threads.
- Never trust the client to finish, to send a sane amount, or to read your reply.

## 1. Sockets

A **socket** is an endpoint for two-way communication between two programs, on one
machine or across a network. To the operating system it is a file-like object (a file
descriptor) managed by the kernel. The **IP address** finds the machine and the **port**
finds the process. The socket hides packet framing, routing and buffering, so sending
bytes over a network feels much like writing to a local file.

| Call | What it does |
|---|---|
| `listen()` | Marks the socket as a passive listener with a limited accept queue. The kernel completes TCP handshakes in the background. The queue size (backlog) can be passed in, or Python picks one (`128`). |
| `accept()` | Blocks until a completed connection is in the queue, then returns `(client_socket, client_address)`. This is a new socket for that one client. The original keeps listening. |
| `recv()` | Takes raw bytes out of the server's kernel **receive buffer**. |
| `sendall()` | Copies raw bytes into the server's kernel **send buffer**. TCP/IP carries them to the client's receive buffer. |

## 2. First contact: connection reset

The first version only slept (`time.sleep(10)`) and never accepted the connection.
`curl -v http://localhost:8080/` showed:

```
- IPv6: ::1
- IPv4: 127.0.0.1
- connect to ::1 port 8080 from ::1 port 33352 failed: Connection refused
- Established connection to localhost (127.0.0.1 port 8080) from 127.0.0.1 port 43700
> GET / HTTP/1.1
> Host: localhost:8080
> User-Agent: curl/8.18.0
> Accept: */*
- Request completely sent off
- Recv failure: Connection reset by peer
curl: (56) Recv failure: Connection reset by peer
```

1. `-v` makes curl verbose.
2. `localhost` resolved to both IPv6 (`::1`) and IPv4 (`127.0.0.1`).
3. IPv6 was tried first and refused, because the server uses `AF_INET` (IPv4 only).
4. The IPv4 handshake succeeded, and curl wrote its request into the stream.
5. The script then ended, and Linux closed the socket. That is the reset.

The fix is to `accept()` the client, `recv()` its request and `sendall()` a reply:

```python
conn, addr = s.accept()
request = conn.recv(1024)
print(request)
conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\nOK\r\n')
conn.close()
```

## 3. "Address already in use"

Running the server again straight away failed in `s.bind(('0.0.0.0', 8080))`:

```
OSError: [Errno 98] Address already in use
```

The side that closes first has to wait. Here that is the server:

```
Server --- FIN ---> Client
Server <--- ACK --- Client
Server <--- FIN --- Client
Server --- ACK ---> Client      server now sits in TIME_WAIT
```

It waits in case that last ACK is lost and the client resends its FIN, and to let stray
packets arrive.

**Fix:** use `setsockopt` to set `SO_REUSEADDR` to 1 at the `SOL_SOCKET` level, before
calling `bind()`.

**It does not remove `TIME_WAIT`.** It only lets `bind()` succeed while the old
connection is still waiting. To see this, start the server, curl it, start it again, and
run `ss -tan | grep 8080`. Two sockets show up, and the old one is in `TIME-WAIT`.

## 4. What a request looks like

`curl -v http://localhost:8080/hello` arrives as:

```
b'GET /hello HTTP/1.1\r\nHost: localhost:8080\r\nUser-Agent: curl/8.18.0\r\nAccept: */*\r\n\r\n'
```

- The **request line** ends at the first `\r\n`. Its two spaces separate the method, the
  path and the HTTP version.
- The **headers** run from there to `\r\n\r\n`.
- Everything after that is the **body**.

```python
# Divide the request into head and body
head, sep, body = request.partition(b'\r\n\r\n')

# Divide the head into different lines
lines = head.split(b'\r\n')

# Get the method, path and version
request_line = lines[0].split(b' ')
```

An empty `sep` means the client has not finished sending the head yet.

### Why headers matter

A response is just bytes in a stream, and headers tell the client how to read them.
`Content-Length: 4` means "read exactly 4 bytes after `\r\n\r\n`".

If the body is really 6 bytes, the client still reads 4. The other 2 stay in the
**client's** TCP receive buffer. Sending the next request is fine, but when the next
response comes, the client expects `HTTP/1.1` and finds those 2 stale bytes first. That
is a parse error.

## 5. Reading the whole request

TCP is a stream, so one `recv()` may return only part of a request. Keep calling it
until two boundaries are reached:

1. **The end of the head:** the first `\r\n\r\n`.
2. **The end of the body:** given by `Content-Length`. With no `Content-Length` (and no
   `Transfer-Encoding`, used when the length is not known beforehand), there is no body
   and the first boundary is enough.

How much body is left to read:

```
body starts at (A)     = head_boundary_index + 4
body already read (B)  = request_size - A
body still to read (C) = content_length - B
```

A second `recv()` loop then reads those C bytes.

**If `recv()` returns `b''`**, the client has closed its side and sent its FIN. To avoid
an endless loop that burns CPU:

1. Leave the loop. In this server it is a `return`, with no response sent.
2. Close the server's side of the socket.
3. Throw away the partial request.

### Heads that never end

A client could send gigabytes of header bytes and never send `\r\n\r\n`. This is a
denial of service (DoS) attack. The server caps the head at `MAX_HEAD_LENGTH` (`8192`
bytes, 8 KB), replies `431 Request Header Fields Too Large` and closes the connection.

**The 431 can get lost.** Say `nc` sends 20 KB. The server reads 8 KB, sends the 431 and
closes with 12 KB still unread. Because of those unread bytes, the kernel sends a `RST`
instead of a polite FIN. If the `RST` arrives before the client has read the 431, the
client's kernel wipes it.

Modern servers avoid this with a **TCP half-close** (lingering close): send the 431, send
a FIN on the write side (`SHUT_WR`), drain the incoming data briefly, then close.

## 6. Routing and status codes

Routing means choosing the response from the path. Here it is a plain if-else. The
checks run in this order:

| Check | If it fails |
|---|---|
| Does the request line have exactly 3 parts? | `400 Bad Request` |
| Does the path exist? | `404 Not Found` |
| Is the method allowed on that path? | `405 Method Not Allowed`, with an `Allow: GET` header saying what would work |

When the path does not exist **and** the method is unsupported, the answer is 404. Check
that the resource exists before asking what may be done to it.

Real HTTP parsers check far more than 3 parts. This one gate was enough here.

Building each response by hand got tedious, so `send_response()` in `raw_server.py` does
it for any status code. It takes a shallow copy of the headers it is given, so the
caller's dict is not changed.

### Testing with netcat

curl only sends well-formed requests, so a 400 needs `nc`:

```bash
printf 'GARBAGE\r\n\r\n' | nc localhost 8080                    # 400
printf 'GET /hello HTTP/1.1\r\n\r\n' | nc localhost 8080        # 200
printf 'DELETE /hello HTTP/1.1\r\n\r\n' | nc localhost 8080     # 405
printf 'DELETE /nope HTTP/1.1\r\n\r\n' | nc localhost 8080      # 404
```

## 7. Serving many clients: threads

The code has two parts: one sets up the server, the other handles a single client. Put
the second in its own function and call it in a `while` loop, and the server stays up.

**The bank teller.** Without threads, the server is one teller with one queue. If the
customer at the front freezes, nobody behind them is served. With threads, the main loop
is a receptionist: each `accept()` hands the client to a new teller of their own.

**Daemon threads.** `daemon=True` marks a thread as expendable. When the main thread
exits, daemon threads are killed without waiting, so Ctrl+C stops the server even if a
thread is hanging. The price is abrupt: their `except` and `finally` blocks do not run,
and requests in progress are dropped.

With `daemon=False` the program waits for its threads. That is the safer default when a
thread might be halfway through writing a file, but then `IDLE_TIMEOUT` and
`MAX_REQUEST_TIME` matter even more. In the standard library, `ThreadingMixIn` defaults
to `False`, while `ThreadingHTTPServer` sets it to `True`.

## 8. Slow clients: timeouts

A hanging thread no longer blocks the others, but each one costs memory and a file
descriptor. In a **Slowloris** attack, thousands of clients send their requests as slowly
as possible until the server runs out of threads, RAM and file descriptors, and real
users cannot connect. This is also a DoS.

| Timeout | Limits | Stops | Misses on its own |
|---|---|---|---|
| Idle timeout, `settimeout(IDLE_TIMEOUT)` | One blocking `recv()` or `sendall()` | Clients that go silent | A client that sends 1 byte every `IDLE_TIMEOUT - 1` seconds |
| Total request deadline, `MAX_REQUEST_TIME` | The whole request | That slow drip | |

If either runs out while reading, reply `408 Request Timeout` with `Connection: close`, so
the client knows the connection is about to end.

### The zero timeout trap

Before each `recv()`, work out `remaining = deadline - time.monotonic()`. If
`remaining <= 0`, raise `TimeoutError` yourself. Otherwise pass
`min(IDLE_TIMEOUT, remaining)` to `settimeout()`.

The check is needed because `settimeout(0)` does not mean "wait zero seconds". It is the
same as `setblocking(False)`, so an empty buffer raises `BlockingIOError`
(`Resource temporarily unavailable`). A negative value raises `ValueError`. Both would
skip `except TimeoutError`, land in `except Exception`, and send a 500 instead of a 408.

### Clients that will not read

`sendall()` can time out too. This is a **slow-read** attack:

1. The client never calls `recv()`, so its receive buffer (`SO_RCVBUF`) fills up.
2. Its kernel advertises a TCP window of 0, meaning "send no more".
3. The server's send buffer (`SO_SNDBUF`) fills up, and `sendall()` blocks.

**Do not send a 408 here.** A 408 means the *request* did not arrive in time. By now a
`200 OK` and part of the body are already on the wire, so a 408 would corrupt that
response or block on the same full buffer. `http.server` logs the timeout, sets
`close_connection = True` and closes the socket.

**Seeing it happen.** With the server and [`slow_reader.py`](scripts/slow_reader.py)
running, `ss -tn | grep 8080` showed a 3 MB `/echo` response stuck halfway:

| Socket | Recv-Q | Send-Q | Meaning |
|---|---|---|---|
| Client (`52924` to `8080`) | 128000 | 0 | It sent its whole 3 MB request, but is not reading the reply. Its buffer is full at about 128 KB, the kernel's initial size (`tcp_rmem`). |
| Server (`8080` to `52924`) | 0 | 2506240 | It read the whole request. About 2.51 MB of the 3.14 MB response is waiting, and the thread is stuck inside `sendall()`. |

## 9. Compared with `http.server`

- It sends `Content-type: text/html`. It was made for people browsing files, not for
  APIs. JSON only came into use later, in the 2000s.
- It replies with HTTP/1.0 by default, even to an HTTP/1.1 request. The two sides do not
  have to match, and some old servers still depend on this.
- HTTP/1.0 closes the connection after each response by default, so it does not need a
  `Connection: close` header.

*This table was made with the help of AI.*

| Part | `raw_server.py` | Standard library |
|---|---|---|
| Accept loop | `while True:` around `accept()` | `BaseServer.serve_forever()` (a `selectors` poll, then `get_request()`) |
| Thread per connection | `threading.Thread(target=handle_connection, daemon=True)` | `http.server.ThreadingHTTPServer` (`process_request_thread()`, `daemon_threads = True`) |
| Reading the head | `recv()` loop up to `HEAD_BOUNDARY`, capped by `MAX_HEAD_LENGTH` | `handle_one_request()` reads the request line with `self.rfile.readline(65537)`, then `parse_request()` calls `http.client.parse_headers()` |
| Sending a response | `send_response()`, then `sendall()` | `send_response()`, `send_header()`, `end_headers()`, `self.wfile.write()` |
| Timeouts | `settimeout(IDLE_TIMEOUT)`, and `recv_with_deadline()` for `MAX_REQUEST_TIME`. Sends a 408. `ResponseWriteTimeout` covers writes. | `BaseHTTPRequestHandler.timeout`, applied in `setup()`. Closes silently, with no 408. |
| Errors in a handler | `handle_connection()` logs `traceback.print_exc()` and sends a 500 | `BaseServer.handle_error()` prints the traceback to `stderr` and closes, with no 500 |

## 10. Uvicorn and ASGI

With Uvicorn, the socket work disappears. An ASGI app is one `async` function that
Uvicorn calls for each request, with three arguments:

- `scope`: the request, already parsed (method, path, headers)
- `receive`: await it to get the body
- `send`: await it to reply

[`servers/asgi_app.py`](servers/asgi_app.py) sends a `200 OK` this way. To run it from
the `servers/` folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install uvicorn
uvicorn asgi_app:app
```

To save the installed packages to one file:

```bash
python3 -m pip freeze > requirements.txt
```

---

Polished on 2027-01-02. The original notes: `git show 516ef62:00-raw-http-server/NOTES.md`
