#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 server (README §9 "VM setup", checklist C4).
# Run as root (or with sudo) on the server itself:
#
#   sudo ./provision.sh staging    "<Jenkins deploy public key>"   # VM 1: Jenkins + staging
#   sudo ./provision.sh production "<Jenkins deploy public key>"   # VM 2: production
#   sudo ./provision.sh all        "<Jenkins deploy public key>"   # single-VM fallback (8 GB)
#
# It installs Docker Engine + the Compose plugin, creates the `deploy` user that Jenkins
# logs in as (key-only), creates /opt/atb/<env> and opens only the ports that role needs.
# Safe to run again. Note: membership of the docker group is root-equivalent, so the
# deploy key must only ever live in the Jenkins credentials store.
set -euo pipefail

ROLE=${1:-}
PUBKEY=${2:-}
case $ROLE in staging|production|all) ;; *) sed -n '5,7p' "$0" >&2; exit 64 ;; esac
[[ $PUBKEY == ssh-* ]] || { echo "second argument must be an SSH public key (ssh-ed25519 ...)" >&2; exit 64; }
[[ $EUID -eq 0 ]] || { echo "run as root" >&2; exit 1; }

echo "== Docker Engine + Compose plugin (official apt repository)"
if ! command -v docker >/dev/null; then
    apt-get update -q
    apt-get install -yq ca-certificates curl
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    # shellcheck disable=SC1091
    . /etc/os-release
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
        > /etc/apt/sources.list.d/docker.list
    apt-get update -q
    apt-get install -yq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
systemctl enable --now docker

echo "== deploy user (SSH key only, docker group)"
id deploy >/dev/null 2>&1 || useradd --create-home --shell /bin/bash deploy
usermod -aG docker deploy
passwd -l deploy >/dev/null
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
touch /home/deploy/.ssh/authorized_keys
grep -qxF "$PUBKEY" /home/deploy/.ssh/authorized_keys || echo "$PUBKEY" >> /home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys
chmod 600 /home/deploy/.ssh/authorized_keys

echo "== deploy directories"
envs=()
case $ROLE in staging) envs=(staging) ;; production) envs=(production) ;; all) envs=(staging production) ;; esac
for e in "${envs[@]}"; do
    install -d -m 750 -o deploy -g deploy "/opt/atb/$e"
done

echo "== firewall (ufw): SSH + this role's ports"
apt-get install -yq ufw >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw allow 22/tcp comment 'SSH' >/dev/null
if [[ $ROLE == staging || $ROLE == all ]]; then
    ufw allow 8080/tcp comment 'Jenkins (login required)' >/dev/null
    ufw allow 8081/tcp comment 'staging gateway' >/dev/null
fi
if [[ $ROLE == production || $ROLE == all ]]; then
    ufw allow 80/tcp comment 'production gateway (dashboard + API)' >/dev/null
    ufw allow 3000/tcp comment 'Grafana' >/dev/null
fi
ufw --force enable >/dev/null
ufw status verbose
# Docker-published ports bypass ufw, so the compose files bind internal ports
# (Prometheus, RabbitMQ management) to 127.0.0.1 instead of relying on the firewall.

cat <<EOF

Done. Next, for each environment in: ${envs[*]}
  1. As deploy, create /opt/atb/<env>/.env.<env> from infra/deploy/.env.example
     (staging: APP_PORT=8081 and COMPOSE_PROFILES empty; production: APP_PORT=80).
  2. chmod 600 that file.
  3. Jenkins deploys with infra/deploy/remote-deploy.sh deploy@<this server> <env> deploy <tag>.
EOF
