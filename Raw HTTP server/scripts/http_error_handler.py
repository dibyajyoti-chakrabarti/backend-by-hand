# Import the essential classes from http.server
from http.server import BaseHTTPRequestHandler, HTTPServer

# BaseHTTPRequestHandler: parses incoming HTTP requests and dispaches a do_*
# HTTPServer: wraps TCP listening socket and accepts connections

HOST = '127.0.0.1'
PORT = 8000

class ErrorHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        raise RuntimeError('Test GET error')

def main():
    server = HTTPServer((HOST, PORT), ErrorHandler)
    print('Listening on http://127.0.0.1:8000')
    # Continuously waits for incoming TCP connections
    server.serve_forever()

if __name__ == '__main__':
    main()