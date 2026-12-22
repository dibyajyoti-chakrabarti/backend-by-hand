A **socket** is a software endpoint that enables bidirectional communication between two programs—either on the same machine or across a network. At the operating system level, it acts as a file-like interface (a file descriptor) managed by the kernel, bridging your application code with the underlying network stack (such as TCP/IP or UDP). Identified by the combination of an **IP address** (which finds the machine) and a **port number** (which routes data to the specific process), a socket abstracts away the low-level mechanics of packet framing, routing, and buffering, allowing a program to send and receive raw bytes over a network much like reading from or writing to a local file.

In this component, we'll be creating a HTTP server from scratch using sockets and raw python. We'll then start using modern practices like `http.server`, `Uvicorn` and `FastAPI` and see how sending and receiving of raw bytes of data is abstracted from the developer and the end-user.

`listen()` tells the OS kernel to mark the bound socket as a passive listener and allocate a bounded accept queue so the kernel can complete incoming TCP 3-way handshakes in the background until `accept()` dequeues them. You can set the backlog yourself by passing an argument to `listen()` or leave it blank and python picks an appropriate number `128` by itself.

`accept()` blocks until a completed TCP handshake arrives in the listening socket's accept queue, dequeues the first one, and returns a `(client_socket, client_address)` tuple—giving you a brand-new dedicated socket for talking to that specific client while the original `server_socket` stays free to keep listening.

There exists a line in `raw_server.py`, where we do `time.sleep(10)`, we also tried to curl the socket and got the following output:

The command that we ran:
`curl -v http://localhost:8080/ `

The output we got
``` 
- Host localhost:8080 was resolved.
- IPv6: ::1
- IPv4: 127.0.0.1
- Trying [::1]:8080...
- connect to ::1 port 8080 from ::1 port 33352 failed: Connection refused
- Trying 127.0.0.1:8080...
- Established connection to localhost (127.0.0.1 port 8080) from 127.0.0.1 port 43700
- using HTTP/1.x
> GET / HTTP/1.1
> Host: localhost:8080
> User-Agent: curl/8.18.0
> Accept: */*
>
- Request completely sent off
- Recv failure: Connection reset by peer
- closing connection #0
curl: (56) Recv failure: Connection reset by peer
```

Let's understand this response and why we got this:

1. The `-v` in the curl is for the response to be `verbose`.
2. The DNS resolves to both IPv4 (127.0.0.1) and IPv6 (::1)
2. IPv6 was tried first and refused because we're using AF_INET
3. The TCP handshake for IPv4 was successful (fallback to 127.0.0.1- local computer)
4. curl writes the raw HTTP request bytes into TCP stream in the `GET / HTTP/1.1` part.
5. The failure occurs because the script ends- making the program exit and Linux closes the socket.

To fix this issue, we're going to explicitly `accept()` requests from a clint, `rescv()` the request and finally `sendall()` an appropriate response as seen below.

Every application has both a send and a receive buffer and all python operations like `recv()` and `sendall()` directly work with these buffers.

1. `recv()` extracts raw bytes of data directly from the kernel's (server) receive buffer.
2. `sendall()` sends raw bytes of data from the server's userspace to the server's send buffer from where it reaches the client's receive buffer via `TCP/IP`.

```
conn, addr = s.accept()
request=conn.recv(1024)
print(request)
conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\nOK\r\n')
conn.close()
```

But even after the script has run successfully and exited, a second immediate run gives the following error:

```
python3 raw_server.py
Traceback (most recent call last):
  File "/mnt/d/projects/backend-by-hand/Raw HTTP server/raw_server.py", line 14, in <module>
    s.bind(('0.0.0.0', 8080))
    ~~~~~~^^^^^^^^^^^^^^^^^^^
OSError: [Errno 98] Address already in use
```

When your server closes the connection `conn.close()` before the client, the server `raw_server.py` sends a FIN to the client `curl` to which the client send an ACK packet back acknowledging the FIN from the server and then it's own FIN to stop sending packets from client side. The server sends a final ACK packet back to the client on receiving this and enteres a `TIME_WAIT` state. Thus, the server waits in case the final ACK is lost and the client has to resend its FIN packet. The other reason for this state is to wait for stray packets that are yet to be received.

So what do we do to fix it? The idea is to flip a socket option flag. using the `setsockopt` method, we can flip the flag of `SO_REUSEADDR` to 1 in the `SOL_SOCKET` socket level. This only lets the `bind()` succeed while the connection is still waiting. Remember to do this before the socket object is bound to a port using `bind()`.

