# ARGUS — Production Install Guide

This guide installs ARGUS as a hardened systemd service plus its independent
watchdog. It assumes Debian/Ubuntu; adapt package names for RHEL/Fedora.

Directory layout used throughout:

| Path | Purpose | Ownership / mode | Writable at runtime |
|---|---|---|---|
| `/opt/argus` | Project code + virtualenv | `root:argus`, dirs `0750` | No (read-only) |
| `/etc/argus/config.yaml` | Main config (holds the Telegram token) | `root:argus`, `0640` | No |
| `/etc/argus/watchdog.json` | Watchdog config (token + chat id) | `root:argus`, `0640` | No |
| `/var/lib/argus` | SQLite database | `argus:argus`, `0750` | Yes (`StateDirectory`) |
| `/var/log/argus` | Rotating log files | `argus:argus`, `0750` | Yes (`LogsDirectory`) |

`/var/lib/argus` and `/var/log/argus` are created and owned automatically by
systemd via `StateDirectory=argus` and `LogsDirectory=argus` in
`deploy/argus.service` — you do not have to create them by hand.

---

## 1. Create the system user

A dedicated, non-login system user runs the daemon:

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin argus
```

## 2. Install the code

```bash
sudo git clone https://github.com/mostafatamime99/ARGUS_privesc_monitor.git /opt/argus
cd /opt/argus
sudo python3 -m venv .venv
sudo .venv/bin/pip install -r requirements.txt
```

Lock down the code directory — `argus` may read and execute, never write:

```bash
sudo chown -R root:argus /opt/argus
sudo chmod -R o-rwx /opt/argus
sudo chmod -R g+rX /opt/argus
```

## 3. Create the config directory and files

```bash
sudo install -d -o root -g argus -m 0750 /etc/argus

# Main config
sudo cp /opt/argus/config.example.yaml /etc/argus/config.yaml
sudo chown root:argus /etc/argus/config.yaml
sudo chmod 0640 /etc/argus/config.yaml
sudo nano /etc/argus/config.yaml       # set telegram.bot_token, chat_id, scan_paths

# Watchdog config
sudo cp /opt/argus/deploy/watchdog-config.example.json /etc/argus/watchdog.json
sudo chown root:argus /etc/argus/watchdog.json
sudo chmod 0640 /etc/argus/watchdog.json
sudo nano /etc/argus/watchdog.json     # set bot_token and chat_id
```

Mode `0640 root:argus` means root can edit, the `argus` user can read, and no
other account can read the secrets.

> The database and log paths in `config.example.yaml` already point at
> `/var/lib/argus/privesc_monitor.db` and `/var/log/argus/*.log`. Leave them as
> absolute paths — a relative path would resolve inside `/opt/argus`, which the
> unit mounts read-only, and startup would fail.

## 4. Install the systemd units

```bash
sudo cp /opt/argus/deploy/argus.service /etc/systemd/system/
sudo cp /opt/argus/deploy/argus-watchdog.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now argus.service
sudo systemctl enable --now argus-watchdog.service
```

If your install path differs from `/opt/argus`, edit `WorkingDirectory` and
`ExecStart` in both unit files before `daemon-reload`.

## 5. Verify

```bash
# Both units should be active (running)
sudo systemctl status argus.service
sudo systemctl status argus-watchdog.service

# systemd provisioned the runtime directories, owned by argus
ls -ld /var/lib/argus /var/log/argus

# Follow the journal for the startup banner and detector registration
sudo journalctl -u argus.service -f

# Database and logs are being written to the right place
ls -lah /var/lib/argus/privesc_monitor.db
ls -lah /var/log/argus/
```

Within a few seconds of the first start, the configured Telegram chat should
receive an `ARGUS daemon (re)started at <timestamp>` message.

### First run as a dry run (recommended)

Before enabling live Telegram alerts, run one cycle with `--dry-run` as the
`argus` user to baseline existing state without paging anyone:

```bash
sudo -u argus /opt/argus/.venv/bin/python /opt/argus/main.py \
    --dry-run -c /etc/argus/config.yaml -v
```

## 6. Uninstall

```bash
sudo systemctl disable --now argus.service argus-watchdog.service
sudo rm /etc/systemd/system/argus.service /etc/systemd/system/argus-watchdog.service
sudo systemctl daemon-reload
sudo rm -rf /opt/argus /etc/argus /var/lib/argus /var/log/argus
sudo userdel argus
```
