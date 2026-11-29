# BabySense

Local BabySense telemetry dashboard and Tapo RTSP camera viewer.

## Features

- Reconnect-safe BLE polling with no rows written while the device is unavailable.
- PostgreSQL storage for heart rate, SpO2, activity and battery readings.
- Live FastAPI dashboard with Server-Sent Events.
- Historical Chart.js plots.
- MediaMTX HLS/WebRTC camera proxy.
- Docker Compose deployment for the API and camera, systemd deployment for BLE.

## Setup

### 1. Install Docker Engine and Docker Compose

On Raspberry Pi OS/Debian, use the official Docker packages:

```bash
sudo apt update
sudo apt install -y ca-certificates curl

sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list >/dev/null

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin

sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
newgrp docker
```

Log out and back in if `newgrp docker` does not complete the group change.
Verify both Docker and the Compose plugin:

```bash
docker --version
docker compose version
docker run --rm hello-world
```

If Docker Compose is already provided by Raspberry Pi OS through APT, this
equivalent package fallback is sufficient:

```bash
sudo apt install -y docker.io docker-compose
docker-compose --version
```

The project uses the Compose V2 command (`docker compose`). The older
`docker-compose` executable is not used by the deployment commands below.

### 2. Configure the environment

Copy the environment template:

   ```bash
   cp .env.example .env
   ```

Fill in the PostgreSQL URL and Tapo RTSP credentials.

### 3. Create the Python environment

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -e ".[test]"
   ```

### 4. Install and start the BLE bridge

   ```bash
   sudo cp deploy/babysense-ble.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now babysense-ble
   ```

### 5. Start the dashboard and camera

   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
   ```

### 6. Open the dashboard

Open `http://<raspberry-pi-ip>:8000`.

## PostgreSQL

PostgreSQL runs in Docker Compose and stores data in the
`postgres_data` named volume.

The Compose API connects to `postgres:5432` automatically. The host BLE bridge
connects to the container-published port through
`127.0.0.1:5433`.

Set the `.env` value as:

```text
BABY_SENSE_DATABASE_URL=postgresql://babysense:<password>@localhost:5433/babysense
POSTGRES_DB=babysense
POSTGRES_USER=babysense
POSTGRES_PASSWORD=<same password>
```

Use a URL-safe password or percent-encode reserved characters. If the password
contains `@`, `:`, `/`, `%`, `?` or `#`, encode it before placing it in the URL.
Do not expose PostgreSQL beyond loopback: port `5433` is published only on
`127.0.0.1`.

## Migrating from the existing host PostgreSQL

Use this migration before starting or restarting the host BLE service against
the container. The existing host PostgreSQL server can remain running on port
5432.

1. Stop the old BabySense API container if it is still running:

   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml down
   ```

2. Create a full custom-format backup from the existing host database:

   ```bash
   pg_dump \
     --format=custom \
     --no-owner \
     --dbname="postgresql://<user>:<password>@localhost:5432/babysense" \
     --file=babysense-backup.dump
   ```

3. Configure `.env` with the container PostgreSQL credentials and camera URL,
   then start PostgreSQL:

   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml up -d postgres
   docker compose --env-file .env -f deploy/docker-compose.yml ps postgres
   ```

4. Copy and restore the backup:

   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml \
     cp babysense-backup.dump postgres:/tmp/babysense-backup.dump

   docker compose --env-file .env -f deploy/docker-compose.yml \
     exec postgres pg_restore \
       --clean \
       --if-exists \
       --no-owner \
       --dbname=babysense \
       /tmp/babysense-backup.dump
   ```

5. Start the complete application:

   ```bash
   docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
   ```

6. Restart the BLE service so it reconnects to PostgreSQL port `5433`:

   ```bash
   sudo systemctl restart babysense-ble
   sudo systemctl status babysense-ble
   ```

Keep `babysense-backup.dump` until both live database and dashboard have been
verified, then delete it securely.

## Updating the containerized deployment

```bash
docker compose --env-file .env -f deploy/docker-compose.yml pull
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

The `postgres_data` volume is not removed by `up` or ordinary `down`.
Never use `down -v` unless you intend to delete all BabySense database data.

## Backing up PostgreSQL

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec -T postgres \
  pg_dump --format=custom --no-owner -U babysense -d babysense \
  > babysense-backup.dump
```

## Camera

MediaMTX publishes the configured Tapo stream over HLS on port `8888` and
WebRTC on port `8889`. The dashboard uses HLS.js for browsers that cannot play
HLS natively. The RTSP URL is interpolated from `.env` into the Compose-managed
MediaMTX configuration, so credentials do not need to be written in
`deploy/mediamtx.yml`.

Use the RTSP URL form `rtsp://username:password@camera-address:554/stream1`.
Percent-encode reserved characters in credentials; for example, a plus sign in
the password can be written as `%2B` (it represents the literal `+`).

The HLS playlist is available at:

```text
http://<raspberry-pi-ip>:8888/camera/index.m3u8
```

Keep Tapo credentials only in `.env`. `.env` is ignored by Git. After changing
the URL or code, update the services with:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build --force-recreate api camera
```

## Tests

```bash
.venv/bin/pytest
```