Try an exercise:
1. Start the server and curl it in another terminal.
2. Start the server again.
3. Instead of curling this time, run `ss -tan | grep 8080`

You'll see 2 sockets (connections)- the old socket is on `TIME-WAIT` state. Thus, `SO_REUSEADDR` doesn't remove `TIME_WAIT`.

You might be wondering what's the point of a header in a HTTP response in the following line:
```
conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\nOK\r\n')
```
Remember that the response is basically raw bytes of data being sent via a TCP stream. How would the client know how to interpret or parse this data? Where to start reading from? That's where the header comes in! The headers tell the client how to read the data. For example, the `Content-Length: 4` tells the client to read exactly `4 bytes` of data from the TCP stream after the `\r\n\r\n` (which is the body of the HTTP response).

But what if the server sends a body that is actually `6 bytes` and the Content-Length is 4? The client trusts the header and reads strictly 4 bytes. The rest of the 2 bytes sits in the Linux kernel's `TCP receive buffer` (Note that this is the client side's buffer).

To understand this, you need to look at the below diagram. A typical full-duplex TCP connection b/w a client and a server looks something like this:
```
Client --- request bytes ---> Server (direction 1)
Client <--- response bytes --- Server (direction 2)
```
The 2 extra bytes are currently in the client's receive buffer. The next time the Client sends a request to the Server, there's no real issue, but when the server sends back a response- what happens? The client is expecting `HTTP/1.1` but instead reads the stale 2 bytes from the front of the `TCP receive buffer`. Thus, resulting into a parse error.

A server reponds to a client request according to what the client has asked for. It should not always respond with `OK`.

Let's first look at what a typical `/hello` HTTP request could look like. For this, we'll simply run the server in one terminal using `python3 raw_server.py` and on another terminal, run `curl -v http://localhost:8080/hello` and look at the raw request bytes returned in the 1st terminal. It will look something like:
```
b'GET /hello HTTP/1.1\r\nHost: localhost:8080\r\nUser-Agent: curl/8.18.0\r\nAccept: */*\r\n\r\n'
```

The `Request Line` end at the first `\r\n`. Stuff after this boundary starts the header part of the request. Also, as already answered before, the `\r\n\r\n` is where the header of the request ends. Any bytes after this point is the request body (content).

The first `' '` separates the `Method` and the `Path` while the second `' '` separates the `Path` and the `HTTP version`.

Now let's try to parse and interpret a HTTP request. A typical parsing strategy could look something like this:

```
# Divide the request into head and body
head, sep, body = request.partition(b'\r\n\r\n')
print(sep)

# Divide the head into different lines
lines = head.split(b'\r\n')

# Get the method, path and version
request_line = lines[0].split(b' ')
```
If the `sep` is read empty by a server, it means that the client hasn't finished sending the header of the request. TCP is a stream of data some one particular `recv()` could possible just return a portion of the request.

But we want the entire request. Our server can't start processing with only a portion of the request. What do we do? The idea is to keep using `recv()` until we have the entire request. But when do we stop? 2 boundary conditions.

1. Boundary 1 ends at the first occurance of `\r\n\r\n`. This is where the header part of the request ends.
2. Now, how much more do we read from here? Read the `Content-Length` header from the head of the request and obey that. If the request doesn't have a `Content-Length` (or a `Transfer-Encoding` header when we cannot say the exact length beforehand) header- it just means that that request doesn't have a body and thus, Boundary 1 will suffice.

Let's do the calculation to show the `Content-Length` will actually be used in such a case. Let's say that `\r\n\r\n` was found at some index in the request. We'll call this the `head_boundary_index`. Now:
```
body starts from (A) = head_boundary_index + 4
bytes of request body already read (B) = request_size - A
bytes of request body still to be read (C) = content_length - B
```
Thus, a second loop over `recv()` will try to extract C bytes.

If `conn.recv()` return `b''`- it means that the client has closed it's side of the socket and has sent the FIN packet. The server needs to immediately do the following to avoid an infinite loop or burning CPU usage:

1. `break` from the `recv()` loop. In our code, we do a `return` to stop handling the request and send no response back to client.
2. Close the server side of the socket.
3. Discard any incomplete/ partial requests being parsed.

What if a client keeps sending the header w/o ever sending the `\r\n\r\n` part? This is a real `DoS` (Denial of Service) attack where a bad actor could sends GBs of header bytes but never try to stop. Modern servers have a strict `Maximum header size block` to mitigate this issue.

In case that the request's header exceeds the server's allocated maximum header length, we return a `431 Request Header Fields Too Large`. Once this response is sent, the connection (socket) with the client is immediately terminated.

