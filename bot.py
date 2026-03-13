import os
import logging
import re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)
from services.radarr import RadarrService
from services.sonarr import SonarrService
from services.seerr import SeerrService

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ── Config from environment ──────────────────────────────────────────────────
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
ADMIN_USER_ID = int(os.environ["ADMIN_USER_ID"])

_guest_ids = os.environ.get("GUEST_USER_IDS", "")
GUEST_USER_IDS = set(int(x.strip()) for x in _guest_ids.split(",") if x.strip())
ALL_ALLOWED_IDS = GUEST_USER_IDS | {ADMIN_USER_ID}

radarr = RadarrService(url=os.environ["RADARR_URL"], api_key=os.environ["RADARR_API_KEY"])
sonarr = SonarrService(url=os.environ["SONARR_URL"], api_key=os.environ["SONARR_API_KEY"])

_seerr_url = os.environ.get("SEERR_URL", "")
_seerr_key = os.environ.get("SEERR_API_KEY", "")
seerr = SeerrService(url=_seerr_url, api_key=_seerr_key) if _seerr_url and _seerr_key else None

user_sessions = {}
pending_approvals = {}
request_counter = 0
notified_seerr_ids: set[int] = set()


def is_allowed(user_id): return user_id in ALL_ALLOWED_IDS
def is_admin(user_id): return user_id == ADMIN_USER_ID
def get_display_name(user): return f"@{user.username}" if user.username else (user.full_name or f"User {user.id}")


def detect_type(query):
    keywords = ["season","series","show","episode","s0","s1","s2","tv","anime","sitcom"]
    q = query.lower()
    return "series" if any(k in q for k in keywords) else "movie"


async def start(update, context):
    uid = update.effective_user.id
    if not is_allowed(uid):
        await update.message.reply_text("⛔ You're not authorised to use this bot.")
        return
    extra = "• `/pending` — View pending approval requests\n" if is_admin(uid) else ""
    await update.message.reply_text(
        "🎬 *MediaBot Ready!*\n\nJust type the name of a movie or TV show.\n\n"
        "Commands:\n• `/search <title>` — Search & request\n• `/status` — Active downloads\n"
        f"{extra}• `/help` — This message", parse_mode="Markdown"
    )

async def help_cmd(update, context): await start(update, context)


async def search(update, context):
    uid = update.effective_user.id
    if not is_allowed(uid): return

    query = " ".join(context.args) if context.args else ""
    if not query and update.message.text and not update.message.text.startswith("/"):
        query = update.message.text.strip()
    if not query:
        await update.message.reply_text("Please provide a title. Example: `/search Inception`", parse_mode="Markdown")
        return

    detected = detect_type(query)
    clean = re.sub(r'\b(season\s*\d+|series|show|tv)\b', '', query, flags=re.IGNORECASE).strip()
    msg = await update.message.reply_text(f"🔍 Searching for *{query}*...", parse_mode="Markdown")

    movies = [{"type": "movie", "data": m} for m in radarr.search(clean)[:4]]
    series = [{"type": "series", "data": s} for s in sonarr.search(clean)[:4]]
    results = sorted(movies + series, key=lambda x: 0 if x["type"] == detected else 1)[:6]

    if not results:
        await msg.edit_text("❌ No results found. Try a different title.")
        return

    user_sessions[uid] = {"results": results, "query": query}
    keyboard = [
        [InlineKeyboardButton(
            f"{'🎬' if r['type']=='movie' else '📺'} {r['data']['title']} ({r['data'].get('year','?')})",
            callback_data=f"pick_{i}"
        )] for i, r in enumerate(results)
    ] + [[InlineKeyboardButton("❌ Cancel", callback_data="cancel")]]

    await msg.edit_text(
        f"Found results for *{query}*:\n_(🎬 = Movie, 📺 = Series)_",
        reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
    )


async def handle_message(update, context):
    if not is_allowed(update.effective_user.id): return
    context.args = []
    await search(update, context)


