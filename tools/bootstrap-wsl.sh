#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
project_path=$1
if [ "$(id -u)" != 0 ]; then echo 'Bootstrap must be run as the new distro root user'; exit 1; fi
apt-get -o Acquire::ForceIPv4=true update
apt-get -o Acquire::ForceIPv4=true install -y ca-certificates curl gnupg python3 python3-venv ffmpeg bubblewrap fonts-liberation
install -d -m 755 /opt/trendflow/codex /opt/trendflow/node
tar -xzf "$project_path/.tools/wsl/codex-linux.tar.gz" -C /opt/trendflow/codex
codex_path=$(find /opt/trendflow/codex -type f -name 'codex-x86_64-unknown-linux-musl' -print -quit)
test -n "$codex_path"
ln -sfn "$codex_path" /opt/trendflow/codex/codex
tar -xzf "$project_path/.tools/wsl/codex-code-mode-host.tar.gz" -C /opt/trendflow/codex
host_path=$(find /opt/trendflow/codex -type f -name 'codex-code-mode-host-x86_64-unknown-linux-musl' -print -quit)
test -n "$host_path"
ln -sfn "$host_path" /opt/trendflow/codex/codex-code-mode-host
tar -xJf "$project_path/.tools/wsl/node-linux.tar.xz" -C /opt/trendflow/node --strip-components=1
export PATH=/opt/trendflow/node/bin:$PATH
cd /opt/trendflow
npm install --save-exact --no-audit --no-fund playwright@1.62.1
# Install Chrome through Google's signed APT repository. Keep Chrome's sandbox
# enabled; the existing renderer continues to use its chrome channel.
curl -4 -fsSL --connect-timeout 15 --max-time 60 https://dl.google.com/linux/linux_signing_key.pub -o /tmp/trendflow-google-key.asc
gpg --batch --yes --dearmor -o /usr/share/keyrings/trendflow-google.gpg /tmp/trendflow-google-key.asc
printf '%s\n' 'deb [arch=amd64 signed-by=/usr/share/keyrings/trendflow-google.gpg] https://dl.google.com/linux/chrome/deb/ stable main' > /etc/apt/sources.list.d/trendflow-chrome.list
apt-get -o Acquire::ForceIPv4=true update
apt-get -o Acquire::ForceIPv4=true install -y google-chrome-stable
if ! id trendflow >/dev/null 2>&1; then useradd --create-home --shell /bin/bash trendflow; fi
# This dedicated user has no sudo group membership or copied Windows login.
cat > /etc/wsl.conf <<'EOF'
[user]
default=trendflow
[interop]
enabled=false
appendWindowsPath=false
EOF
chmod -R a+rX /opt/trendflow
/opt/trendflow/codex/codex --version
/opt/trendflow/node/bin/node --version
google-chrome --version
echo 'TRENDFLOW_LINUX_RUNTIME_READY'
