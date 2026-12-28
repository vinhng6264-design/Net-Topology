# Net Topo

Công cụ web dựng sơ đồ mạng (vật lý và Layer 3) từ log thiết bị Cisco, theo dõi thay đổi và lưu lịch sử. Công cụ chỉ đọc file log, không kết nối vào thiết bị.

- **Đầu vào:** log có `show running-config` và `show lldp neighbors`. Hỗ trợ đầy đủ NX-OS; IOS, IOS-XE, IOS-XR ở mức cơ bản.
- **Đầu ra:** sơ đồ trên web, PDF, draw.io, inventory Excel.

Kho đã kèm mọi thư viện cần thiết nên cài được trên máy không có Internet. Kho không chứa dữ liệu mạng.

## Cài đặt

Cần máy Linux x86_64 đã có Docker và lệnh `docker compose`. Không cần cài database riêng.

**1. Lấy mã nguồn.** Máy có Internet:

```bash
git clone https://github.com/vinhng6264-design/Net-Topology.git net-topo
cd net-topo
```

Máy không có Internet: trên máy khác, bấm **Code → Download ZIP** ở trang GitHub, chép file sang, giải nén rồi vào thư mục vừa giải nén.

**2. Nạp image đóng sẵn và chạy:**

```bash
cat offline/net-topo-image.tar.gz.* | docker load
docker compose up -d
```

**3. Lấy mã thiết lập** (đợi vài giây sau bước 2):

```bash
docker compose exec net-topo cat /data/setup_code
```

Mở `http://IP_MAY_CHU:5070`, nhập mã để tạo tài khoản quản trị.

### Nạp gói dữ liệu bàn giao

Nếu được giao `net-topo-data.zip`, chép file vào thư mục cài đặt rồi chạy:

```bash
docker compose down
[ ! -e data ] || sudo mv data data-cu
python3 -m zipfile -e net-topo-data.zip .
docker compose up -d
```

Gói dữ liệu không kèm tài khoản: lấy mã thiết lập như bước 3 và tạo lại. Dữ liệu trước đó nằm trong `data-cu`.

## Sử dụng

1. Bấm **Thêm hệ thống mạng** và đặt tên.
2. Lấy log từng thiết bị: `show running-config`, `show lldp neighbors`, nên thêm `show interface status` và `show inventory`.
3. Tab **Cập nhật**: kéo thả file `.txt`, `.log` hoặc `.zip`, xem trước rồi áp dụng.
4. Xem sơ đồ ở tab **Topology**.

Vai trò thiết bị nhận theo tên (SPINE, LEAF, FW, LB…). Mạng đặt tên kiểu khác thì chỉnh quy tắc ở tab **Cài đặt**.

### Tự động nạp log

- **FTP/FTPS:** cấu hình ở tab Nguồn log. Công cụ chỉ đọc, không ghi hay xóa gì trên FTP.
- **Thư mục:** chép file vào `data/inbox/<hệ thống>/`, có thể cần `sudo`. File bị xóa sau khi đọc, đổi được ở tab Cài đặt.
- **API:** tạo token ở tab Cài đặt. Số cuối đường dẫn là số hệ thống, xem ở tab Nguồn log.

```bash
curl -H "Authorization: Bearer TOKEN" -F "files=@LEAF_01.txt" http://IP_MAY_CHU:5070/api/push/1
```

Thay đổi bất thường (mất nhiều link, mất thiết bị) được giữ lại chờ duyệt trên web.

### Ký hiệu trên sơ đồ

| Ký hiệu | Ý nghĩa |
|---|---|
| Xanh nước biển, nét liền | Cổng vật lý đang đấu nối |
| Đỏ, gạch đứt | Cổng shutdown hoặc down |
| Tím, gạch đứt | vPC Fabric Peering, không có cáp |
| Tên cổng có dấu `*` | Lấy từ description, chưa xác nhận bằng LLDP |

Tab **Flow traffic** vẽ đường đi qua các node hoặc IP được nhập, không tự tính định tuyến.

## Vận hành

| Việc | Lệnh |
|---|---|
| Trạng thái | `docker compose ps` |
| Log dịch vụ | `docker compose logs --tail 50` |
| Khởi động lại | `docker compose restart` |
| Đổi cổng | Ghi `NETTOPO_PORT=8080` vào file `.env`, rồi `docker compose up -d` |

**Backup.** Dừng dịch vụ rồi chép cả thư mục `data`, không chép riêng `app.db` khi đang chạy:

```bash
docker compose stop
sudo cp -a data ../net-topo-backup-$(date +%F)
docker compose start
```

**Nâng cấp.** Backup, lấy mã nguồn mới (`git pull`, hoặc chép đè bản ZIP mới), rồi chạy lại bước 2. Thư mục `data` được giữ nguyên.

**Quên mật khẩu quản trị.** Lệnh sau xóa mọi tài khoản, không đụng tới sơ đồ. Sau đó lấy mã thiết lập mới như bước 3:

```bash
docker compose exec -u nettopo net-topo python -c "import sqlite3;c=sqlite3.connect('/data/app.db');c.execute('delete from users');c.execute('delete from sessions');c.commit()"
docker compose restart
```

## Database

Công cụ dùng SQLite, có sẵn trong image, không cần máy chủ database. File `data/app.db` được tự tạo ở lần chạy đầu tiên.

Thư mục `data` nằm cạnh `docker-compose.yml` (trong container là `/data`), nên xóa container hay nâng cấp không làm mất dữ liệu:

| File | Nội dung |
|---|---|
| `app.db` | Tài khoản, hệ thống mạng, cấu hình thiết bị, phiên bản sơ đồ, lịch sử, flow, cài đặt |
| `app.db-wal`, `app.db-shm` | File phụ của SQLite khi đang chạy, không được xóa |
| `icons/` | Bộ icon riêng của từng hệ thống |
| `inbox/` | Nơi chép log vào để công cụ tự đọc |
| `secret.key` | Khóa giải mã mật khẩu FTP; mất file này phải nhập lại mật khẩu FTP |
| `setup_code` | Mã thiết lập, chỉ có khi chưa tạo tài khoản |

## Bảo mật

- Web chạy HTTP, chỉ dùng trong mạng nội bộ. Cần HTTPS thì đặt sau reverse proxy.
- Mật khẩu, khóa và SNMP community trong log được che trước khi lưu, phần cấu hình còn lại vẫn được lưu. Cần bảo vệ thư mục `data` và các bản backup, không đưa lên Git.

## Cài không dùng Docker

Cần Linux x86_64 có systemd và Python 3.12 kèm `venv`. Thư viện được cài từ thư mục `vendor`, không cần Internet. Mã nguồn phải đặt ở `~/net-topo`:

```bash
cd ~/net-topo
bash install.sh IP_MAY_CHU 5070
cat data/setup_code
```

Chạy `loginctl enable-linger` để dịch vụ tự chạy khi máy khởi động. Quản lý bằng `systemctl --user status|restart net-topo`.

## Trong kho có gì

| Thư mục | Nội dung |
|---|---|
| `server.py`, `nettopo/`, `static/` | Mã nguồn |
| `offline/` | Image Docker đóng sẵn, chia nhỏ theo giới hạn của GitHub |
| `vendor/` | Thư viện Python, phiên bản ghi trong `requirements.txt` |

Sau khi sửa mã nguồn, build lại bằng `docker compose up -d --build` (cần Internet để tải image nền `python:3.12-slim`).

Thư viện và font đi kèm giữ giấy phép riêng của từng gói: xem trong từng file `.whl`, `static/fonts/OFL.txt` và `nettopo/fonts/LICENSE-Liberation.txt`.
