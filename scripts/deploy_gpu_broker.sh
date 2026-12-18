#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

VPS_HOST="${REMOTE_WORKER_HOST:-}"
VPS_USER="${REMOTE_WORKER_USER:-ubuntu}"
VPS_KEY="${REMOTE_WORKER_KEY_PATH:-}"
REMOTE_DIR="${REMOTE_WORKER_DIR:-/home/ubuntu/yt-remote-worker}"

if [[ -z "${VPS_HOST}" || -z "${VPS_KEY}" ]]; then
  eval "$(cd "${REPO_ROOT}" && .venv/bin/python - << 'PYEOF'
import shlex, sys
sys.path.insert(0, "src")
from remote_runner import RemoteRunner
r = RemoteRunner()
print(f"VPS_HOST={shlex.quote(r.host or '')}")
print(f"VPS_USER={shlex.quote(r.user or 'ubuntu')}")
print(f"VPS_KEY={shlex.quote(r.key_path or '')}")
print(f"REMOTE_DIR={shlex.quote(r.remote_dir or '/home/ubuntu/yt-remote-worker')}")
PYEOF
)"
fi

if [[ -z "${VPS_HOST}" || -z "${VPS_KEY}" ]]; then
  echo "ERROR: REMOTE_WORKER_HOST / REMOTE_WORKER_KEY_PATH not configured." >&2
  exit 1
fi

SSH_OPTS=(-i "${VPS_KEY}" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15)

RSYNC_SSH="ssh -i \"${VPS_KEY}\" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15"

echo "[1/4] Syncing src/gpu_broker -> ${VPS_USER}@${VPS_HOST}:${REMOTE_DIR}/gpu_broker/"
ssh "${SSH_OPTS[@]}" "${VPS_USER}@${VPS_HOST}" "mkdir -p '${REMOTE_DIR}/gpu_broker' '${REMOTE_DIR}/gpu_broker_data'"
rsync -avz --delete -e "${RSYNC_SSH}" "${REPO_ROOT}/src/gpu_broker/" "${VPS_USER}@${VPS_HOST}:${REMOTE_DIR}/gpu_broker/"

echo "[2/4] Preparing .venv-broker and GPU_BROKER_TOKEN on Oracle VPS..."
ssh "${SSH_OPTS[@]}" "${VPS_USER}@${VPS_HOST}" bash -s << 'REMOTE_SETUP'
set -euo pipefail
BASE="/home/ubuntu/yt-remote-worker"
VENV="${BASE}/.venv-broker"
if [[ ! -x "${VENV}/bin/uvicorn" ]]; then
  python3 -m venv "${VENV}"
  "${VENV}/bin/pip" install --quiet --upgrade pip
  "${VENV}/bin/pip" install --quiet fastapi "uvicorn[standard]" python-multipart
fi

ENV_FILE="${BASE}/.env.gpu-broker"
touch "${ENV_FILE}"
chmod 600 "${ENV_FILE}"
if ! grep -q '^GPU_BROKER_TOKEN=' "${ENV_FILE}"; then
  TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
  {
    echo "GPU_BROKER_TOKEN=${TOKEN}"
    echo "GPU_BROKER_DIR=${BASE}/gpu_broker_data"
    echo "GPU_BROKER_MIN_FREE_MB=1500"
    echo "GPU_BROKER_GRACE_SECONDS=45"
    echo "GPU_BROKER_AUTO_INIT=1"
  } > "${ENV_FILE}"
fi
REMOTE_SETUP

echo "[3/4] Installing systemd unit & Docker bridge firewall rule (172.18.0.0/16 -> 8787)..."
ssh "${SSH_OPTS[@]}" "${VPS_USER}@${VPS_HOST}" bash -s << 'REMOTE_SERVICE'
set -euo pipefail
BASE="/home/ubuntu/yt-remote-worker"
sudo tee /etc/systemd/system/yt-gpu-broker.service >/dev/null << 'UNIT'
[Unit]
Description=YT Studio Oracle GPU Job Broker
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/yt-remote-worker
Environment=PYTHONPATH=/home/ubuntu/yt-remote-worker
EnvironmentFile=/home/ubuntu/yt-remote-worker/.env.gpu-broker
ExecStart=/home/ubuntu/yt-remote-worker/.venv-broker/bin/uvicorn gpu_broker.app:create_app --factory --host 0.0.0.0 --port 8787 --workers 1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

# Allow Docker nginx-proxy-manager bridge (172.18.0.0/16) -> 8787 before final DROP rule
if ! sudo iptables -C INPUT -s 172.18.0.0/16 -p tcp --dport 8787 -j ACCEPT 2>/dev/null; then
  DROP_LINE=$(sudo iptables -L INPUT -n --line-numbers | awk '$2=="DROP" {print $1; exit}')
  if [[ -n "${DROP_LINE}" ]]; then
    sudo iptables -I INPUT "${DROP_LINE}" -s 172.18.0.0/16 -p tcp --dport 8787 -j ACCEPT
  else
    sudo iptables -A INPUT -s 172.18.0.0/16 -p tcp --dport 8787 -j ACCEPT
  fi
  if command -v netfilter-persistent >/dev/null 2>&1; then
    sudo netfilter-persistent save >/dev/null 2>&1 || true
  fi
fi

sudo systemctl daemon-reload
sudo systemctl enable yt-gpu-broker.service >/dev/null
sudo systemctl restart yt-gpu-broker.service
sleep 2
curl -sf http://127.0.0.1:8787/healthz
echo ""
TOKEN=$(grep '^GPU_BROKER_TOKEN=' "${BASE}/.env.gpu-broker" | cut -d= -f2-)
curl -sf -H "Authorization: Bearer ${TOKEN}" http://172.18.0.1:8787/api/gpu-broker/health
echo ""
REMOTE_SERVICE

echo "[4/4] Deployment completed!"