async def pending_cmd(update, context):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admins only.")
        return
    if not pending_approvals:
        await update.message.reply_text("✅ No pending requests right now.")
        return
    lines = ["📋 *Pending Requests:*\n"]
    for req in pending_approvals.values():
        e = "🎬" if req["media_type"] == "movie" else "📺"
        lines.append(f"{e} *{req['item']['title']}* ({req['item'].get('year','?')}) — by {req['requester_name']}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    if not is_allowed(uid): return
    data = query.data

    if data == "cancel":
        user_sessions.pop(uid, None)
        await query.edit_message_text("❌ Cancelled.")
        return

    if data.startswith("pick_"):
        idx = int(data.split("_")[1])
        session = user_sessions.get(uid)
        if not session:
            await query.edit_message_text("Session expired. Please search again.")
            return
        result = session["results"][idx]
        item, media_type = result["data"], result["type"]
        session["selected"] = result
        emoji = "🎬" if media_type == "movie" else "📺"
        overview = item.get("overview", "No description.")[:200]

        if is_admin(uid):
            kb = [[InlineKeyboardButton("✅ Add to Library", callback_data="confirm_add"),
                   InlineKeyboardButton("❌ Cancel", callback_data="cancel")]]
            action = "Add this to your library?"
        else:
            kb = [[InlineKeyboardButton("📨 Send Request", callback_data="send_request"),
                   InlineKeyboardButton("❌ Cancel", callback_data="cancel")]]
            action = "Send a request to add this?"

        await query.edit_message_text(
            f"{emoji} *{item['title']}* ({item.get('year','?')})\n"
            f"_{'Movie' if media_type=='movie' else 'TV Series'}_\n\n{overview}...\n\n{action}",
            reply_markup=InlineKeyboardMarkup(kb), parse_mode="Markdown"
        )
        return

    if data == "confirm_add":
        session = user_sessions.get(uid)
        if not session or "selected" not in session:
            await query.edit_message_text("Session expired.")
            return
        item, media_type = session["selected"]["data"], session["selected"]["type"]
        await query.edit_message_text(f"⏳ Adding *{item['title']}*...", parse_mode="Markdown")
        try:
            success, msg_text = radarr.add(item) if media_type == "movie" else sonarr.add(item)
            await query.edit_message_text(f"{'✅' if success else '⚠️'} *{item['title']}*\n{msg_text}", parse_mode="Markdown")
        except Exception as e:
            await query.edit_message_text(f"❌ Error: {e}")
        user_sessions.pop(uid, None)
        return

    if data == "send_request":
        session = user_sessions.get(uid)
        if not session or "selected" not in session:
            await query.edit_message_text("Session expired.")
            return
        item, media_type = session["selected"]["data"], session["selected"]["type"]
        requester_name = get_display_name(query.from_user)
        emoji = "🎬" if media_type == "movie" else "📺"

        global request_counter
        request_counter += 1
        req_id = f"req_{request_counter}"
        pending_approvals[req_id] = {
            "item": item, "media_type": media_type,
            "requester_id": uid, "requester_name": requester_name
        }

        await query.edit_message_text(
            f"📨 *Request sent!*\n\n{emoji} *{item['title']}* ({item.get('year','?')})\n\nWaiting for approval...",
            parse_mode="Markdown"
        )
        await context.bot.send_message(
            chat_id=ADMIN_USER_ID,
            text=f"📬 *New Request from {requester_name}*\n\n"
                 f"{emoji} *{item['title']}* ({item.get('year','?')})\n"
                 f"_{'Movie' if media_type=='movie' else 'TV Series'}_\n\n"
                 f"{item.get('overview','')[:200]}...",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Approve", callback_data=f"approve_{req_id}"),
                InlineKeyboardButton("❌ Deny", callback_data=f"deny_{req_id}")
            ]]),
            parse_mode="Markdown"
        )
        user_sessions.pop(uid, None)
        return

    if data.startswith("approve_"):
        if not is_admin(uid): return
        req_id = data[len("approve_"):]
        req = pending_approvals.pop(req_id, None)
        if not req:
            await query.edit_message_text("⚠️ Already handled.")
            return
        item, media_type = req["item"], req["media_type"]
        emoji = "🎬" if media_type == "movie" else "📺"
        await query.edit_message_text(f"⏳ Approved! Adding *{item['title']}*...", parse_mode="Markdown")
        try:
            success, msg_text = radarr.add(item) if media_type == "movie" else sonarr.add(item)
            await query.edit_message_text(f"{'✅' if success else '⚠️'} *{item['title']}*\n{msg_text}", parse_mode="Markdown")
            notify = f"{'✅' if success else '⚠️'} Your request for {emoji} *{item['title']}* was *approved*!\n{msg_text}"
        except Exception as e:
            await query.edit_message_text(f"❌ Error adding: {e}")
            notify = f"⚠️ Your request for {emoji} *{item['title']}* was approved but failed: {e}"
        await context.bot.send_message(chat_id=req["requester_id"], text=notify, parse_mode="Markdown")
        return

    if data.startswith("deny_"):
        if not is_admin(uid): return
        req_id = data[len("deny_"):]
        req = pending_approvals.pop(req_id, None)
        if not req:
            await query.edit_message_text("⚠️ Already handled.")
            return
        item, media_type = req["item"], req["media_type"]
        emoji = "🎬" if media_type == "movie" else "📺"
        await query.edit_message_text(f"❌ Denied *{item['title']}*.", parse_mode="Markdown")
        await context.bot.send_message(
            chat_id=req["requester_id"],
            text=f"❌ Your request for {emoji} *{item['title']}* was *denied*.",
            parse_mode="Markdown"
        )
        return

    if data.startswith("seerr_approve_"):
        if not is_admin(uid): return
        seerr_req_id = int(data[len("seerr_approve_"):])
        notified_seerr_ids.discard(seerr_req_id)
        if seerr and seerr.approve_request(seerr_req_id):
            await query.edit_message_text(f"✅ Seerr request #{seerr_req_id} approved!", parse_mode="Markdown")
        else:
            await query.edit_message_text(f"⚠️ Could not approve request #{seerr_req_id}. Already handled?")
        return

    if data.startswith("seerr_decline_"):
        if not is_admin(uid): return
        seerr_req_id = int(data[len("seerr_decline_"):])
        notified_seerr_ids.discard(seerr_req_id)
        if seerr and seerr.decline_request(seerr_req_id):
            await query.edit_message_text(f"❌ Seerr request #{seerr_req_id} declined.", parse_mode="Markdown")
        else:
            await query.edit_message_text(f"⚠️ Could not decline request #{seerr_req_id}. Already handled?")
        return