Suppose the server has a `MAX_HEAD_LENGTH` of `8192` bytes (8 KB), and a client like `nc` sends 20 KB of header data. Once the server reads the first 8 KB, it hits its limit and prepares a `431 Request Header Fields Too Large` response. However, the remaining 12 KB of unread data is still sitting in the server's receive buffer (or actively arriving).

Because unread bytes remain in its receive buffer when the server closes the socket, the server's kernel cannot perform a polite 4-way FIN handshake. Instead, it discards its own unread buffer and sends a `RST` (reset) packet right after the 431 response.

This creates a race condition on the client side: the 431 data arrives in the client's receive buffer, followed immediately by the RST packet. If the RST arrives before nc reads from its buffer, the client's kernel aborts the connection and wipes the unread 431 response. To prevent this, modern servers use a `TCP half-close` (also known as a lingering close): they send the 431, send a FIN on the write side (SHUT_WR), drain the incoming data briefly, and only then close the socket completely.

Once we have parsed the request and extracted the `path` out of the Request Line, we want to send an appropriate response accoding to the path. This is called routing. 

Depending on the path being asked in the Request Line, we decide on what will be inside the `status_line` and `body` of the response. The routing by itself is just a simple if-else and can be seen implemented in `raw_server.py`.

But what about malformed requests? Requests that are not valid or make no sense? Modern HTTP parsers are quite complicated and have multiple logical checks. For our use-case, we'll just have one single gate to check whether our `Request Line` has the exact 3 parts- the `method`, the `path` and finally, the `HTTP version`. If this gate is violated, we'll return a `400 Bad Request` hinting a malformed request.

What if the request is using a method unsupported by the mentioned path? Return `405 Method Not Allowed` and pass a `Allow: GET` header in the response to let the client know what method to use the next time.

Then suppose a scenario where:

1. The path doesn't exist.
2. The method natually isn't supported for the non-existing path.

Will you return `404 Not Found` or `405 Method Not Allowed`? When it comes to request routing, first check whether the resouce exists and then, what method is allowed over the resource requested. In this case, we return a `404 Not Found`.

```
allow_header = ''
if len(request_line)!=3:
    status_line = 'HTTP/1.1 400 Bad Request'
    response_body = 'Malformed Request\r\n'
else:
    method, path, ver = request_line[0], request_line[1], request_line[2]
    if path==b'/hello':
        allowed_methods = [b'GET']
        if method in allowed_methods:
            status_line = 'HTTP/1.1 200 OK'
            response_body = 'Body of the response\r\n'
        else:
            status_line = 'HTTP/1.1 405 Method Not Allowed'
            allow_header = 'Allow: GET\r\n'
            response_body = 'This method is not allowed on /hello path'
    else:
        status_line = 'HTTP/1.1 404 Not Found'
        response_body = 'This content cannot be found\r\n'

response = f'{status_line}\r\nContent-Length: {len(response_body.encode('utf-8'))}\r\n{allow_header}\r\n{response_body}'
```
You cannot test the `400 Bad Request` using a typical curl command because it will send a good request by default. You'll need to use netcat to send malformed requests forecully into the TCP stream.
```
printf "GARBAGE\r\n\r\n" | nc localhost 8080
```
Again, to test a `DELETE` request on the server, we'll use the following commands using netcat.
```
printf 'DELETE /hello HTTP/1.1\r\n\r\n' | nc localhost 8080
printf 'GET /hello HTTP/1.1\r\n\r\n' | nc localhost 8080
printf 'DELETE /nope HTTP/1.1\r\n\r\n' | nc localhost 8080
```
You might see that sending a response each time is time-consuming and annoying. At this point, it's wise that we create a generic function that can send a response for any required status code. See the usage in `raw_server.py`.
```
# response_body is in str.
def send_response (client_socket, status_code, response_body = '', headers = None):
    # In case that the headers were never passed
    # Create a shallow copy if something is passed in headers; else get a new empty dict()
    headers = dict(headers) if headers else dict()
    headers['Content-Length'] = len(response_body.encode('utf-8'))
    status_line = f'HTTP/1.1 {status_code} {STATUS_REASON[status_code]}'
    header_lines = ''.join(f'{k}: {v}\r\n' for k, v in headers.items())

    # final response to be sent to client by server
    response = f'{status_line}\r\n{header_lines}\r\n{response_body}'
    client_socket.sendall(response.encode('utf-8'))
```
Our server needs to take multiple clients at a time. It cannot just shut down after serving one client. We first notice that our `main()` socket code has 2 distinct parts.

1. Code that handles the server connection.
2. Code that handles a single 1:1 client connection to our server.

