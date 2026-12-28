# Net Topo

Công cụ web dựng topology mạng (vật lý và Layer 3) từ log của thiết bị, tự cập nhật khi cấu hình thay đổi và lưu lại lịch sử.

- **Đầu vào:** file log chứa `show running-config` và `show lldp neighbors`. Công cụ không kết nối vào thiết bị mạng.
- **Đầu ra:** sơ đồ trên web, PDF, draw.io, bảng inventory Excel.
- **Thiết bị hỗ trợ:** Cisco NX-OS đầy đủ; IOS, IOS-XE, IOS-XR ở mức cơ bản. Firewall, load balancer, server hiện trên sơ đồ qua LLDP và description của switch.

Kho này chỉ có mã nguồn, không có dữ liệu mạng. Cài xong hệ thống sẽ trống cho tới khi nạp log hoặc chép gói dữ liệu vào.

## Mục lục

1. [Cài bằng Docker](#1-cài-bằng-docker-nên-dùng)
2. [Cài trực tiếp](#2-cài-trực-tiếp-không-dùng-docker)
3. [Bắt đầu sử dụng](#3-bắt-đầu-sử-dụng)
4. [Các cách nạp log](#4-các-cách-nạp-log)
5. [Đọc sơ đồ](#5-đọc-sơ-đồ)
6. [Flow traffic và chọn node](#6-flow-traffic-và-chọn-node)
7. [Bảo mật](#7-bảo-mật)
8. [Dòng lệnh](#8-dòng-lệnh)

## 1. Cài bằng Docker (nên dùng)

Cần Linux x86_64 có Docker và lệnh `docker compose`. Bước build cần Internet.

```bash
git clone https://github.com/vinhng6264-design/Net-Topology.git net-topo
cd net-topo
docker compose up -d --build
```

Đợi vài giây rồi lấy mã thiết lập lần đầu:

```bash
docker compose exec net-topo cat /data/setup_code
```

Mở `http://IP_MAY_CHU:5070`, nhập mã này để tạo tài khoản quản trị. Mã chỉ dùng một lần.

Nếu `git clone` hỏi đăng nhập thì kho đang ở chế độ riêng tư: tài khoản GitHub phải được mời vào kho, và dùng personal access token thay cho mật khẩu.

### Có gói dữ liệu bàn giao

Giải nén `net-topo-data.zip` vào thư mục `net-topo` **trước lần chạy đầu tiên**, sao cho có file `data/app.db`, rồi mới chạy `docker compose up`.

### Máy không có Internet

Chép `net-topo-v1.2-image.tar.gz` và `docker-compose.yml` vào cùng một thư mục, rồi chạy:

```bash
docker load -i net-topo-v1.2-image.tar.gz
docker compose up -d
```

### Đổi cổng

Tạo file `.env` cạnh `docker-compose.yml` với nội dung sau, rồi chạy lại `docker compose up -d`:

```text
NETTOPO_PORT=8080
```

### Vận hành

| Việc | Lệnh |
|---|---|
| Xem trạng thái | `docker compose ps` |
| Xem log dịch vụ | `docker compose logs --tail 50` |
| Khởi động lại | `docker compose restart` |
| Nâng cấp | `git pull && docker compose up -d --build` |

Mọi dữ liệu nằm ở thư mục `data` cạnh `docker-compose.yml` và được giữ nguyên khi nâng cấp. Nên backup trước khi nâng cấp:

```bash
docker compose stop
sudo cp -a data ../net-topo-backup-$(date +%F)
docker compose start
```

Quên mật khẩu quản trị: hai lệnh sau xóa **mọi tài khoản** (không đụng tới topology), sau đó lấy mã thiết lập mới như lần đầu:

```bash
docker compose exec -u nettopo net-topo python -c "import sqlite3;c=sqlite3.connect('/data/app.db');c.execute('delete from users');c.execute('delete from sessions');c.commit()"
docker compose restart
```

## 2. Cài trực tiếp, không dùng Docker

Cần Linux có systemd, Python 3.12 (kèm `venv`), git và Internet lúc cài. Mã nguồn phải đặt ở `~/net-topo`. Dịch vụ chạy bằng tài khoản thường.

```bash
git clone https://github.com/vinhng6264-design/Net-Topology.git ~/net-topo
cd ~/net-topo
bash install.sh IP_MAY_CHU 5070
cat data/setup_code
```

Để dịch vụ tự chạy khi máy khởi động mà không cần ai đăng nhập: `loginctl enable-linger`.

| Việc | Lệnh |
|---|---|
| Xem trạng thái | `systemctl --user status net-topo` |
| Xem log dịch vụ | `journalctl --user -u net-topo -n 50` |
| Khởi động lại | `systemctl --user restart net-topo` |
| Nâng cấp | `cd ~/net-topo && git pull && bash install.sh IP_MAY_CHU 5070` |

Backup:

```bash
cd ~/net-topo
systemctl --user stop net-topo
cp -a data ~/net-topo-backup-$(date +%F)
systemctl --user start net-topo
```

Quên mật khẩu quản trị (xóa mọi tài khoản, không đụng tới topology):

```bash
cd ~/net-topo
venv/bin/python -c "import sqlite3;c=sqlite3.connect('data/app.db');c.execute('delete from users');c.execute('delete from sessions');c.commit()"
systemctl --user restart net-topo
cat data/setup_code
```

## 3. Bắt đầu sử dụng

1. Đăng nhập bằng tài khoản quản trị, chọn **Thêm hệ thống mạng…** ở ô chọn hệ thống và đặt tên. Bỏ qua bước này nếu đã có gói dữ liệu.
2. Lấy log của từng thiết bị, nên gồm: `show running-config`, `show lldp neighbors`, `show interface status`, `show inventory`.
3. Vào tab **Cập nhật**, kéo thả các file `.txt`, `.log` hoặc `.zip`, tối đa 200 MB mỗi lần.
4. Xem danh sách thay đổi, bấm **Áp dụng**, rồi mở tab **Topology**.

Công cụ nhận vai trò thiết bị theo tên (SPINE, LEAF, FW, LB…). Nếu mạng đặt tên kiểu khác, chỉnh quy tắc ở tab **Cài đặt**.

| Quyền | Được làm |
|---|---|
| Quản trị | Mọi việc, gồm tài khoản, cài đặt, nguồn FTP và token API |
| Cập nhật | Nạp log, duyệt thay đổi, khôi phục phiên bản, lưu flow, sửa inventory, đổi icon |
| Chỉ xem | Xem và xuất file |

Quyền áp dụng cho mọi hệ thống mạng trong công cụ, chưa tách theo từng hệ thống.

## 4. Các cách nạp log

- **Upload trên web:** tab Cập nhật, xem trước rồi áp dụng.
- **FTP/FTPS:** cấu hình ở tab Nguồn log, tự quét theo lịch. Chỉ tải file mới hoặc đã đổi, không ghi hay xóa gì trên FTP. Lỗi kết nối thì thử lại sau 5 phút (3 lần đầu).
- **Thư mục:** chép file vào `data/inbox/<hệ thống>/`. Tên thư mục của từng hệ thống có ở tab Nguồn log; chạy Docker thì `/data` là thư mục `data` cạnh `docker-compose.yml`, và có thể cần `sudo` để chép vào. Công cụ đợi file chép xong mới đọc.
- **API:** tạo token ở tab Cài đặt. Lệnh có sẵn đúng số hệ thống nằm ở tab Nguồn log.

```bash
curl -H "Authorization: Bearer TOKEN" -F "files=@LEAF_01.txt" -F "files=@SPINE_01.txt" http://IP_MAY_CHU:5070/api/push/1
```

Trường `result` trong kết quả API:

| Giá trị | Ý nghĩa |
|---|---|
| `new` | Có thay đổi, đã tạo phiên bản mới |
| `pending` | Có thay đổi, đang chờ duyệt trên web |
| `same` | Không có thay đổi |
| `error` | Không đọc được log nào (mã HTTP vẫn là 200) |

### Công cụ xử lý log thế nào

- Thiết bị không có trong lần gửi được giữ nguyên.
- File chỉ có LLDP hoặc chỉ có cấu hình: phần còn lại giữ theo bản cũ.
- Log lấy trước bản đang dùng bị bỏ qua, dựa theo dòng `!Time` trong running-config.
- Thay đổi bất thường được giữ lại chờ duyệt: mất nhiều link (mặc định trên 10%), một thiết bị mất hơn 40% hàng xóm LLDP, hoặc thiết bị biến mất.
- Mỗi thay đổi tạo một phiên bản. Tab Lịch sử cho xem lại, so sánh và khôi phục.

## 5. Đọc sơ đồ

| Ký hiệu | Ý nghĩa |
|---|---|
| Xanh nước biển, nét liền | Cổng vật lý đang đấu nối |
| Đỏ, gạch đứt | Cổng shutdown hoặc down, kèm lý do |
| Tím, gạch đứt | vPC Fabric Peering, không có cáp |
| Tên cổng đầu xa có dấu `*` | Lấy từ description, chưa xác nhận bằng LLDP |
| Không có tên cổng đầu xa | Không thấy LLDP, description cũng không ghi cổng |

Trạng thái cổng lấy từ `shutdown` trong cấu hình, `show interface status` hoặc `show interface brief`. Nếu log không có hai lệnh này, cổng vừa mất LLDP so với bản trước được coi là down ("mất LLDP").

Trang tổng quan và Spine-Leaf không vẽ các cặp Leaf mà cả hai thiết bị đều chưa có log. Danh sách thiết bị chưa có log nằm ở trang "Ghi chú & bất thường". Các link logic ở trang Layer 3 dùng màu riêng.

## 6. Flow traffic và chọn node

**Tab Flow traffic:** nhập các node hoặc IP mà traffic đi qua, mỗi dòng một chặng, hoặc dán kết quả traceroute. Công cụ vẽ đường đi thành chuỗi mũi tên, kèm bảng "Traffic chiều đi". Hai chặng không nối trực tiếp thì công cụ tự thêm thiết bị ở giữa theo đường vật lý ngắn nhất. Công cụ **không tính định tuyến**.

**Nút Chọn node** ở tab Topology: làm nổi các node được chọn, "Xem to" tách chúng thành sơ đồ riêng.

## 7. Bảo mật

- Web chạy HTTP, chỉ nên dùng trong mạng nội bộ. Cần HTTPS thì đặt sau reverse proxy.
- Mật khẩu, khóa OSPF/BGP và SNMP community trong log được che trước khi lưu. Phần cấu hình còn lại vẫn được lưu, nên cần bảo vệ thư mục `data` và các bản backup.
- Không đưa thư mục `data` lên Git.
- Mật khẩu FTP được mã hóa bằng `data/secret.key`. Mất file này thì phải nhập lại mật khẩu FTP.
- Log gốc trong inbox bị xóa sau khi đọc, đổi được ở tab Cài đặt.

## 8. Dòng lệnh

Dựng sơ đồ từ một thư mục log mà không cần chạy web. Chạy trong thư mục mã nguồn, sau khi cài theo mục 2:

```bash
venv/bin/python -m nettopo.cli THU_MUC_LOG -o topo.drawio --pdf topo.pdf --name "DC"
```

Tùy chọn khác: `--icons` (bộ icon .docx hoặc .zip), `--config` (quy tắc dạng JSON), `--compare THU_MUC_LOG_CU` (so với log cũ), `--pdf-size` (A0, A1, A3, A4), `--json`.

## Thành phần bên thứ ba

Font Be Vietnam Pro (`static/fonts/OFL.txt`) và Liberation Sans (`nettopo/fonts/LICENSE-Liberation.txt`). Thư viện Python liệt kê trong `requirements.txt`.
