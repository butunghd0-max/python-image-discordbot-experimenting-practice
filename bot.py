"""
Discord bot — transforms photos into AI-generated images using Google Gemini (free).
Run: python bot.py | Commands: /transform, /compare, /randomstyle, /transform_all, react 🎨
"""

import os
import io
import random
import asyncio

import discord
from discord import app_commands
from dotenv import load_dotenv

from image_transform import transform_image, create_comparison, TransformError

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GALLERY_CHANNEL_NAME = os.getenv("GALLERY_CHANNEL", "ai-gallery")

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is not set. Check your .env file.")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is not set. Check your .env file.")

intents = discord.Intents.default()
intents.message_content = True
intents.reactions = True

client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)

# Add/remove/edit presets here — they show up as choices in slash commands
STYLE_PRESETS = {
    "anime": "Transform this photo into an anime style illustration with vibrant colors, cel shading, detailed anime art",
    "oil painting": "Transform this photo into a classical oil painting with rich textures, museum quality, painterly brushstrokes",
    "cyberpunk": "Transform this photo into a cyberpunk style image with neon lights, futuristic feel, glowing edges, sci-fi aesthetic",
    "watercolor": "Transform this photo into a watercolor painting with soft washes, delicate colors, artistic watercolor style",
    "pixel art": "Transform this photo into pixel art style, 16-bit retro game aesthetic, pixelated",
    "sketch": "Transform this photo into a pencil sketch, detailed line drawing, charcoal sketch style",
    "3d render": "Transform this photo into a 3D rendered character, high quality 3D art, modern CGI, Pixar style",
    "fantasy": "Transform this photo into fantasy art style with magical atmosphere, epic fantasy illustration, detailed",
    "pop art": "Transform this photo into pop art style with bold colors, comic book aesthetic, Andy Warhol inspired",
    "ghibli": "Transform this photo into Studio Ghibli anime style, whimsical, hand-painted, Hayao Miyazaki aesthetic",
}

STYLE_CHOICES = [
    app_commands.Choice(name=style.title(), value=style)
    for style in STYLE_PRESETS.keys()
]


def resolve_prompt(prompt: str = None) -> tuple[str, str]:
    """Returns (resolved_prompt, style_label)."""
    if prompt and prompt.lower() in STYLE_PRESETS:
        return STYLE_PRESETS[prompt.lower()], prompt.title()
    elif prompt:
        return f"Transform this photo: {prompt}", "Custom"
    else:
        return (
            "Transform this photo into an AI generated artistic portrait, "
            "highly detailed, beautiful lighting"
        ), "Default"


def find_gallery_channel(guild: discord.Guild) -> discord.TextChannel | None:
    for channel in guild.text_channels:
        if channel.name == GALLERY_CHANNEL_NAME:
            return channel
    return None


async def post_to_gallery(guild, image_bytes, style_label, user, filename="transformed.png"):
    """Auto-post to #ai-gallery if the channel exists."""
    gallery = find_gallery_channel(guild)
    if not gallery:
        return
    try:
        embed = discord.Embed(
            title=f"🎨 {style_label} Transformation",
            color=discord.Color.from_rgb(138, 43, 226),
        )
        embed.set_image(url=f"attachment://{filename}")
        embed.set_footer(text=f"By {user.display_name}")
        await gallery.send(embed=embed, file=discord.File(io.BytesIO(image_bytes), filename=filename))
    except discord.Forbidden:
        pass


async def add_voting_reactions(message: discord.Message):
    try:
        await message.add_reaction("👍")
        await message.add_reaction("👎")
    except discord.Forbidden:
        pass


