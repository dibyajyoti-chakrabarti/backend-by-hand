import socket
# Unused, used only to show how to keep a socket alive
import time

# Constants for server.py
PORT = 8080
HOST = '0.0.0.0'
CHUNK_LENGTH = 1024
HEAD_BOUNDARY = b'\r\n\r\n'

# Map the status code with the reason
STATUS_REASON = {
    200 : 'OK',
    400 : 'Bad Request',
    404 : 'Not Found',
    405 : 'Method Not Allowed',
    431 : 'Request Header Fields Too Large'
}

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

def handle_request (client_socket):
    # Read the client request using client_socket.recv(bytes) and receive upto (not exactly) <bytes> bytes of data from the request TCP stream.
    # A recv() doesn't guarantee the entire request at once. We'll try to build a recv loop to try to extract the entire request in full.
    # In our case, the chunk length will be 1024 bytes.
    request=b''

    # This loop is for geating the head section of the request completely.
    while True:
        # A chunk of raw bytes from the client's TCP receive buffer
        chunk = client_socket.recv(CHUNK_LENGTH)
        # In case the client closes the connection early, we'll try to avoid an infinite loop.
        if not chunk:
            break
        # Append the chunk to the request
        request += chunk
        # Check if the request has \r\n\r\n
        # Why are we not checking the chunk instead? What if one recv() send only \r\n\r but the next sends \n?
        if HEAD_BOUNDARY in request:
            break

    # Now, we'll parse this request to get it's path and send an appropriate response.
    # The parsing logic is already mentioned in NOTES.md
    head, sep, body = request.partition(HEAD_BOUNDARY)
    lines=head.split(b'\r\n')
    request_line=lines[0].split(b' ')

    # Let's try to extract the Content-Length header value
    content_length = 0
    for line in lines:
        if b'Content-Length' in line:
            name, sep, val = line.partition(b':')
            # Check the raw chunk instead of the decoded version.
            if not val.strip().isdigit():
                send_response(client_socket, 400, 'Invalid Content-Length header value.')
                return
            content_length = int(val.strip())

    # Now, calculate how much more we need to read from the client's TCP receive buffer.
    # The formula for the below is mentioned in NOTES.md
    head_boundary_index = request.find(HEAD_BOUNDARY)
    body_start_index = head_boundary_index + 4
    body_read = len(request) -  body_start_index
    body_remaining = content_length - body_read

    # Now a second loop to make sure that the server receives the complete request body from the client.
    # Remember that a recv(n) gives only upto n bytes of raw bytes from TCP receive buffer. The key word is 'up-to' and not 'exactly'. Thus, we can't just hard code how many times we want to loop.
    # If we try to fetch chunk_length bytes of data every time, we risk mixing in bytes of next request as well. Look at the fix below.
    while body_remaining > 0:
        chunk = client_socket.recv(min(CHUNK_LENGTH, body_remaining))
        if not chunk:
            break
        body_remaining -= len(chunk)
        request += chunk

    # For now, a malformed request is any request that doesn't agree with our parsing logic. Actual parsers are way more complicated.
    # We will use 'printf 'GARBAGE\r\n\r\n' | nc localhost 8080' for testing.
    # Please note that the entire 'HTTP/1.1 200 OK' is the status line.
    # When routing requests, resource existence always takes precedence over method validation. So first check if the path exists, and then the supported methods.

    if len(request_line)!=3:
        send_response(client_socket, 400, 'Malformed Request\r\n')
    else:
        method, path, ver = request_line[0], request_line[1], request_line[2]
        if path==b'/hello':
            # Remember to use b'<method>' or we won't be able to match the method in the check below.
            allowed_methods = [b'GET']
            if method in allowed_methods:
                send_response(client_socket, 200, 'Response was sent to Client.\r\n')
            else:
                send_response(
                    client_socket,
                    405,
                    'This method is not allowed on /hello path\r\n',
                    {
                        'Allow' : ', '.join(m.decode('ascii') for m in allowed_methods)
                    }
                )
        else:
            send_response(client_socket, 404, 'This content cannot be found\r\n')

    # An extra \r\n tells the client that the header has ended.
    # Anything after the \r\n\r\n is the body of the HTTP response and the number of bytes there reflects the Content-Length. Things like '\r' or '\n' and simple English Letters are 1 byte each. Even a space character (' ') is 1 byte. If you're unsure about the length of the body, just use len(response_body.encode('utf-8)) and make Python do the magic.
    # Content-Length is measured over the bytes version of the response body, not the str version.
    # Read up NOTES.md for understanding the point of headers in a HTTP response. The b'..' is for 'bytes'.
    # We're using utf-8 (Unicode transformation format) to convert the str into bytes for TCP stream
    client_socket.close()
    print("Connection closed from Server side.")

def main ():
    # Documentation to refer to: https://docs.python.org/3/library/socket.html#socket-families
    # Note that the documentation mentioned above is quite detailed and as such, I'll be using Gemini as an external assistant to skim past the content
    # We're trying to open a socket here: a socket is a program's phone line to the network
    # AF_INET is Address Family- AF_INET is for IPv4 while AF_INET6 is for IPv6
    # The second argument is for picking the type of socket- SOCK_STREAM would be for TCP (because TCP is streams of data and packets arrive in order. Nothing marks where a TCP send ends.) while UDP is SOCK_DGRAM (packets are using a datagram and not in order and each datagram is received as a whole).
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # We want to reuse the server address immediately after the socket is closed by the server when we do conn.close().
    # We flip a socket option to 1.
    # The 1st argument (Socket Layer - Socket) tells us which Socket level's socket options we'll be using.
    # The 2nd argument is the option whose flag we will flip- in this case being the reuse-address flag- and we're setting it to 1 in the 3rd argument
    # Read up on TIME_WAIT in NOTES.md and how it works after the socket is closed by the Linux kernel. SO_REUSEADDR socket option flag helps us immediately use the address while we wait for TIME_WAIT to finish. Read this up in NOTES.md.
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    # Now bind the socket to a port
    # 0.0.0.0 is a wildcard for "Accept all incoming traffic"; you could also use 127.0.0.1 for your own machine
    # <socket>.bind() takes one argument so pass the IP and the port in one tuple
    s.bind((HOST, PORT))

    # Now that we have bound a port to the socket, let's allow the socket to listen to incoming traffic using the listen() method
    # listen() flips a switch on the Linux OS kernel to passively listen to requests coming on port 8080
    s.listen()

    # If we end the program here, the kernel listens for only a fraction of a second, so we make the script to wait (sleep) for a while so that we can verify whether the kernel is actually listening on 8080
    # We can check this using 'ss -tlnp | grep 8080'
    #time.sleep(10)

    # The 3-way TCP handshake (SYN, SYN-ACK, ACK) is done by the Linux kernel in the background.
    # We'll be using accept() purely for queue-popping and socket-creation b/w the curl (client) and server,py (server).
    # conn is a different socket object that is different from s; it is purely for this particular client use-case
    # addr stores the IP and ephimeral source port
    conn, addr = s.accept()
    handle_request(conn)

if __name__ == '__main__':
    main()