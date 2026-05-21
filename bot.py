import os
import asyncio
from telethon import TelegramClient, events
from telethon.tl.types import MessageMediaDocument
from aiohttp import web

# --- CONFIGURATION ---
API_ID = 34970400          
API_HASH = "b4d8c2fa1afcd70e70a6f49eefc93ecb"    
BOT_TOKEN = "8942265353:AAGIM-jipwy5QpQkruPMNEm3YDwmv0lZckI"    
SERVER_URL = os.environ.get("RENDER_EXTERNAL_URL", "http://localhost:8080")

# GLOBAL SETUPS & CLIENT INITIALIZATION
bot = TelegramClient('petracts_session', API_ID, API_HASH)
file_store = {}
routes = web.RouteTableDef()

# --- 1. WEB PLAYER PAGE (Forced Video Pipeline with ArtPlayer) ---
@routes.get('/play/{file_id}')
async def player_handler(request):
    file_id = request.match_info['file_id']
    if file_id not in file_store:
        return web.Response(text="Error: File not found or server restarted", status=404)
        
    file_data = file_store[file_id]
    file_name = file_data["file_name"]
    stream_url = f"{SERVER_URL}/stream/{file_id}"

    html_content = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Petracts Stream - {file_name}</title>
        <style>
            body {{
                background-color: #0b0b0e;
                margin: 0;
                padding: 0;
                display: flex;
                flex-direction: column;
                justify-content: center;
                align-items: center;
                height: 100vh;
                font-family: -apple-system, BlinkMacSystemFont, sans-serif;
            }}
            .container {{
                width: 100%;
                height: 100vh;
                background: #000;
                overflow: hidden;
            }}
            .artplayer-app {{
                width: 100%;
                height: 100%;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="artplayer-app"></div>
        </div>

        <script src="https://cdn.jsdelivr.net/npm/artplayer/dist/artplayer.js"></script>
        <script>
            var art = new Artplayer({{
                container: '.artplayer-app',
                url: '{stream_url}',
                type: 'mp4',
                fullscreen: true,
                fullscreenWeb: true,
                playbackRate: true,
                aspectRatio: true,
                setting: true,
                pip: true,
                autoSize: true,
                fastForward: true,
                title: '{file_name}',
                moreVideoAttr: {{
                    crossOrigin: 'anonymous',
                    playsInline: true,
                    'webkit-playsinline': true
                }},
            }});
        </script>
    </body>
    </html>
    """
    return web.Response(text=html_content, content_type='text/html')


# --- 2. MULTI-CHANNEL CLIENT PIPELINE (Anti-Flood Core) ---
@routes.get('/stream/{file_id}')
async def stream_handler(request):
    file_id = request.match_info['file_id']
    if file_id not in file_store:
        return web.Response(text="File not found", status=404)

    file_data = file_store[file_id]
    media_obj = file_data["media"]
    file_size = file_data["file_size"]
    file_name = file_data["file_name"]

    mime_type = 'video/mp4'
    range_header = request.headers.get('Range', None)

    if not range_header:
        return web.Response(
            status=200,
            headers={
                "Accept-Ranges": "bytes",
                "Content-Length": str(file_size),
                "Content-Type": mime_type,
                "Content-Disposition": f"inline; filename=\"{file_name}\"",
                "X-Content-Type-Options": "nosniff"
            }
        )

    try:
        prange = range_header.replace("bytes=", "").split("-")
        start = int(prange[0])
        end = int(prange[1]) if prange[1] else file_size - 1
    except ValueError:
        return web.Response(status=400, text="Invalid Range Struct")

    chunk_size = (end - start) + 1

    response = web.StreamResponse(
        status=206,
        reason="Partial Content",
        headers={
            "Accept-Ranges": "bytes",
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(chunk_size),
            "Content-Type": mime_type
        }
    )
    await response.prepare(request)

    try:
        stride_size = 512 * 1024 
        async for chunk in bot.iter_download(media_obj, offset=start, stride=stride_size):
            if not chunk or start > end:
                break
            
            if start + len(chunk) > end:
                chunk = chunk[:(end - start) + 1]
                
            await response.write(chunk)
            start += len(chunk)
    except Exception as e:
        print(f"Stream interrupted safely: {e}")

    return response


# --- 3. EVENT HANDLER REGISTRATION ---
@bot.on(events.NewMessage(incoming=True))
async def handle_video(event):
    if event.message.video or event.message.document:
        msg = event.message
        file_id = f"{msg.chat_id}_{msg.id}"
        
        file_name = "video.mp4"
        if msg.file and msg.file.name:
            file_name = msg.file.name
            
        file_size = msg.file.size

        file_store[file_id] = {
            "media": msg.media,
            "file_name": file_name,
            "file_size": file_size
        }

        stream_link = f"{SERVER_URL}/stream/{file_id}"
        play_link = f"{SERVER_URL}/play/{file_id}"
        embed_code = f'<iframe src="{play_link}" width="100%" height="100%" frameborder="0" allowfullscreen></iframe>'

        # Fixed syntax structuring for markdown string blocks
        reply_text = (
            "🎬 **Petracts Media Processed!**\n\n"
            f"📂 **File Name:** `{file_name}`\n"
            f"📊 **Size:** {round(file_size / (1024*1024), 2)} MB\n\n"
            f"🔗 **Direct Stream URL:**\n`{stream_link}`\n\n"
            f"🌐 **Web Watch URL:**\n{play_link}\n\n"
            f"🛠️ **Website Embed Code:**\n```html\n{embed_code}\n```"
        )
        await event.reply(reply_text, parse_mode='markdown')


# --- 4. ENGINE STARTUP CONTROLLER ---
async def start_services():
    print("🚀 Initializing Petracts Core Components...")
    await bot.start(bot_token=BOT_TOKEN)
    print("🤖 Telethon Session Handshake: Connected!")

    app = web.Application()
    app.add_routes(routes)
    runner = web.AppRunner(app)
    await runner.setup()
    
    # Dynamic port extraction for Render Cloud Compatibility
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    print(f"⚡ Streaming Node live on dynamic port {port}")
    
    await bot.run_until_disconnected()

if __name__ == '__main__':
    try:
        asyncio.run(start_services())
    except KeyboardInterrupt:
        print("\n🛑 Server stopped by user.")