# ── /transform ────────────────────────────────────────────────────
@tree.command(name="transform", description="Transform a photo into an AI-generated image! ✨")
@app_commands.describe(
    image="Upload the photo you want to transform",
    prompt="Style or description (e.g. 'anime', 'oil painting', 'cyberpunk') — or write your own!",
)
@app_commands.choices(prompt=STYLE_CHOICES)
async def transform_command(interaction: discord.Interaction, image: discord.Attachment, prompt: str = None):
    if not image.content_type or not image.content_type.startswith("image/"):
        await interaction.response.send_message("❌ Please upload an image (PNG, JPG, etc.).", ephemeral=True)
        return

    resolved_prompt, style_label = resolve_prompt(prompt)
    await interaction.response.defer(thinking=True)

    try:
        image_bytes = await image.read()
        result_bytes = await transform_image(image_bytes, GEMINI_API_KEY, resolved_prompt)

        embed = discord.Embed(title="✨ AI Transformation Complete!", color=discord.Color.from_rgb(138, 43, 226))
        embed.add_field(name="Style", value=style_label, inline=True)
        embed.add_field(name="Powered by", value="Google Gemini ✨", inline=True)
        embed.set_image(url="attachment://transformed.png")
        embed.set_footer(text=f"Requested by {interaction.user.display_name} • React 👍/👎 to vote!")

        msg = await interaction.followup.send(
            embed=embed, file=discord.File(io.BytesIO(result_bytes), filename="transformed.png"), wait=True
        )
        await add_voting_reactions(msg)
        await post_to_gallery(interaction.guild, result_bytes, style_label, interaction.user)

    except TransformError as e:
        await interaction.followup.send(f"❌ **Transformation failed:**\n```{e}```\nTry again in a moment!")
    except Exception as e:
        await interaction.followup.send(f"❌ **Something went wrong:**\n```{type(e).__name__}: {e}```")


# ── /compare (side-by-side before/after) ──────────────────────────
@tree.command(name="compare", description="See before/after side-by-side! 🔄")
@app_commands.describe(
    image="Upload the photo you want to transform",
    prompt="Style or description — or pick a preset!",
)
@app_commands.choices(prompt=STYLE_CHOICES)
async def compare_command(interaction: discord.Interaction, image: discord.Attachment, prompt: str = None):
    if not image.content_type or not image.content_type.startswith("image/"):
        await interaction.response.send_message("❌ Please upload an image!", ephemeral=True)
        return

    resolved_prompt, style_label = resolve_prompt(prompt)
    await interaction.response.defer(thinking=True)

    try:
        original_bytes = await image.read()
        result_bytes = await transform_image(original_bytes, GEMINI_API_KEY, resolved_prompt)
        comparison_bytes = create_comparison(original_bytes, result_bytes)

        embed = discord.Embed(title="🔄 Before & After", color=discord.Color.from_rgb(0, 188, 212))
        embed.add_field(name="Style", value=style_label, inline=True)
        embed.set_image(url="attachment://comparison.png")
        embed.set_footer(text=f"Requested by {interaction.user.display_name} • React 👍/👎 to vote!")

        msg = await interaction.followup.send(
            embed=embed, file=discord.File(io.BytesIO(comparison_bytes), filename="comparison.png"), wait=True
        )
        await add_voting_reactions(msg)
        await post_to_gallery(interaction.guild, comparison_bytes, f"{style_label} (Compare)", interaction.user, "comparison.png")

    except TransformError as e:
        await interaction.followup.send(f"❌ **Transformation failed:**\n```{e}```")
    except Exception as e:
        await interaction.followup.send(f"❌ **Error:**\n```{type(e).__name__}: {e}```")


# ── /randomstyle ──────────────────────────────────────────────────
@tree.command(name="randomstyle", description="Random style surprise! 🎲")
@app_commands.describe(image="Upload the photo you want to transform")
async def randomstyle_command(interaction: discord.Interaction, image: discord.Attachment):
    if not image.content_type or not image.content_type.startswith("image/"):
        await interaction.response.send_message("❌ Please upload an image!", ephemeral=True)
        return

    style_name = random.choice(list(STYLE_PRESETS.keys()))
    resolved_prompt = STYLE_PRESETS[style_name]
    style_label = style_name.title()

    await interaction.response.defer(thinking=True)

    try:
        image_bytes = await image.read()
        result_bytes = await transform_image(image_bytes, GEMINI_API_KEY, resolved_prompt)

        embed = discord.Embed(
            title="🎲 Random Style Surprise!",
            description=f"The wheel landed on... **{style_label}**!",
            color=discord.Color.from_rgb(255, 152, 0),
        )
        embed.set_image(url="attachment://transformed.png")
        embed.set_footer(text=f"Requested by {interaction.user.display_name} • React 👍/👎 to vote!")

        msg = await interaction.followup.send(
            embed=embed, file=discord.File(io.BytesIO(result_bytes), filename="transformed.png"), wait=True
        )
        await add_voting_reactions(msg)
        await post_to_gallery(interaction.guild, result_bytes, f"🎲 {style_label}", interaction.user)

    except TransformError as e:
        await interaction.followup.send(f"❌ **Transformation failed:**\n```{e}```")
    except Exception as e:
        await interaction.followup.send(f"❌ **Error:**\n```{type(e).__name__}: {e}```")


