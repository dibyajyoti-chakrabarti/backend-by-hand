import socket
import time

HOST = '127.0.0.1'
PORT = 8080
STALL_DURATION = 15.0
BODY_SIZE = 3*1024*1024 # 3MB

def main():
    s = socket.create_connection((HOST, PORT))

    body = b'A'*BODY_SIZE # 3 MB of just A's
    head = (
        f'POST /echo HTTP/1.1\r\n'
        f'Host: {HOST}:{PORT}\r\n'
        f'Content-Length: {len(body)}\r\n'
        f'\r\n'
    ).encode('utf-8')

    print('Sending 3 MB body with request...')
    s.sendall(head + body)
    time.sleep(STALL_DURATION)
    print('Sleep finished, closing socket')
    s.close()

if __name__ == '__main__':
    main()