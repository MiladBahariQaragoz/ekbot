# Deploy ekbot on a DigitalOcean Droplet

This guide explains how to deploy the Telegram bot from this repository on an Ubuntu-based DigitalOcean Droplet.

## 1. Create the Droplet

1. In DigitalOcean, create a new Droplet with **Ubuntu 24.04 LTS**.
2. Choose at least **Basic / 1 GB RAM** (2 GB recommended).
3. Add your SSH key during setup.
4. Copy the Droplet public IP.

## 2. Connect to the server

```bash
ssh root@YOUR_DROPLET_IP
```

Create a non-root user and grant sudo:

```bash
adduser deploy
usermod -aG sudo deploy
su - deploy
```

## 3. Install required packages

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
```

## 4. Clone the repository

```bash
git clone https://github.com/MiladBahariQaragoz/ekbot.git
cd ekbot
```

## 5. Create virtual environment and install app

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install .
```

## 6. Configure environment variables

The bot expects `TELEGRAM_BOT_TOKEN` (it also loads `.env` in the project root).

Create `.env`:

```bash
nano .env
```

Add:

```dotenv
TELEGRAM_BOT_TOKEN=YOUR_REAL_BOTFATHER_TOKEN
```

Save and exit.

## 7. Manual run test

```bash
.venv/bin/python -m ek_scraper.telegram_bot
```

In Telegram, send `/start` to your bot. If it works, stop with `Ctrl+C`.

## 8. Create a systemd service

Create service file:

```bash
sudo nano /etc/systemd/system/ekbot.service
```

Paste:

```ini
[Unit]
Description=EK Telegram Bot
After=network.target

[Service]
Type=simple
User=deploy
WorkingDirectory=/home/deploy/ekbot
EnvironmentFile=/home/deploy/ekbot/.env
ExecStart=/home/deploy/ekbot/.venv/bin/python -m ek_scraper.telegram_bot
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable ekbot
sudo systemctl start ekbot
```

## 9. Verify status and logs

```bash
sudo systemctl status ekbot
sudo journalctl -u ekbot -f
```

## 10. Update after pushing new code

From `/home/deploy/ekbot`, use this update flow:

1. Go to the project directory.

```bash
cd /home/deploy/ekbot
```

2. Check whether you have local changes first.

```bash
git status
```

If you see local changes you want to keep, stash them before pulling:

```bash
git stash push -m "temp-before-update"
```

3. Fetch latest commits and review what will change.

```bash
git fetch origin
git log --oneline HEAD..origin/main
```

4. Pull latest code from main.

```bash
git pull --ff-only origin main
```

If this fails because a fast-forward is not possible, run `git status`, resolve the reason, then retry.

5. Activate the virtual environment and reinstall the package.

```bash
source .venv/bin/activate
pip install --upgrade pip
pip install .
```

6. Restart the bot service.

```bash
sudo systemctl restart ekbot
```

7. Confirm the service is healthy.

```bash
sudo systemctl status ekbot --no-pager
sudo journalctl -u ekbot -n 50 --no-pager
```

8. If you used stash earlier, re-apply it only if needed.

```bash
git stash list
git stash pop
```

For routine production updates, avoid keeping local edits on the server and deploy only from pushed Git commits.

## Troubleshooting

### Bot exits immediately

Check service logs:

```bash
sudo journalctl -u ekbot -n 100 --no-pager
```

### Token not found

Make sure `/home/deploy/ekbot/.env` exists and contains:

```dotenv
TELEGRAM_BOT_TOKEN=...
```

### Wrong path in service

Verify these values in `ekbot.service`:

- `WorkingDirectory=/home/deploy/ekbot`
- `ExecStart=/home/deploy/ekbot/.venv/bin/python -m ek_scraper.telegram_bot`

Then reload and restart:

```bash
sudo systemctl daemon-reload
sudo systemctl restart ekbot
```
