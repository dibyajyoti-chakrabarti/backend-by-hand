from http.server import BaseHTTPRequestHandler, HTTPServer
import json

HOST = '127.0.0.1'
PORT = 8000

# Refer to the http_error_handler.py to see what the above classes are and why they are imported. 
class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        # Resource routing
        if self.path == "/hello":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            response = json.dumps({"message": "Hello World"})
            self.wfile.write(response.encode("utf-8"))
        else:
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()

            response = json.dumps({"error": "Not Found"})
            self.wfile.write(response.encode("utf-8"))

def main():
    server = HTTPServer((HOST, PORT), SimpleHandler)
    print("Listening on http://127.0.0.1:8000")
    server.serve_forever()

if __name__ == "__main__":
    main()