We just need to create a modular function for (2) and run it in a `while` loop.

A primitive server without threading can have the following analogy- It's just a bank teller who serves a queue of customers- one at a time. If the customer at the front is not served- the next customer in the queue never reaches the bank teller. We need a mechanism in which all customers can be dealt with at the same time such that even if one customer is slow or freezes, we don't have to wait on the others.

Thus, we'll be introducing `Threading` such that on every dequeue of connectiong using `accept()`, we assign the connection a fresh new thread (version of the server) and the main()'s `while` loop acts as a receptionist.

When a thread is marked as `daemon = True`, it means that the tread is treated as expendable. The moment the main thread exits, all daemon threads are closed w/o waiting for them. Thus, a Ctrl+C on the server stops the server even if a thread was previously hanging.

The trade-off with `daemon = True` is abrupt termination: when the main thread exits on Ctrl+C, daemon threads are killed mid-execution without running except or finally blocks, dropping any in-flight requests—the price paid for instant shutdown.

In modern `http.server` source, code- you can find the `daemon = False` written into the source code. This is the fail safe option. The server doesn't know what the thread is actually doing. What if it's mid-way writing to the disk or to a file? This decision makes the use of `IDLE_TIMEOUT` and `MAX_REQUEST_TIME` every more important.

Ok, so a hanging thread doesn't hamper the rest of the threads. But threads by themselves consume thread memory. What if an attacker sends thousands of requests and each request is sent as slow as possible. 

The OS kernel handles the TCP 3-way handshake and places completed connections into the socket's accept queue. The `threading.Thread` in your code decides to create a thread per connection and asks the kernel to allocate OS resources- but since every request is sent as slow as possible- it exhausts the server's worker threads, RAM, and OS file descriptors until legitimate clients can no longer connect. This is called a `Slowloris Attack`. As you can probbaly see, this is a Denial of Serivice (DoS) attack.

To deal with attack, modern servers implement 2 timeout mechanisms:

1. `Per-Operation Idle Timeout`: The maximum time the server will wait for a blocking socket operation like `recv()` or `sendall()` implemented using the `settimeout(IDLE_TIMEOUT)` method of the client's socket object. This avoids completely silent connections where the client sends 0 bytes of request or stalls mid-stream. This alone is not enough. What if the bad actor sends 1 byte of request every `IDLE_TIMEOUT-1` seconds? This is a genuine loophole.
2. `Total Request Deadline` : Total time given to the client to completely send a HTTP request to the server. This stops the above stated `Slow-Drip` attack.

In both cases, you send back a `408 Request Timeout` response to the client. The response should have the `Connection: close` header to let the client know that the connection is about to be closed by the server. The header travels to the client while the socket is still open.

Before each `recv()` call, compute `remaining = deadline - time.monotonic()` and guard with `if remaining <= 0: raise TimeoutError()` before passing `min(IDLE_TIMEOUT, remaining)` to `client_socket.settimeout()`. This guard is essential because Python's `settimeout(0)` (or `0.0`) does not wait zero seconds and raise `TimeoutError`—it is an exact alias for `setblocking(False)`, switching the socket into non-blocking mode where an empty buffer immediately raises `BlockingIOError` (`Resource temporarily unavailable`), while negative values raise `ValueError`. Without that pre-check, an expired deadline would bypass `except TimeoutError:` and fall into the generic `except Exception:` block, returning a `500 Internal Server Error` instead of the intended `408 Request Timeout`.

A `sendall()` can also cause a `TimeoutError`. When the server calls `sendall()`, it copies bytes into its kernel send buffer `(SO_SNDBUF)`, which transmits them to the client's kernel receive buffer `(SO_RCVBUF)`. While the client's kernel immediately ACKs incoming packets, it only frees space in its receive buffer when the client application drains it via recv(). If the client never calls recv() (or reads too slowly), its receive buffer fills up and advertises a TCP zero-window (Window = 0), halting further transmission until the server's send buffer backs up and sendall() times out. This is a Slow-Read attack.

Sending a `408 Request Timeout` after a failed write is wrong because `408` applies only when the server fails to receive a complete request on time, and by the time `sendall()` stalls, an `HTTP/1.1 200 OK` status line, headers, and initial body bytes are already on the wire—so writing a `408` afterward either corrupts the in-flight response stream or hangs the thread for another full timeout against an already-full kernel send buffer. Instead of attempting an HTTP error reply on a stalled or half-written connection, Python's `http.server` (`BaseHTTPRequestHandler`) simply logs the timeout, marks `close_connection = True`, and closes the underlying TCP socket immediately.

