import socket
import traceback
import threading
import time

# Constants for raw_server.py
PORT = 8080
HOST = '0.0.0.0'
CHUNK_LENGTH = 1024
HEAD_BOUNDARY = b'\r\n\r\n'
MAX_HEAD_LENGTH = 8192
IDLE_TIMEOUT = 10.0
MAX_REQUEST_TIME = 30.0

# Map the status code with the reason
# A missing status code will cleanly be handled by the try-except block in handle_connection(). It will either send a 500 or state the reason for not being able to send a response.
STATUS_REASON = {
    200 : 'OK',
    400 : 'Bad Request',
    404 : 'Not Found',
    408 : 'Request Timeout',
    405 : 'Method Not Allowed',
    431 : 'Request Header Fields Too Large',
    500 : 'Internal Server Error'
}

# Custom Exception to catch timeout during writing
class ResponseWriteTimeout (TimeoutError):
    pass

# response_body is in bytes.
def send_response (client_socket, status_code, response_body = b'', headers = None):
    # In case that the headers were never passed
    # Create a shallow copy if something is passed in headers; else get a new empty dict()
    # This is so that the caller's dict isn't modified
    headers = dict(headers) if headers else dict()
    headers['Content-Length'] = len(response_body)
    headers['Connection'] = 'close'
    status_line = f'HTTP/1.1 {status_code} {STATUS_REASON[status_code]}'
    header_lines = ''.join(f'{k}: {v}\r\n' for k, v in headers.items())

    # final response to be sent to client by server
    # keep the body separate because it's already in bytes
    response_head = f'{status_line}\r\n{header_lines}\r\n'

    try:
        client_socket.sendall(response_head.encode('utf-8') + response_body)
    except TimeoutError as err:
        raise ResponseWriteTimeout('Time out sending response to client') from err

# Helper function to recv with a deadline
def recv_with_deadline(client_socket, start_time, curr_time, max_bytes):
    time_used = curr_time-start_time

    # We cannot do: time_used > MAX_REQUEST_TIME- then, there will be settimeout(0) at some point
    # Read up on why settimeout(0) is not good in NOTES.md
    if time_used >= MAX_REQUEST_TIME:
        raise TimeoutError('Total Request Deadline Exceeded')

    # Near the end, the remaining time wins and keeps shrinking
    client_socket.settimeout(min(IDLE_TIMEOUT, MAX_REQUEST_TIME-time_used))

    return client_socket.recv(max_bytes)
    
# Function to handle a request and send an appropriate response
def handle_request (client_socket):
    start_time = time.monotonic()
    request=b''

    # Get head section of a request completely.
    while True:
        # Measure how much of the deadline was consumed and calculate the timeout
        curr_time = time.monotonic()

        # A chunk of raw bytes from the client's TCP receive buffer
        chunk = recv_with_deadline(client_socket, start_time, curr_time, CHUNK_LENGTH)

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
        # Measure how much of the deadline was consumed and calculate the timeout
        curr_time = time.monotonic()

        # To not risk taking bytes of next request, take the smaller value
        chunk = recv_with_deadline(client_socket, start_time, curr_time, min(CHUNK_LENGTH, body_remaining))
        if not chunk:
            return
        body_remaining -= len(chunk)
        request += chunk

    # Reset the timeout after the body of the request was received to give enough time to send back a response
    client_socket.settimeout(IDLE_TIMEOUT)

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
        # Close the connection if an operation takes longer than IDLE_TIMEOUT
        # Still ensures sendall() cannot hang indefinitely
        client_socket.settimeout(IDLE_TIMEOUT)

        # Understand and handle the request from the client
        handle_request(client_socket)

    # Catch the Write Timeout before anything
    except ResponseWriteTimeout as write_timeout:
        print(f'Client {client_addr} timed out while receiving response: {write_timeout}')
        traceback.print_exc()
        # Don't send a 408 as it's pointless- the client won't read your response either way!

    # An except block for the idle-timeout
    # Put before the generic Exception block to send the 408 status code instead of 500
    except TimeoutError as read_timeout:
        print(f'Client {client_addr} timed out while receiving request: {read_timeout}')
        try:
            send_response(
                client_socket,
                408,
                b'Client connection timed out due to inactivity\r\n'
            )
        except Exception as send_408_error:
            print(f'A Response could not be sent to the client: {send_408_error}')
            traceback.print_exc()

    # A bad connection shouldn't stop the server
    except Exception as handler_error:
        print(f'There was an issue with this connection: {handler_error}')
        # Show the traceback of the error- root cause analysis
        traceback.print_exc()
        # Try sending a 500 Internal Server Error back to the client- best effort
        try:
            send_response(client_socket, 500, b'The server could not process your request for some reason\r\n')
        # If the pipe or connection is fundamentally broken, we can't send a response
        except Exception as send_500_error:
            print(f'A Response could not be sent to the client: {send_500_error}')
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