import hashlib, hmac, json, logging, os, time
from urllib.parse import parse_qsl
from aiohttp import web
from aiogram.types import MenuButtonWebApp, WebAppInfo

HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kabinet.html")

def check_init_data(init_data, token):
    """Telegram imzosini tekshiradi: boshqa odamning kabinetini ochib bo'lmaydi."""
    data = dict(parse_qsl(init_data))
    got = data.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    good = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, got) or time.time() - int(data.get("auth_date", 0)) > 86400:
        return None
    return json.loads(data["user"])

async def start_kabinet(bot, token, cursor, get_tariff_status, bonus, price_short, price_full):
    url = os.getenv("WEBAPP_URL", "").strip()
    if not url:
        logging.warning("WEBAPP_URL yo'q - kabinet o'chiq")
        return
    me = await bot.get_me()

    async def page(request):
        return web.FileResponse(HTML)

    async def api_me(request):
        user = check_init_data(request.headers.get("X-Init-Data", ""), token)
        if not user:
            return web.json_response({"error": "auth"}, status=401)
        uid = user["id"]
        cursor.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
        row = cursor.fetchone()
        cursor.execute("SELECT COUNT(*) FROM referrals WHERE referrer_id=? AND paid=1", (uid,))
        invited = cursor.fetchone()[0]
        cursor.execute("SELECT amount, status, created_at FROM deposits WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,))
        history = cursor.fetchall()
        cursor.execute("SELECT title, description FROM samples")
        samples = cursor.fetchall()
        cursor.execute("SELECT topic, genre, song_type, created_at FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 20", (uid,))
        orders = cursor.fetchall()
        cursor.execute("""SELECT u.fullname, COUNT(*) c FROM referrals r JOIN users u ON u.user_id=r.referrer_id
                          WHERE r.paid=1 GROUP BY r.referrer_id ORDER BY c DESC LIMIT 5""")
        top = cursor.fetchall()
        t = get_tariff_status(uid)
        return web.json_response({
            "name": user.get("first_name", ""), "id": uid, "balance": row[0] if row else 0,
            "tariff": t["tariff"], "phase": t["phase"], "songs": t["songs_left"],
            "invited": invited, "bonus": bonus, "short": price_short, "full": price_full,
            "bot": me.username, "history": history, "orders": orders, "top": top, "samples": samples,
        })

    app = web.Application()
    app.router.add_get("/", page)
    app.router.add_get("/api/me", api_me)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "8080"))).start()
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Kabinet", web_app=WebAppInfo(url=url)))
