# Net Topo

Web dựng topology vật lý và layer 3 từ `show running-config` và `show lldp neighbors`, lưu phiên bản và lịch sử thay đổi.

## Chạy bằng Docker (nên dùng)

Cần Docker có kèm lệnh `docker compose`.

    git clone <địa chỉ kho này> net-topo && cd net-topo
    docker compose up -d --build
    docker compose exec net-topo cat /data/setup_code      # mã thiết lập lần đầu

Mở `http://IP_MAY_CHU:5070`, nhập mã thiết lập để tạo tài khoản quản trị. Đổi cổng: `NETTOPO_PORT=8080 docker compose up -d`.

Máy không có Internet: nạp image đóng sẵn bằng `docker load -i net-topo-v1.2-image.tar.gz`, rồi `docker compose up -d` (không thêm `--build`).

Kho này chỉ có mã nguồn. Mọi dữ liệu (thiết bị, topology, lịch sử, tài khoản) nằm ở thư mục `data` cạnh `docker-compose.yml`:

- Bắt đầu mới: để trống, vào web rồi upload log ở tab Cập nhật.
- Có gói dữ liệu bàn giao: giải nén `net-topo-data.zip` vào đây **trước** lần chạy đầu tiên, để có file `data/app.db`.

Backup: `docker compose stop && sudo cp -a data ../net-topo-backup-$(date +%F) && docker compose start`. Nâng cấp: `git pull && docker compose up -d --build`, dữ liệu giữ nguyên.

Các lệnh trong phần Vận hành bên dưới dành cho cách cài trực tiếp.

## Cài trực tiếp, không dùng Docker

Cần Linux có systemd, Python 3.12 (kèm `venv`) và git. Mã nguồn phải đặt ở `~/net-topo`, không cần sudo.

    git clone <địa chỉ kho này> ~/net-topo
    cd ~/net-topo && bash install.sh IP_MAY_CHU 5070
    cat ~/net-topo/data/setup_code      # mã thiết lập lần đầu

Muốn dịch vụ chạy cả khi không ai đăng nhập máy chủ: `loginctl enable-linger`.

## Vận hành

    systemctl --user status|restart net-topo
    journalctl --user -u net-topo -n 50
    ~/net-topo/install.sh IP CONG      # cài lại hoặc nâng cấp

Dữ liệu ở `data/`: `app.db` (tài khoản, phiên bản, lịch sử), `icons/`, `inbox/<hệ thống>/`. Backup:

    systemctl --user stop net-topo && cp -a data ~/net-topo-backup-$(date +%F) && systemctl --user start net-topo

Quên mật khẩu quản trị: lệnh sau xóa mọi tài khoản (không đụng tới topology), khởi động lại sẽ sinh `data/setup_code` mới:

    venv/bin/python -c "import sqlite3;c=sqlite3.connect('data/app.db');c.execute('delete from users');c.execute('delete from sessions');c.commit()" && systemctl --user restart net-topo

## Quy định màu link

- Cổng vật lý đấu nối: xanh nước biển, nét liền, kể cả link chưa thấy LLDP (nhãn có dấu * hoặc "không có LLDP").
- Cổng shutdown hoặc down: đỏ, gạch đứt, kèm lý do. Lấy từ `shutdown` trong running-config, `show interface status` hoặc `show interface brief`; nếu log không có hai lệnh này thì cổng vừa mất LLDP so với bản trước được coi là down ("mất LLDP").
- vPC Fabric Peering (không có cáp): tím gạch đứt. Link logic ở trang Layer 3 không theo quy định này.

Nên lấy log bằng: `show running-config`, `show lldp neighbors`, `show interface status`, `show inventory`.

## Flow traffic và chọn node

Tab Flow traffic: nhập các node/IP mà traffic đi qua (mỗi dòng một chặng, hoặc dán kết quả traceroute), hệ thống nhận ra thiết bị và vẽ flow thành chuỗi mũi tên xanh lá >>>> theo chiều traffic lên topo tổng thể, phần còn lại mờ đi. Không tính định tuyến. Hai chặng không nối trực tiếp thì tự thêm thiết bị ở giữa (thường là Spine) theo đường vật lý ngắn nhất.

Nút Chọn node ở tab Topology: làm nổi các node được chọn, mờ phần còn lại, "Xem to" tách thành sơ đồ riêng.

## Cập nhật input

FTP/FTPS: cấu hình ở trang Nguồn log. Mỗi lượt quét: liệt kê file, chỉ tải file mới hoặc đổi kích thước/thời gian, bỏ qua file đang ghi dở, so nội dung, rồi tạo phiên bản hoặc chờ duyệt. Lỗi kết nối thử lại sau 5 phút (3 lần đầu). Mật khẩu mã hóa bằng `data/secret.key`; mất file này thì phải nhập lại mật khẩu FTP.

1. Upload trên web (xem trước, duyệt, áp dụng).
2. Chép file vào `data/inbox/<hệ thống>/`. Hệ thống đợi file chép xong (kích thước không đổi giữa hai lần quét) rồi mới đọc.
3. `POST /api/push/<id>` với `Authorization: Bearer <token>`.

Log giống nội dung cũ chỉ ghi "không thay đổi". Có thay đổi thì tạo phiên bản. Mất nhiều link, mất hơn 40% hàng xóm LLDP của một thiết bị, hoặc mất thiết bị thì chờ duyệt.
Log lấy trước bản đang dùng bị bỏ qua. File chỉ có một phần (chỉ LLDP hoặc chỉ config) giữ lại phần kia.

## Bảo mật

Mật khẩu, khóa OSPF/BGP, SNMP community được che trước khi lưu. Log gốc trong inbox bị xóa sau khi đọc (đổi được ở Cài đặt).
Web chạy HTTP, chỉ nên dùng trong mạng nội bộ. Muốn HTTPS thì đặt sau reverse proxy.

## Dòng lệnh

    python3 -m nettopo.cli THU_MUC_LOG -o topo.drawio --icons icon.docx --config rules.json --name "DC" --compare THU_MUC_LOG_CU
