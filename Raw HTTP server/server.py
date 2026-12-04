import socket
import traceback
import threading

# Constants for server.py
PORT = 8080
HOST = '0.0.0.0'
CHUNK_LENGTH = 1024
HEAD_BOUNDARY = b'\r\n\r\n'
MAX_HEAD_LENGTH = 8192

# Map the status code with the reason
# A missing status code will cleanly be handled by the try-except block in handle_connection(). It will either send a 500 or state the reason for not being able to send a response.
STATUS_REASON = {
    200 : 'OK',
    400 : 'Bad Request',
    404 : 'Not Found',
    405 : 'Method Not Allowed',
    431 : 'Request Header Fields Too Large',
    500 : 'Internal Server Error'
}

# response_body is in bytes.
def send_response (client_socket, status_code, response_body = b'', headers = None):
    # In case that the headers were never passed
    # Create a shallow copy if something is passed in headers; else get a new empty dict()
    # This is so that the caller's dict isn't modified
    headers = dict(headers) if headers else dict()
    headers['Content-Length'] = len(response_body)
    status_line = f'HTTP/1.1 {status_code} {STATUS_REASON[status_code]}'
    header_lines = ''.join(f'{k}: {v}\r\n' for k, v in headers.items())

    # final response to be sent to client by server
    # keep the body separate because it's already in bytes
    response_head = f'{status_line}\r\n{header_lines}\r\n'
    client_socket.sendall(response_head.encode('utf-8') + response_body)

# Function to handle a request and send an appropriate response
def handle_request (client_socket):
    request=b''

    # Get head section of a request completely.
    while True:
        # A chunk of raw bytes from the client's TCP receive buffer
        chunk = client_socket.recv(CHUNK_LENGTH)

        # In case the client closes the connection early, we'll discard the partial request
        if not chunk:
            return
        request += chunk

        # Deal with the 431 status code use-case
        curr_head_length = request.find(HEAD_BOUNDARY) if HEAD_BOUNDARY in request else len(request)
        if curr_head_length > MAX_HEAD_LENGTH:
            send_response(client_socket, 431, b'Head size exceeds approved Server Cap\r\n')
            return

        # Check if the request has \r\n\r\n
        # Why are we not checking the chunk instead? What if one recv() send only \r\n\r but the next sends \n?
        if HEAD_BOUNDARY in request:
            break

    # Parse request into head and body section.
    head, sep, body = request.partition(HEAD_BOUNDARY)
    lines=head.split(b'\r\n')
    request_line=lines[0].split(b' ')

    # Extract the Content-Length header value
    content_length = 0
    for line in lines:
        if b'Content-Length' in line:
            name, sep, val = line.partition(b':')
            # Check the raw bytes instead of the decoded version.
            # Use isdigit() becase int() can allow -ve values and isdigit() correctly identifies only valid values
            if not val.strip().isdigit():
                send_response(client_socket, 400, b'Invalid Content-Length header value\r\n')
                return
            content_length = int(val.strip())

    # Calculate remaining body to be read
    head_boundary_index = request.find(HEAD_BOUNDARY)
    body_start_index = head_boundary_index + 4
    body_read = len(request) -  body_start_index
    body_remaining = content_length - body_read

    # Get the rest of the request body.
    while body_remaining > 0:
        # To not risk taking bytes of next request, take the smaller value
        chunk = client_socket.recv(min(CHUNK_LENGTH, body_remaining))
        if not chunk:
            return
        body_remaining -= len(chunk)
        request += chunk

    # Handle malformed requests. If not malformed, its a valid request.
    if len(request_line)!=3:
        send_response(client_socket, 400, b'Malformed Request\r\n')
    else:
        method, path, ver = request_line[0], request_line[1], request_line[2]
        # Route using resource path
        # Routing is first done by finding if the resource exists and then by checking the allowed methods on that resource

        # /hello resource
        if path == b'/hello':
            # Remember to use b'<method>' or we won't be able to match the method in the check below.
            allowed_methods = [b'GET']
            if method in allowed_methods:
                send_response(client_socket, 200, b'Response was sent to Client\r\n')
            else:
                send_response(
                    client_socket,
                    405,
                    b'This method is not allowed on /hello path\r\n',
                    {
                        'Allow' : ', '.join(m.decode('ascii') for m in allowed_methods)
                    }
                )


        # /echo resource
        elif path == b'/echo':
            allowed_methods = [b'POST']
            if method in allowed_methods:
                send_response(client_socket, 200, request[body_start_index:body_start_index + content_length])
            else:
                send_response(
                    client_socket,
                    405,
                    b'This method is not allowed on /echo path\r\n',
                    {
                        'Allow' : ', '.join(m.decode('ascii') for m in allowed_methods)
                    }
                )

        else:
            send_response(client_socket, 404, b'This content cannot be found\r\n')

# Function to handle a 1:1 client-server connection
def handle_connection(client_socket, client_addr):
    try:
        # Understand and handle the request from the client
        handle_request(client_socket)
    
    # A bad connection shouldn't stop the server
    except Exception as handler_error:
        print(f'There was an issue with this connection: {handler_error}')
        # Show the traceback of the error- root cause analysis
        traceback.print_exc()
        # Try sending a 500 Internal Server Error back to the client- best effort
        try:
            send_response(client_socket, 500, b'The server could not process your request for some reason\r\n')
        # If the pipe or connection is fundamentally broken, we can't send a response
        except Exception as send_error:
            print(f'A Response could not be sent to the client: {send_error}')
            traceback.print_exc()

    # Close the 1:1 client-server socket regardless
    finally:
        client_socket.close()
        print(f'Closed socket connection with {client_addr}')

def main ():
    # Linux Kernel creates a socket
    # AF_INET = IPv4, SOCK_STREAM = TCP
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    # Read up on TIME_WAIT in NOTES.md
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    # Bind socket to a network port
    s.bind((HOST, PORT))

    # Socket listens to traffic on port assigned
    s.listen()

    # Handle multiple clients at the same time using Threading
    while True:
        # Dequeue the next established client connection
        conn, addr = s.accept()
        print(f'Accepted connection from {addr}')

        # Introduce threading by targetting handle_connection
        # The daemon arguments: python treats the thread as expendible
        client_thread = threading.Thread(
            target = handle_connection,
            args = (conn, addr, ),
            daemon = True
        )

        # start() the thread, don't run() it- the kernel magic exists only in start() as it assigns a fresh OS thread
        client_thread.start()

if __name__ == '__main__':
    main()