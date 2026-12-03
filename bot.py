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

# হোস্টিং বা এনভায়রনমেন্ট ভ্যারিয়েবলে সেট করবেন
BOT_TOKEN = os.getenv("BOT_TOKEN", "9146893305:AAEn-8jjrMtN_tTkVIZXCWsV0mbaaMqZ8iM").strip()
GH_TOKEN = os.getenv("GH_TOKEN", "").strip()
GH_REPO = os.getenv("GH_REPO", "mollahr679-source/Streamcuts").strip()
WORKFLOW_FILE = os.getenv("WORKFLOW_FILE", "record.yml").strip()
GH_REF = os.getenv("GH_REF", "main").strip()

UPSTASH_URL = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
UPSTASH_TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()


def start_workflow(url: str, duration: str = "", name: str = "") -> tuple[bool, str]:
    if not GH_TOKEN:
        return False, "GH_TOKEN সেট করা হয়নি।"

    endpoint = f"https://api.github.com/repos/{GH_REPO}/actions/workflows/{WORKFLOW_FILE}/dispatches"
    headers = {
        "Authorization": f"Bearer {GH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    inputs = {"url": url}
    if duration:
        inputs["duration"] = duration
    if name:
        inputs["name"] = name

    try:
        resp = requests.post(
            endpoint,
            headers=headers,
            json={"ref": GH_REF, "inputs": inputs},
            timeout=20,
        )
        if resp.status_code in (200, 201, 204):
            return True, "ওয়ার্কফ্লো সফলভাবে শুরু হয়েছে।"
        return False, f"GitHub ত্রুটি ({resp.status_code}): {resp.text}"
    except Exception as e:
        return False, f"সংযোগে সমস্যা: {e}"


def fetch_status(key: str = "streamcuts:status") -> str:
    if not UPSTASH_URL or not UPSTASH_TOKEN:
        return "Upstash Redis কনফিগারেশন পাওয়া যায়নি।"

    try:
        resp = requests.get(
            f"{UPSTASH_URL}/get/{key}",
            headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"},
            timeout=15,
        )
        if resp.status_code == 200:
            val = resp.json().get("result")
            return f"📊 বর্তমান স্ট্যাটাস:\n{val}" if val else "ℹ️ বর্তমানে কোনো লাইভ স্ট্যাটাস নেই।"
        return f"Upstash ত্রুটি ({resp.status_code}): {resp.text}"
    except Exception as e:
        return f"Upstash পড়তে সমস্যা হয়েছে: {e}"


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "🤖 **নতুন Streamcuts Bot রেডি!**\n\n"
        "ব্যবহারযোগ্য কমান্ড:\n"
        "• `/record <stream_url> [duration] [name]` — রেকর্ডিং শুরু করুন\n"
        "• `/status` — লাইভ স্ট্যাটাস দেখুন\n"
        "• `/help` — সাহায্য দেখুন"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "📌 **কমান্ড গাইড:**\n"
        "• `/record https://example.com/live.m3u8`\n"
        "• `/record https://example.com/live.m3u8 7200 match_01`\n"
        "• `/status`"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(fetch_status())


async def cmd_record(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text(
            "⚠️ স্ট্রিম লিংক দিন।\nউদাহরণ: `/record https://example.com/stream.m3u8`",
            parse_mode="Markdown",
        )
        return

    url = context.args[0].strip()
    duration = context.args[1].strip() if len(context.args) > 1 else ""
    name = context.args[2].strip() if len(context.args) > 2 else ""

    await update.message.reply_text("⏳ রেকর্ডিং ওয়ার্কফ্লো চালু করা হচ্ছে...")
    ok, msg = start_workflow(url=url, duration=duration, name=name)
    if ok:
        await update.message.reply_text(f"✅ {msg}")
    else:
        await update.message.reply_text(f"❌ {msg}")


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN সেট করা হয়নি!")

    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("record", cmd_record))

    logger.info("Bot polling started...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
