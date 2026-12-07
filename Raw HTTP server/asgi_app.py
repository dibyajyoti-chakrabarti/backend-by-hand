from pprint import pprint

# scope is already parsed
async def app (scope, receive, send):
    pprint(scope)