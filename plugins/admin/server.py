# =============================================================================
# Módulo del servidor web
# =============================================================================

import os
import aiohttp
from aiohttp import web
import aiohttp_cors


async def web_home(request):
    async with aiohttp.ClientSession() as session:
        async with session.get('https://v2.jokeapi.dev/joke/Programming?blacklistFlags=nsfw,religious,political,racist,sexist,explicit&format=txt&type=single') as resp:
            joke = await resp.text()
    return web.Response(text=f"👾 {joke} 👾")


async def server():
    app = web.Application()
    
    cors = aiohttp_cors.setup(
        app,
        defaults={
            "*": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
            )
        },
    )
    
    app.router.add_get("/", web_home)

    for route in list(app.router.routes()):
        cors.add(route)
    
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 7860))
    site = web.TCPSite(runner, "0.0.0.0", port)
