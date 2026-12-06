#!/usr/bin/env bash
# One-time setup on a fresh Ubuntu EC2 instance.
# Run from inside the cloned repo:  bash deploy/setup_ec2.sh
set -e

APP_DIR=/home/ubuntu/shopsense

echo "==> Installing system packages"
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nginx git

echo "==> Creating virtual environment and installing Python packages"
cd "$APP_DIR"
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt


if [ ! -f .env ]; then
    cp .env.example .env
    echo "==> Created .env: add your Supabase keys there (optional, SQLite is used otherwise)"
fi

echo "==> Setting up the systemd service (gunicorn)"
sudo cp deploy/shopsense.service /etc/systemd/system/shopsense.service
sudo systemctl daemon-reload
sudo systemctl enable shopsense
sudo systemctl restart shopsense

echo "==> Setting up nginx"
sudo cp deploy/nginx-shopsense.conf /etc/nginx/sites-available/shopsense
sudo ln -sf /etc/nginx/sites-available/shopsense /etc/nginx/sites-enabled/shopsense
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

echo ""
echo "Done! Open http://<your-EC2-public-IP> in a browser."
