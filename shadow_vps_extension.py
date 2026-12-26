"""ProxyNodes SHADOW VPS Discord slash-command extension.

Loaded by bot.py after its existing database/runtime helpers are initialized.
All VPS actions are delegated to the existing LXC/LXD backend; no simulated
container state is used here.
"""
from __future__ import annotations

import asyncio
import shlex
from datetime import datetime
from typing import Any, Optional

import discord
from discord import app_commands

import __main__ as core


def _is_admin(user_id: int) -> bool:
    checker = getattr(core, "is_admin_user_id", None)
    return bool(checker and checker(str(user_id)))


def _get_vps(owner_id: int, vps_id: int) -> Optional[dict[str, Any]]:
    getter = getattr(core, "get_vps_by_id", None)
    if not getter:
        return None
    vps = getter(int(vps_id))
    if not vps:
        return None
    if str(vps.get("user_id")) != str(owner_id) and not _is_admin(owner_id):
        return None
    return vps


def _node_name(vps: dict[str, Any]) -> str:
    node = core.get_node(int(vps.get("node_id") or 1))
    return str((node or {}).get("name") or "Unknown node")


async def _actual_state(vps: dict[str, Any]) -> tuple[str, str]:
    name = str(vps["container_name"])
    node_id = int(vps.get("node_id") or 1)
    raw = await core.execute_lxc(
        name, f"info {shlex.quote(name)}", node_id=node_id, timeout=30
    )
    text = str(raw or "")
    lowered = text.lower()
    if "status: running" in lowered or "state: running" in lowered:
        return "running", text
    if "status: stopped" in lowered or "state: stopped" in lowered:
        return "stopped", text
    if "status: starting" in lowered or "state: starting" in lowered:
        return "starting", text
    if "status: stopping" in lowered or "state: stopping" in lowered:
        return "stopping", text
    return "unknown", text


def _status_label(state: str) -> str:
    return {
        "running": "🟢 RUNNING",
        "stopped": "🔴 STOPPED",
        "starting": "🟡 STARTING",
        "stopping": "🟡 STOPPING",
    }.get(state, "⚫ UNKNOWN")


def _dashboard_embed(vps: dict[str, Any], state: str) -> discord.Embed:
    embed = discord.Embed(
        title=f"ProxyNodes • {vps.get('container_name', 'VPS')}",
        description=f"{_status_label(state)}  •  {_node_name(vps)}",
        colour=discord.Colour.from_rgb(0, 190, 220),
        timestamp=datetime.now().astimezone(),
    )
    embed.add_field(
        name="ALLOCATION",
        value=(
            f"RAM: **{vps.get('ram', 'Unknown')}**\n"
            f"CPU: **{vps.get('cpu', 'Unknown')} vCPU**\n"
            f"Disk: **{vps.get('storage', 'Unknown')}**\n"
            f"OS: `{vps.get('os_version', 'Unknown')}`"
        ),
        inline=True,
    )
    expiry = vps.get("expiration_date") or "No expiration"
    embed.add_field(
        name="LIFETIME",
        value=f"VPS ID: `#{vps.get('id', '—')}`\nExpires: **{expiry}**",
        inline=True,
    )
    embed.set_footer(text="ProxyNodes SHADOW VPS • Made by ShadowBossALT")
    return embed


class VPSDashboard(discord.ui.View):
    def __init__(self, owner_id: int, vps_id: int):
        super().__init__(timeout=300)
        self.owner_id = int(owner_id)
        self.vps_id = int(vps_id)

    async def _authorize(self, interaction: discord.Interaction) -> Optional[dict[str, Any]]:
        vps = _get_vps(interaction.user.id, self.vps_id)
        if not vps:
            await interaction.response.send_message(
                "Access denied or VPS record not found.", ephemeral=True
            )
            return None
        if interaction.user.id != self.owner_id and not _is_admin(interaction.user.id):
            await interaction.response.send_message(
                "This dashboard belongs to another user.", ephemeral=True
            )
            return None
        return vps

    async def _run_power(self, interaction: discord.Interaction, action: str):
        vps = await self._authorize(interaction)
        if not vps:
            return
        await interaction.response.defer()
        name = str(vps["container_name"])
        node_id = int(vps.get("node_id") or 1)
        try:
            await core.execute_lxc(
                name, f"{action} {shlex.quote(name)}", node_id=node_id, timeout=180
            )
            await asyncio.sleep(1)
            state, _ = await _actual_state(vps)
            await interaction.edit_original_response(
                embed=_dashboard_embed(vps, state), view=self
            )
        except Exception as exc:
            await interaction.followup.send(
                f"VPS operation failed: `{str(exc)[:900]}`", ephemeral=True
            )

    @discord.ui.button(label="Start", emoji="▶️", style=discord.ButtonStyle.success, row=0)
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._run_power(interaction, "start")

    @discord.ui.button(label="Stop", emoji="⏹️", style=discord.ButtonStyle.danger, row=0)
    async def stop_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._run_power(interaction, "stop")

    @discord.ui.button(label="Restart", emoji="🔄", style=discord.ButtonStyle.primary, row=0)
    async def restart_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._run_power(interaction, "restart")

    @discord.ui.button(label="Refresh", emoji="↻", style=discord.ButtonStyle.secondary, row=1)
    async def refresh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        vps = await self._authorize(interaction)
        if not vps:
            return
        await interaction.response.defer()
        try:
            state, _ = await _actual_state(vps)
            await interaction.edit_original_response(
                embed=_dashboard_embed(vps, state), view=self
            )
        except Exception as exc:
            await interaction.followup.send(
                f"Could not refresh live VPS state: `{str(exc)[:900]}`",
                ephemeral=True,
            )