async def poll_seerr(context: ContextTypes.DEFAULT_TYPE):
    if not seerr:
        return
    pending = seerr.get_pending_requests()
    current_ids = {r["id"] for r in pending}

    # Clear IDs that are no longer pending
    notified_seerr_ids.intersection_update(current_ids)

    for req in pending:
        req_id = req["id"]
        if req_id in notified_seerr_ids:
            continue

        media = req.get("media", {})
        media_type = req.get("type", "movie")
        requester = req.get("requestedBy", {}).get("displayName", "Unknown")
        emoji = "🎬" if media_type == "movie" else "📺"

        # Fetch title from Seerr media details
        tmdb_id = media.get("tmdbId")
        details = seerr.get_media_details(tmdb_id, media_type) if tmdb_id else {}
        title = details.get("title") or details.get("name") or f"Request #{req_id}"
        year = details.get("releaseDate", details.get("firstAirDate", ""))[:4]
        year_str = f" ({year})" if year else ""

        overview = details.get("overview", "")
        overview_text = f"\n\n{overview[:300]}..." if overview else ""
        type_label = "Movie" if media_type == "movie" else "TV Series"

        notified_seerr_ids.add(req_id)
        await context.bot.send_message(
            chat_id=ADMIN_USER_ID,
            text=(
                f"📬 *New Seerr Request from {requester}*\n\n"
                f"{emoji} *{title}*{year_str}\n"
                f"_{type_label}_{overview_text}"
            ),
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("✅ Approve", callback_data=f"seerr_approve_{req_id}"),
                InlineKeyboardButton("❌ Decline", callback_data=f"seerr_decline_{req_id}"),
            ]]),
            parse_mode="Markdown",
        )


async def status(update, context):
    if not is_allowed(update.effective_user.id): return
    await update.message.reply_text("⏳ Fetching download queue...")
    try:
        lines = []
        for label, queue in [("🎬 *Movies:*", radarr.get_queue()), ("📺 *Series:*", sonarr.get_queue())]:
            if queue:
                lines.append(label)
                for item in queue[:5]:
                    size = item.get("size", 1)
                    left = item.get("sizeleft", 0)
                    pct = round((1 - left / size) * 100) if size else 0
                    lines.append(f"  • {item.get('title','?')} — {pct}% ({item.get('status','')})")
        await update.message.reply_text("\n".join(lines) if lines else "✅ No active downloads.", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"❌ Could not fetch status: {e}")


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("search", search))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("pending", pending_cmd))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    if seerr:
        app.job_queue.run_repeating(poll_seerr, interval=60, first=10)
        logger.info("Seerr polling enabled (every 60s)")
    logger.info("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
