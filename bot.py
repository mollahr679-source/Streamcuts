import os
import logging
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Environment Variables (হোস্টিং সার্ভারে সেট করবেন)
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
GH_TOKEN = os.getenv("GH_TOKEN", "").strip()  # GitHub Personal Access Token (repo + workflow/actions)
GH_REPO = os.getenv("GH_REPO", "mollahr679-source/Streamcuts").strip()
WORKFLOW_FILE = os.getenv("WORKFLOW_FILE", "record.yml").strip()
GH_REF = os.getenv("GH_REF", "main").strip()

UPSTASH_URL = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
UPSTASH_TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()


def trigger_github_workflow(stream_url: str, duration: str = "", filename: str = "") -> tuple[bool, str]:
    """Streamcuts রিপোজিটরির record.yml ওয়ার্কফ্লো ট্রিগার করে।"""
    if not GH_TOKEN:
        return False, "GH_TOKEN সেট করা হয়নি।"

    api_url = f"https://api.github.com/repos/{GH_REPO}/actions/workflows/{WORKFLOW_FILE}/dispatches"
    headers = {
        "Authorization": f"Bearer {GH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    # record.yml-এ যে input নামগুলো ব্যবহার করবেন, প্রয়োজনে সেগুলোর সাথে মিলিয়ে নেবেন
    inputs = {
        "url": stream_url,
    }
    if duration:
        inputs["duration"] = duration
    if filename:
        inputs["filename"] = filename

    payload = {
        "ref": GH_REF,
        "inputs": inputs,
    }

    try:
        res = requests.post(api_url, headers=headers, json=payload, timeout=20)
        if res.status_code in (200, 201, 204):
            return True, "GitHub Actions ওয়ার্কফ্লো সফলভাবে শুরু হয়েছে।"
        return False, f"GitHub API ত্রুটি ({res.status_code}): {res.text}"
    except Exception as exc:
        return False, f"রিকোয়েস্ট ব্যর্থ হয়েছে: {exc}"


def get_upstash_status(key: str = "streamcuts:status") -> str:
    """Upstash Redis REST API থেকে স্ট্যাটাস পড়ে।"""
    if not UPSTASH_URL or not UPSTASH_TOKEN:
        return "Upstash Redis কনফিগারেশন পাওয়া যায়নি।"

    url = f"{UPSTASH_URL}/get/{key}"
    headers = {"Authorization": f"Bearer {UPSTASH_TOKEN}"}

    try:
        res = requests.get(url, headers=headers, timeout=15)
        if res.status_code == 200:
            data = res.json()
            value = data.get("result")
            if value:
                return f"📊 স্ট্যাটাস:\n{value}"
            return "ℹ️ বর্তমানে Upstash Redis-এ কোনো সক্রিয় স্ট্যাটাস নেই।"
        return f"Upstash ত্রুটি ({res.status_code}): {res.text}"
    except Exception as exc:
        return f"Upstash সংযোগে সমস্যা হয়েছে: {exc}"


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = (
        "👋 **Streamcuts Bot**-এ স্বাগতম!\n\n"
        "বড় স্ট্রিম রেকর্ডিং ও আপলোড GitHub Actions এবং GoFile-এ সম্পন্ন হয়, আর এই বট থেকে আপনি সহজেই কন্ট্রোল ও স্ট্যাটাস দেখতে পারবেন।\n\n"
        "কমান্ডসমূহ:\n"
        "• `/record <stream_url> [duration] [filename]` — রেকর্ডিং শুরু করুন\n"
        "• `/status` — সর্বশেষ স্ট্যাটাস দেখুন\n"
        "• `/help` — সাহায্য দেখুন"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = (
        "🛠 **ব্যবহারের নিয়ম:**\n"
        "1. `/record https://example.com/live.m3u8` — শুধু লিংক দিয়ে শুরু করুন\n"
        "2. `/record https://example.com/live.m3u8 3600 match1` — সময় ও ফাইলের নামসহ শুরু করুন\n"
        "3. `/status` — Upstash থেকে বর্তমান অবস্থা জানুন"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    status_text = get_upstash_status()
    await update.message.reply_text(status_text)


async def record_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text(
            "⚠️ অনুগ্রহ করে একটি স্ট্রিম লিংক দিন।\nউদাহরণ: `/record https://example.com/stream.m3u8`",
            parse_mode="Markdown",
        )
        return

    stream_url = context.args[0].strip()
    duration = context.args[1].strip() if len(context.args) > 1 else ""
    filename = context.args[2].strip() if len(context.args) > 2 else ""

    await update.message.reply_text("⏳ GitHub Actions-এ রেকর্ডিং ট্রিগার করা হচ্ছে...")
    ok, info = trigger_github_workflow(stream_url=stream_url, duration=duration, filename=filename)
    if ok:
        await update.message.reply_text(f"✅ {info}\n🔗 রিপোজিটরি: `{GH_REPO}`", parse_mode="Markdown")
    else:
        await update.message.reply_text(f"❌ {info}")


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN এনভায়রনমেন্ট ভ্যারিয়েবল সেট করা নেই!")

    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("record", record_cmd))

    logger.info("Streamcuts Bot চালু হচ্ছে...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
