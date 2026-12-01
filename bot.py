import os
import re
import discord
from dotenv import load_dotenv
from google import genai

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError("Missing DISCORD_TOKEN or GEMINI_API_KEY in .env")

MODEL_NAME = "gemini-4-hydrogen"

intents = discord.Intents.default()
intents.message_content = True

discord_client = discord.Client(intents=intents)
gemini_client = genai.Client(api_key=GEMINI_API_KEY)


def strip_bot_mention(content: str, bot_id: int, bot_names: set[str]) -> str:
    cleaned = re.sub(rf"<@!?{bot_id}>", "", content).strip()
    lowered = cleaned.lower()
    for name in sorted(bot_names, key=len, reverse=True):
        prefix = f"@{name.lower()}"
        if lowered.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
            break
    return cleaned


async def send_in_chunks(channel: discord.abc.Messageable, text: str, reply_to: discord.Message):
    limit = 2000
    if len(text) <= limit:
        await reply_to.reply(text, mention_author=False)
        return

    chunks = [text[i : i + limit] for i in range(0, len(text), limit)]
    await reply_to.reply(chunks[0], mention_author=False)
    for chunk in chunks[1:]:
        await channel.send(chunk)


@discord_client.event
async def on_ready():
    print(f"[ONLINE] Logged in as {discord_client.user} (ID: {discord_client.user.id})")


@discord_client.event
async def on_disconnect():
    print("[DISCONNECTED] Lost connection to Discord. Reconnecting...")


@discord_client.event
async def on_resumed():
    print("[RESUMED] Reconnected to Discord!")


@discord_client.event
async def on_message(message: discord.Message):
    if message.author.bot or discord_client.user is None:
        return

    guild_name = message.guild.name if message.guild else "DM"
    print(f"[{guild_name}] #{message.channel} {message.author}: {message.content}")

    bot_names = {discord_client.user.name, discord_client.user.display_name}
    if message.guild and message.guild.me:
        bot_names.add(message.guild.me.display_name)

    content_lower = message.content.lower()
    is_mentioned = discord_client.user in message.mentions or any(
        content_lower.startswith(f"@{name.lower()}") for name in bot_names
    )
    if not is_mentioned:
        return

    display_name = (
        message.guild.me.display_name
        if (message.guild and message.guild.me)
        else discord_client.user.display_name
    )

    prompt = strip_bot_mention(message.content, discord_client.user.id, bot_names)
    if not prompt:
        try:
            await message.reply(
                f"Ask me a question after mentioning me, like `@{display_name} what is a black hole?`",
                mention_author=False,
            )
        except discord.Forbidden as exc:
            print(f"Missing Discord permissions in #{message.channel}: {exc}")
        return

    try:
        async with message.channel.typing():
            response = await gemini_client.aio.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
            )
            answer = (response.text or "").strip() or "I didn't get a text response back."
            await send_in_chunks(message.channel, answer, message)
    except discord.Forbidden as exc:
        print(f"Missing Discord permissions in #{message.channel}: {exc}")
    except Exception as exc:
        print(f"Gemini error: {exc!r}")
        await message.reply(f"Something went wrong talking to Gemini: {exc}", mention_author=False)


print("Starting Gemini Discord bot...")
discord_client.run(DISCORD_TOKEN, reconnect=True)