# ── /transform_all (all 10 styles) ────────────────────────────────
# NOTE: this uses 10 API calls — takes about a minute
@tree.command(name="transform_all", description="Apply ALL 10 styles at once! 🌈 (takes a minute)")
@app_commands.describe(image="Upload the photo you want to transform")
async def transform_all_command(interaction: discord.Interaction, image: discord.Attachment):
    if not image.content_type or not image.content_type.startswith("image/"):
        await interaction.response.send_message("❌ Please upload an image!", ephemeral=True)
        return

    await interaction.response.defer(thinking=True)

    try:
        image_bytes = await image.read()

        await interaction.followup.send(
            f"🌈 **Applying all {len(STYLE_PRESETS)} styles...** This will take about a minute!\n"
            "I'll send each one as it finishes."
        )

        for style_name, style_prompt in STYLE_PRESETS.items():
            try:
                result_bytes = await transform_image(image_bytes, GEMINI_API_KEY, style_prompt)
                filename = f"{style_name.replace(' ', '_')}.png"

                embed = discord.Embed(
                    title=f"🎨 {style_name.title()}",
                    color=discord.Color.from_rgb(random.randint(100, 255), random.randint(100, 255), random.randint(100, 255)),
                )
                embed.set_image(url=f"attachment://{filename}")

                msg = await interaction.channel.send(embed=embed, file=discord.File(io.BytesIO(result_bytes), filename=filename))
                await add_voting_reactions(msg)
                await post_to_gallery(interaction.guild, result_bytes, style_name.title(), interaction.user, filename)
                await asyncio.sleep(1)

            except TransformError as e:
                await interaction.channel.send(f"⚠️ **{style_name.title()}** failed: `{e}`")
                continue

        await interaction.channel.send(f"✅ **All done!** {len(STYLE_PRESETS)} styles applied. Vote on your favorites with 👍/👎!")

    except Exception as e:
        await interaction.followup.send(f"❌ **Something went wrong:**\n```{type(e).__name__}: {e}```")


# ── 🎨 React-to-transform ────────────────────────────────────────
# React with 🎨 on any message that has an image to auto-transform it
@client.event
async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
    if payload.user_id == client.user.id:
        return
    if str(payload.emoji) != "🎨":
        return

    channel = client.get_channel(payload.channel_id)
    if not channel:
        return

    try:
        message = await channel.fetch_message(payload.message_id)
    except discord.NotFound:
        return

    image_attachment = None
    for att in message.attachments:
        if att.content_type and att.content_type.startswith("image/"):
            image_attachment = att
            break

    if not image_attachment:
        return

    async with channel.typing():
        try:
            image_bytes = await image_attachment.read()
            result_bytes = await transform_image(image_bytes, GEMINI_API_KEY)

            user = client.get_user(payload.user_id) or await client.fetch_user(payload.user_id)

            embed = discord.Embed(
                title="🎨 React Transform!",
                description=f"{user.mention} reacted with 🎨",
                color=discord.Color.from_rgb(76, 175, 80),
            )
            embed.set_image(url="attachment://transformed.png")
            embed.set_footer(text="React 👍/👎 to vote!")

            msg = await message.reply(embed=embed, file=discord.File(io.BytesIO(result_bytes), filename="transformed.png"))
            await add_voting_reactions(msg)

            if message.guild:
                await post_to_gallery(message.guild, result_bytes, "React Transform", user)

        except TransformError as e:
            await channel.send(f"❌ React transform failed: `{e}`", reference=message)
        except Exception:
            pass


@client.event
async def on_ready():
    await tree.sync()
    print(f"──────────────────────────────────────────────")
    print(f"  🤖 {client.user} is online")
    print(f"  📌 /transform  /compare  /randomstyle  /transform_all")
    print(f"  🎨 {len(STYLE_PRESETS)} styles | React 🎨 to transform | Gallery: #{GALLERY_CHANNEL_NAME}")
    print(f"  ⚡ Powered by Google Gemini (FREE!)")
    print(f"──────────────────────────────────────────────")


if __name__ == "__main__":
    client.run(DISCORD_TOKEN)
