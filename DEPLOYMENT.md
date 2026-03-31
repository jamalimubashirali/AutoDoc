# Deployment Guide: AutoDoc Agent

This guide covers deploying the AutoDoc Agent (FastAPI Backend + React Frontend + ChromaDB) to a Virtual Private Server (VPS) such as a Digital Ocean Droplet, AWS EC2, or Linode instance using Docker Compose.

## Prerequisites

1. A VPS running Ubuntu 22.04 or later.
2. [Docker](https://docs.docker.com/engine/install/ubuntu/) and [Docker Compose plugin](https://docs.docker.com/compose/install/linux/) installed on the server.
3. A GitHub repository for testing (where the AutoDoc Agent will reside).
4. `OPENROUTER_API_KEY` for LLM access.
5. Your target server IP address or domain name.

## 1. Prepare the VPS Environment

SSH into your server:

```bash
ssh root@your_server_ip
```

Install Git if it's not already installed:

```bash
apt-get update && apt-get install git -y
```

Clone your AutoDoc repository:

```bash
git clone https://github.com/your-username/autodoc-agent.git
cd autodoc-agent
```

## 2. Configure Environment Variables

Create a `.env` file in the root directory:

```bash
cp .env.example .env
nano .env
```

Set the necessary variables:

```ini
# Generate a secret: php -r 'echo bin2hex(random_bytes(20));' OR openssl rand -hex 20
GITHUB_WEBHOOK_SECRET=your_super_secret_string

# A GitHub Personal Access Token (Classic) with "repo" scope
GITHUB_TOKEN=ghp_your_token_here

# OpenRouter API Key for models
OPENROUTER_API_KEY=sk-or-v1-...

# Threshold above which PRs automatically merge
AUTO_MERGE_THRESHOLD=0.85
```

## 3. Build & Run

Run the docker-compose stack in detached mode:

```bash
docker compose up --build -d
```

To see the logs from both containers:

```bash
docker compose logs -f
```

## 4. Setup GitHub Webhooks

1. Go to your target GitHub repository > **Settings** > **Webhooks** > **Add webhook**.
2. **Payload URL**: `http://<your_server_ip_or_domain>:8000/webhook` (The Nginx proxy correctly routes `/webhook` to the backend from port 80).
3. **Content type**: `application/json`
4. **Secret**: The value you set for `GITHUB_WEBHOOK_SECRET`.
5. **Events**: Select "Let me select individual events" and check **Pushes**.

## 5. View the Dashboard

Open your browser and navigate to:

`http://<your_server_ip_or_domain>`

You will see the React dashboard streaming live Server-Sent Events from the backend.

## Production Security Notes

For a true production environment, it is highly recommended to:

1. Use a domain name and obtain an SSL certificate via [Let's Encrypt / Certbot](https://certbot.eff.org/instructions?ws=nginx&os=ubuntufocal).
2. Use HTTPS (`https://`) for the Webhook Payload URL rather than HTTP.
3. Add authentication (Basic Auth or an OAuth proxy) to the frontend path `/` if you want to keep your dashboard private, as it currently lacks authentication.
