#!/usr/bin/env bash
# Переключение уже подготовленных версий без перезапуска Nginx и базы.
set -Eeuo pipefail
umask 027
cd /opt/astropocherk
exec 9>/run/lock/astropocherk-deploy.lock
flock -n 9 || { echo "Другой выпуск уже выполняется" >&2; exit 1; }

old=$(readlink current)
old=${old#releases/}
new=${1:?Укажите имя каталога в releases}
[[ $old =~ ^[a-z0-9][a-z0-9-]{0,45}$ && $new =~ ^[a-z0-9][a-z0-9-]{0,45}$ && $old != "$new" ]]
[[ $(realpath current) = "$PWD/releases/$old" && $(realpath "releases/$new") = "$PWD/releases/$new" ]]
for name in "$old" "$new"; do
    [[ $(stat -c %U "releases/$name") == root ]]
    [[ $(cat "releases/$name/GIT_COMMIT") =~ ^[0-9a-f]{40}$ ]]
    [[ $(readlink "releases/$name/http.sock") == "/run/astropocherk/$name.sock" ]]
done
systemctl is-active --quiet astropocherk-http.socket
systemctl is-active --quiet "astropocherk@$old.service"
[[ $(cat "/run/astropocherk/$old.active") == "$(systemctl show -p MainPID --value "astropocherk@$old.service")" ]]
[[ $(awk '/MemAvailable:/ {print $2}' /proc/meminfo) -gt 375000 ]] || { echo "Недостаточно памяти для второй версии" >&2; exit 1; }

probe() {
    local name=$1 path=$2
    local -a target=(--unix-socket "/run/astropocherk/$name.sock" "http://localhost$path")
    if [[ $name == live ]]; then target=("http://127.0.0.1:18316$path"); fi
    [[ $(curl --silent --max-time 12 -o /dev/null -w '%{http_code}' -H 'Host: astropocherk.ru' -H 'X-Forwarded-Proto: https' "${target[@]}") == 200 ]]
}

ready() {
    local name=$1
    for _ in {1..120}; do
        systemctl is-active --quiet "astropocherk@$name.service" || return 1
        if probe "$name" /health/db && probe "$name" /shop/1 && probe "$name" /shop/1/products/2; then return 0; fi
        sleep 1
    done
    return 1
}

active() {
    local name=$1 pid
    for _ in {1..90}; do
        pid=$(systemctl show -p MainPID --value "astropocherk@$name.service")
        if [[ $pid != 0 && -f /run/astropocherk/$name.active && $(cat "/run/astropocherk/$name.active") == "$pid" ]] &&
            probe live /health/db && probe live /shop/1; then return 0; fi
        sleep 1
    done
    return 1
}

switch_to() {
    ln -s "releases/$1" ".next-$$" && mv -Tf ".next-$$" current
}

rollback() {
    trap - ERR INT TERM
    echo "Проверка не пройдена, возвращаю $old" >&2
    systemctl enable --now "astropocherk@$old.service"
    ready "$old" || { echo "Не удалось подготовить предыдущую версию" >&2; exit 2; }
    if [[ $(readlink current) != "releases/$old" ]]; then switch_to "$old"; fi
    systemctl disable --now "astropocherk@$new.service"
    active "$old" || exit 2
    echo "Работает $old" >&2
    exit 1
}

probe live /health/db
trap rollback ERR INT TERM
systemctl start "astropocherk@$new.service"
ready "$new"
systemctl enable "astropocherk@$new.service"
switch_to "$new"
probe live /health/db
probe live /shop/1
# Старый процесс завершает уже полученные HTTP-запросы и обработчики Telegram.
systemctl stop "astropocherk@$old.service"
[[ $(systemctl show -p Result --value "astropocherk@$old.service") == success ]]
active "$new"
systemctl disable "astropocherk@$old.service"
trap - ERR INT TERM
echo "Активная версия $new, коммит $(cat current/GIT_COMMIT)"
