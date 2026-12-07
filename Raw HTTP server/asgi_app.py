from pprint import pprint

# scope is already parsed
async def app (scope, receive, send):
    body = b'Hello from ASGI Backend'

    # Send the head
    await send(
        {
            'type' : 'http.response.start',
            'status' : 200,
            'headers' : [
                (b'content-type', b'text/plain; charset=utf-8'),
                (b'content-length', str(len(body)).encode('utf-8')),
            ],
        }
    )
    # Send the body
    await send(
        {
            'type' : 'http.response.body',
            'body' : body,
        }
    )