vps_group = app_commands.Group(name="vps", description="Manage your ProxyNodes VPS instances")


@vps_group.command(name="list", description="List VPS instances you own")
async def vps_list(interaction: discord.Interaction):
    rows = core.get_vps_data().get(str(interaction.user.id), [])
    if not rows and _is_admin(interaction.user.id):
        rows = [v for items in core.get_vps_data().values() for v in items]
    if not rows:
        await interaction.response.send_message(
            "You do not currently own a VPS.", ephemeral=True
        )
        return
    lines = []
    for vps in rows[:20]:
        state, _ = await _actual_state(vps)
        lines.append(
            f"**#{vps.get('id')}** `{vps.get('container_name')}` — {_status_label(state)}"
        )
    embed = discord.Embed(
        title="ProxyNodes • Your VPS",
        description="\n".join(lines),
        colour=discord.Colour.from_rgb(0, 190, 220),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@vps_group.command(name="info", description="Show live information about a VPS")
@app_commands.describe(vps_id="Numeric VPS ID")
async def vps_info(interaction: discord.Interaction, vps_id: int):
    vps = _get_vps(interaction.user.id, vps_id)
    if not vps:
        await interaction.response.send_message(
            "VPS not found or you do not have permission to view it.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    try:
        state, _ = await _actual_state(vps)
        await interaction.followup.send(embed=_dashboard_embed(vps, state), ephemeral=True)
    except Exception as exc:
        await interaction.followup.send(
            f"Could not read live container state: `{str(exc)[:900]}`",
            ephemeral=True,
        )


@vps_group.command(name="manage", description="Open the interactive VPS power dashboard")
@app_commands.describe(vps_id="Numeric VPS ID")
async def vps_manage(interaction: discord.Interaction, vps_id: int):
    vps = _get_vps(interaction.user.id, vps_id)
    if not vps:
        await interaction.response.send_message(
            "VPS not found or you do not have permission to manage it.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    try:
        state, _ = await _actual_state(vps)
        await interaction.followup.send(
            embed=_dashboard_embed(vps, state),
            view=VPSDashboard(interaction.user.id, vps_id),
            ephemeral=True,
        )
    except Exception as exc:
        await interaction.followup.send(
            f"Could not load live VPS dashboard: `{str(exc)[:900]}`",
            ephemeral=True,
        )


@vps_group.command(name="password", description="Regenerate the root password and send it privately")
@app_commands.describe(vps_id="Numeric VPS ID")
async def vps_password(interaction: discord.Interaction, vps_id: int):
    vps = _get_vps(interaction.user.id, vps_id)
    if not vps:
        await interaction.response.send_message(
            "VPS not found or you do not have permission to access it.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    try:
        dm_channel = await interaction.user.create_dm()
        password = core.generate_strong_password()
        ok, result = await core.configure_ssh(
            str(vps["container_name"]), int(vps.get("node_id") or 1), password
        )
        if not ok:
            raise RuntimeError(str(result))
        try:
            await dm_channel.send(
                f"ProxyNodes VPS `#{vps_id}` root password has been regenerated.\n"
                f"Username: `root`\nPassword: `{password}`"
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "Your DMs are closed. Open DMs and run this command again; the new password was not delivered.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            "A new root password was sent to your private Discord DMs.", ephemeral=True
        )
    except Exception as exc:
        await interaction.followup.send(
            f"Password regeneration failed: `{str(exc)[:900]}`", ephemeral=True
        )



@vps_group.command(name="renew", description="Renew your VPS using the configured renewal policy")
@app_commands.describe(vps_id="Numeric VPS ID")
async def vps_renew(interaction: discord.Interaction, vps_id: int):
    vps = _get_vps(interaction.user.id, vps_id)
    if not vps:
        await interaction.response.send_message(
            "VPS not found or you do not have permission to renew it.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    try:
        ok, message = await core.process_vps_renewal(
            vps, getattr(core, "VPS_RENEWAL_DAYS", 30), user_initiated=True
        )
        if ok:
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.followup.send(message, ephemeral=True)
    except Exception as exc:
        await interaction.followup.send(
            f"Renewal failed: `{str(exc)[:900]}`", ephemeral=True
        )


@vps_group.command(name="stats", description="Show live resource statistics for your VPS")
@app_commands.describe(vps_id="Numeric VPS ID")
async def vps_stats(interaction: discord.Interaction, vps_id: int):
    vps = _get_vps(interaction.user.id, vps_id)
    if not vps:
        await interaction.response.send_message(
            "VPS not found or you do not have permission to view it.", ephemeral=True
        )
        return
    await interaction.response.defer(ephemeral=True)
    try:
        name = str(vps["container_name"])
        node_id = int(vps.get("node_id") or 1)
        state, info = await _actual_state(vps)
        usage = "Live usage is not exposed by the current node adapter."
        try:
            stats = await core.get_container_stats(name, node_id)
            if isinstance(stats, dict):
                usage = "\\n".join(
                    f"{key}: **{value}**" for key, value in stats.items()
                )[:1500]
        except Exception:
            pass
        embed = _dashboard_embed(vps, state)
        embed.add_field(name="LIVE USAGE", value=usage, inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)
    except Exception as exc:
        await interaction.followup.send(
            f"Stats query failed: `{str(exc)[:900]}`", ephemeral=True
        )


@vps_group.command(name="about", description="Show ProxyNodes SHADOW VPS information")
async def vps_about(interaction: discord.Interaction):
    embed = discord.Embed(
        title="ProxyNodes • SHADOW VPS",
        description="Real LXC/LXD VPS management from Discord.\n\n"
                    "Developer: **ShadowBossALT**",
        colour=discord.Colour.from_rgb(0, 190, 220),
    )
    embed.add_field(name="Commands", value="`/vps list` • `/vps info` • `/vps manage`\n"
                    "`/vps stats` • `/vps password` • `/vps renew`", inline=False)
    await interaction.response.send_message(embed=embed, ephemeral=True)


invites_command = app_commands.Command(
    name="invites",
    description="Show your valid invites and the next VPS reward",
    callback=None,
)


async def _invites_callback(interaction: discord.Interaction):
    if interaction.guild_id is None:
        await interaction.response.send_message(
            "Use this command inside your Discord server.", ephemeral=True
        )
        return
    conn = core.get_db()
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM invite_referrals "
            "WHERE guild_id=? AND inviter_id=? AND left_at IS NULL",
            (str(interaction.guild_id), str(interaction.user.id)),
        ).fetchone()
        valid = int(row[0] or 0)
        next_reward = conn.execute(
            "SELECT min_invites, ram_gb, cpu_cores, disk_gb, name "
            "FROM invite_rewards WHERE enabled=1 AND min_invites>? "
            "ORDER BY min_invites LIMIT 1",
            (valid,),
        ).fetchone()
    finally:
        conn.close()
    if next_reward:
        remaining = int(next_reward["min_invites"]) - valid
        next_text = (
            f"**{remaining}** more valid invite(s)\n"
            f"Reward: **{next_reward['ram_gb']}GB RAM / "
            f"{next_reward['cpu_cores']} CPU / {next_reward['disk_gb']}GB Disk**"
        )
    else:
        next_text = "You have reached every currently enabled reward tier."
    embed = discord.Embed(
        title="ProxyNodes • Invite Rewards",
        description=f"Valid invites: **{valid}**\n\nNext reward:\n{next_text}",
        colour=discord.Colour.from_rgb(0, 190, 220),
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


invites_command.callback = _invites_callback


admin_group = app_commands.Group(name="admin", description="ProxyNodes administrator tools")


@admin_group.command(name="nodes", description="List configured VPS nodes")
async def admin_nodes(interaction: discord.Interaction):
    if not _is_admin(interaction.user.id):
        await interaction.response.send_message("Administrator permission required.", ephemeral=True)
        return
    try:
        nodes = core.get_nodes()
        lines = [
            f"**{node.get('name', 'Node')}** — "
            f"{'Local' if node.get('is_local') else 'Remote'} — "
            f"Capacity: {node.get('total_vps', 'Unknown')} VPS"
            for node in nodes
        ]
        embed = discord.Embed(
            title="ProxyNodes • Node Inventory",
            description="\\n".join(lines) or "No nodes configured.",
            colour=discord.Colour.from_rgb(0, 190, 220),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
    except Exception as exc:
        await interaction.response.send_message(
            f"Could not list nodes: `{str(exc)[:900]}`", ephemeral=True
        )


async def setup(bot: commands.Bot):
    if not any(c.name == "vps" for c in bot.tree.get_commands()):
        bot.tree.add_command(vps_group)
    if not any(c.name == "admin" for c in bot.tree.get_commands()):
        bot.tree.add_command(admin_group)
    if not any(c.name == "invites" for c in bot.tree.get_commands()):
        bot.tree.add_command(invites_command)

    @bot.listen("on_ready")
    async def _proxynodes_sync_slash_commands():
        try:
            await bot.tree.sync()
            core.logger.info("ProxyNodes slash commands synchronized.")
        except Exception:
            core.logger.exception("ProxyNodes slash command synchronization failed.")
