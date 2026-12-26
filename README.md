# ProxyNodes SHADOW VPS

**Developer:** Made by ShadowBossALT  
**Repository:** https://github.com/shadowboss092-design/NVM-v3

ProxyNodes SHADOW VPS extends the existing NVM-v3 LXC/LXD Discord VPS manager. The upgrade is additive: it retains the legacy bot, SQLite VPS database, existing node adapter, prefix commands, and deployment workflows while adding a separately maintained slash-command extension.

## Current implementation

### Existing platform retained
- LXC/LXD container lifecycle and provisioning.
- SQLite VPS, node, invite referral, invite reward, and audit records.
- Existing interactive prefix-command workflows and multi-node adapter.
- Existing resource allocation, OS image validation, expiration, port forwarding, backup, and recovery features.

### Added ProxyNodes extension
- `/vps list` — list VPS records and query actual container state.
- `/vps info <vps_id>` — show live VPS status and saved allocation.
- `/vps manage <vps_id>` — interactive Start, Stop, Restart, and Refresh controls.
- `/vps stats <vps_id>` — show allocation and query the existing stats adapter when available.
- `/vps password <vps_id>` — regenerate the actual guest password and deliver it by DM.
- `/vps renew <vps_id>` — use the existing renewal policy.
- `/vps about` — ProxyNodes identity and command overview.
- `/invites` — show valid invite count and next configured reward.
- `/admin nodes` — list configured local and remote nodes for administrators.

The extension verifies VPS ownership on every dashboard interaction and uses the existing LXC/LXD command adapter. It does not fabricate container state. Discord slash commands synchronize after the bot becomes ready.

## Requirements

- Ubuntu or Debian host with root access.
- Python 3.10 or newer.
- A Discord application/bot token.
- Discord Message Content and Server Members privileged intents enabled in the Developer Portal when using legacy prefix and invite tracking features.
- LXD/Incus CLI and a working initialized LXD/LXC daemon for local provisioning.
- Remote nodes must already have a correctly configured authenticated node agent.

## Installation

Clone the upgrade branch and run the installer as root:

```bash
git clone -b feature/proxynodes-shadow-vps https://github.com/shadowboss092-design/NVM-v3.git
cd NVM-v3
chmod +x install.sh
sudo ./install.sh
```

The installer:
1. Installs the Python runtime and LXC/LXD host dependencies.
2. Creates `/root/venv`.
3. Installs dependencies from `requirements.txt`.
4. Copies the existing bot and the new slash extension.
5. Creates a private `/root/.env` file with mode 0600.
6. Adds the extension import before the bot startup call without replacing the existing bot logic.
7. Configures and restarts `bot.service`.

The installer asks for the Discord token, owner Discord ID, VPS-user role ID, and command prefix. The default prefix is `.`.

## Environment

Copy `.env.example` to `.env` for manual configuration:

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

| Variable | Purpose |
|---|---|
| `DISCORD_TOKEN` | Discord bot token (required) |
| `ADMIN_ID` | Primary bot owner Discord ID |
| `VPS_USER_ROLE_ID` | Role ID used by existing role-gated features |
| `BOT_NAME` | Embed and bot display name |
| `BOT_DEVELOPER` | Developer credit |
| `PREFIX` | Prefix-command prefix |
| `DEFAULT_STORAGE_POOL` | Preferred LXD storage pool |
| `VPS_DB_PATH` | Optional absolute SQLite database path |

Legacy deployments using `MAIN_ADMIN_ID` or `BOT_PREFIX` remain supported by the installer compatibility patch. Never commit `.env`, database files, node API keys, or logs. The repository includes `.gitignore` rules for these files.

## Service management

```bash
systemctl status bot
journalctl -u bot -f
systemctl restart bot
systemctl stop bot
systemctl start bot
```

## Important security notes

- Keep the bot host and Discord token private. The service runs with the permissions needed by its configured LXC/LXD backend.
- Do not expose node-agent API keys or guest passwords in public channels.
- Use a firewall and authenticated TLS for remote node agents.
- Rotate any VPS password that has appeared in a screenshot, log, or public message.
- The bot should never accept arbitrary shell text from Discord users.
- Back up `vps.db` before upgrades or schema changes.

## Verification status and remaining work

The repository upgrade branch contains the configuration template, ignore rules, dependency manifest, additive slash extension, and installer integration. The remote execution environment used for this change could not resolve GitHub from the local shell, so a full runtime test against a live Discord application and LXD host has **not** been performed here.

The following must still be validated on the target host before production use:
- Bot login and slash-command synchronization with the real application.
- Start/stop/restart behavior for each configured local and remote node type.
- Resource-usage adapter availability for `/vps stats`.
- Password delivery with Discord DMs enabled.
- Invite-cache accuracy under real member joins/leaves and reward claims.
- Destructive-operation confirmations, reinstall workflow, and full admin slash deployment controls.

Do not treat a successful Python syntax check or Git commit as proof that a real VPS deployment works.
