# Deploying to an Ubuntu 24.04 VPS

Result: Nginx with a Let's Encrypt certificate in front of the app. Only ports 80 and 443 are published.

Do not enter real patient data: see the limitations in [README.md](README.md).

## Part 1: Reset the VPS

> **These commands destroy data permanently.** `docker` commands below remove every container, volume and image on the machine, including those of other projects. There is no undo.

Reinstalling Ubuntu from your provider's control panel is the cleanest reset. Use the commands below if you cannot do that.

### 1.1 Look before you delete

```bash
hostname
sudo docker ps -a
sudo docker volume ls
sudo ss -tlnp
systemctl list-units --type=service --state=running
sudo du -sh /opt/* /srv/* /var/www/* /home/* 2>/dev/null
ls /etc/nginx/sites-enabled /etc/systemd/system
```

Write down every website, game server, database and cron job you find. Anything you still need must be backed up and **downloaded to another machine** first.

### 1.2 Back up

```bash
sudo tar -czf /root/before-reset.tar.gz /opt /srv /var/www /etc/nginx /etc/systemd/system
```

```bash
for v in $(sudo docker volume ls -q); do sudo docker run --rm -v "$v":/data:ro -v /root:/out alpine tar -czf "/out/volume-$v.tar.gz" -C /data .; done
```

Copy the files to your own computer (run this there) and check that they open:

```bash
scp "root@YOUR_SERVER:/root/*.tar.gz" .
```

A file copy of a running database can be inconsistent. Dump databases with their own tool (`pg_dump`, `mysqldump`, `sqlite3 .backup`).

### 1.3 Remove all Docker resources

```bash
sudo docker ps -aq | xargs -r sudo docker rm -f
```

```bash
sudo docker system prune -a --volumes -f
```

`system prune --volumes` removes only anonymous volumes. Named volumes need a second step:

```bash
sudo docker volume ls -q | xargs -r sudo docker volume rm
```

```bash
sudo docker builder prune -a -f
```

### 1.4 Remove old project folders

Replace the examples with the folders **you** identified in 1.1. Never put `/`, `/home`, `/opt`, `/etc` or `/var` itself in the list.

```bash
OLD_DIRS=(/opt/EXAMPLE-old-project /var/www/EXAMPLE-old-site)
ls -ld "${OLD_DIRS[@]}"
```

After checking the listing:

```bash
sudo rm -rf --one-file-system -- "${OLD_DIRS[@]}"
```

### 1.5 Free ports 80 and 443

Stop only the services you identified as no longer needed, for example:

```bash
sudo systemctl disable --now nginx
```

```bash
sudo ss -tlnp | grep -E ':(80|443)\s' || echo "ports are free"
```

## Part 2: Fresh installation

### Before you start

- A DNS `A` record for your domain pointing at the server.
- At least 4 GB of RAM. With less, add swap, otherwise the image build may be killed.
- The repository on GitHub.
- An e-mail address for Let's Encrypt. It is also sent to browser push services as the sender contact.

### 2.1 Packages and firewall

```bash
sudo apt update && sudo apt install -y git curl python3 docker.io docker-compose-v2 ufw
```

```bash
sudo ufw allow OpenSSH && sudo ufw allow 80,443/tcp && sudo ufw --force enable
```

### 2.2 Get the code

```bash
sudo git clone https://github.com/YOUR_USER/YOUR_REPO.git /opt/health-assistant
```

For a private repository use a read-only deploy key and the SSH URL.

### 2.3 Deploy with one command

Running the script accepts the Let's Encrypt terms of service.

```bash
cd /opt/health-assistant && sudo bash scripts/deploy.sh your-domain.example you@example.com
```

It creates `.env` and the encryption keys, builds the images, downloads the speech models (several hundred MB), starts the stack and requests the certificate. Add `WITH_TR_VOICE=1` after `sudo` to include the Turkish voice (non-commercial licence).

### 2.4 Back up the keys

```bash
sudo tar -czf /root/keys.tar.gz -C /opt/health-assistant secrets .env
```

Download it, store it apart from database backups, then delete it from the server. **Lost keys mean lost data.**

## Operating

| Task | Command (in `/opt/health-assistant`) |
|---|---|
| Status | `sudo docker compose -f docker-compose.prod.yml ps` |
| Logs | `sudo docker compose -f docker-compose.prod.yml logs -f --tail 100` |
| Update | `sudo git pull && sudo bash scripts/deploy.sh your-domain.example you@example.com` |
| Database backup | `sudo docker compose -f docker-compose.prod.yml exec -T db pg_dump -U health health \| gzip > backup.sql.gz` |
| Test renewal | `sudo docker compose -f docker-compose.prod.yml run --rm --entrypoint certbot certbot renew --dry-run` |

Family notifications are off until you set `NOTIFIER_CHANNELS` in `.env` and run the deploy command again.