We now run the server in 1 terminal and run a client script `slow_reader.py` in another terminal. While both are running, we run the following command in a 3rd terminal:
```
ss -tn | grep 8080
```
And, we see the following:

1. Client socket (127.0.0.1:52924 -> 127.0.0.1:8080)

    - `Recv-Q = 128000` (~128 KB): The client's kernel receive buffer (SO_RCVBUF) is completely saturated with unread /echo response bytes because our client script is sleeping and refusing to call recv(). Because that buffer is full, the client's kernel is advertising Window Size = 0 back to the server. 128 KB is the kernel's default initial receive buffer size (`tcp_rmem` default).
    - `Send-Q = 0`: The client finished transmitting the entire 3 MB POST request cleanly.

2. Server worker socket (127.0.0.1:8080 -> 127.0.0.1:52924)

    - `Recv-Q = 0`: Our handle_request() read loop drained every single byte of the 3 MB request body.
    - `Send-Q = 2506240 (~2.51 MB)`: Out of the ~3.14 MB total HTTP response (3 * 1024 * 1024 body + headers), roughly 2.51 MB is backed up inside the server's kernel send buffer (SO_SNDBUF), waiting for the client to open its receive window. Your server thread is blocked inside client_socket.sendall() waiting for space in that buffer to free up.

Now, let's look at the modern `http.server` already built into python libraries.

1. `Content-type: text/html` is different from what our own primitive server responses looked like.
2. Initial servers like http.server were never meant to be programmatic APIs. If a human were to navigate to `http://127.0.0.1:8000`, the html gave the human a way to interact with files easily w/o the need of any external HTML/CSS. Also, JSON can way later in the 2000s.
3. Also, the server uses HTTP/1.0 by default even if the request is a `GET HTTP/1.1`- neither side has to match the other's version. There are still legacy 1.0 servers dependent on http.server. The 1.0 ver closes the socket after a response is sent back to the client by default. Thus, there is no need to send back a `Connection: close` header.

Equivalent `http.server` methods for methods we have used in `raw_server.py`. (*Note: The below table was made with the help of AI)

| Component | `raw_server.py` (Custom) | Python `stdlib` Equivalent |
| :--- | :--- | :--- |
| **Accept loop** | `while True:` calling `server_socket.accept()` | `socketserver.BaseServer.serve_forever()` (`selectors` poll + `get_request()`) |
| **Thread per connection** | `threading.Thread(target=handle_connection, args=(...), daemon=True).start()` | `socketserver.ThreadingHTTPServer` (`process_request_thread()`, `daemon_threads = True`) |
| **Reading and parsing the head** | Chunked `recv()` loop up to `HEAD_BOUNDARY` (`\r\n\r\n`) with `MAX_HEAD_LENGTH` (`8192`) + request-line/header parsing | `BaseHTTPRequestHandler.handle_one_request()` (reads request line via `self.rfile.readline(65537)`) + `parse_request()` (validates request line and calls `http.client.parse_headers()`) |
| **Sending a response** | `send_response()` building status line, headers, and body bytes and calling `sendall()` | `BaseHTTPRequestHandler.send_response()`, `send_header()`, `end_headers()`, and `self.wfile.write()` |
| **Timeouts** | `socket.settimeout(IDLE_TIMEOUT)` + `recv_with_deadline()` enforcing `MAX_REQUEST_TIME` (`408 Request Timeout`) and `ResponseWriteTimeout` | `BaseHTTPRequestHandler.timeout` (sets `connection.settimeout()` in `setup()`, silently closes on `TimeoutError` without sending `408`) |
| **Handler errors** | `try...except` inside `handle_connection()` logging `traceback.print_exc()` and sending `500 Internal Server Error` | `BaseServer.handle_error()` catching exceptions from `process_request()`, printing traceback to `stderr`, and closing the socket without a `500` reply |

An ASGI app is one `async` function that uvicorn calls for each request, with three arguments:

1. scope: the request already parsed (method, path, headers)
2. receive: you await it to get the body
3. send: you await it to reply

To use Uvicorn:

1. Create a virtual environment using `python3 -m venv -venv`.
2. Activate the venv using `source .venv/bin/activate`.
3. Download Uvicorn using `pip install uvicorn`.
4. Create an app and run the server using `uvicorn asigi_app:app`

To have all the requirements (dependencies) of a venv in one place, we can use a file called `requirements.txt`. Run the following command to automatically add all the required dependencies.
```
python3 -m pip freeze > requirements.txt
```

A sample implementation to send `200 OK` using uvicorn is shown in `asgi_app.py`.
