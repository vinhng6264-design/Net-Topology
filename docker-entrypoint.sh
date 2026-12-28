#!/bin/sh
# nhận quyền thư mục dữ liệu rồi chạy bằng tài khoản thường (uid 1000)
set -e
if [ "$(id -u)" = 0 ]; then
    chown -R nettopo:nettopo /data
    exec setpriv --reuid=nettopo --regid=nettopo --init-groups "$@"
fi
exec "$@"
