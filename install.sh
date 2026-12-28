#!/bin/bash
# Cài hoặc nâng cấp Net Topo thành systemd user service (không cần sudo).
# Dùng: ./install.sh IP_LANG_NGHE [CONG]     Dữ liệu nằm ở ./data, không bị đụng tới khi nâng cấp.
set -euo pipefail
cd "$(dirname "$0")"
HOST=${1:?Cần IP lắng nghe}; PORT=${2:-5070}
[ "$(pwd)" = "$HOME/net-topo" ] || { echo "Đặt thư mục ở $HOME/net-topo"; exit 1; }
if ! systemctl --user is-active -q net-topo && ss -ltnH | awk '{print $4}' | grep -q ":$PORT$"; then echo "Cổng $PORT đang có dịch vụ khác dùng"; exit 1; fi
[ -x venv/bin/python ] || python3 -m venv venv
# cài từ vendor/, không cần Internet; khác Python 3.12 hoặc x86_64 thì tải từ PyPI
venv/bin/pip install -q --no-index --find-links vendor -r requirements.txt || venv/bin/pip install -q -r requirements.txt
mkdir -p ~/.config/systemd/user
sed "s/__HOST__/$HOST/;s/__PORT__/$PORT/" net-topo.service > ~/.config/systemd/user/net-topo.service
systemctl --user daemon-reload
systemctl --user enable -q net-topo
systemctl --user restart net-topo
sleep 3
systemctl --user is-active net-topo && echo "http://$HOST:$PORT"
[ -f data/setup_code ] && echo "Mã thiết lập lần đầu: cat ~/net-topo/data/setup_code" || true
