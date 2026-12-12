#!/usr/bin/env bash
# Підготовка раннера GitHub Actions: системні пакети й браузери Playwright. Лише встановлення — тестів тут немає.
#
#   tools/ci/provision.sh [sources] [apt:<пакет> ...] [playwright:<браузер>[,<браузер>...]]
#
# sources — лише вимкнути сторонні джерела apt (для кроків, що самі кличуть apt, як deploy.py bootstrap).
# Fail-closed: кожен apt-пакет після встановлення перевіряється dpkg-query; повтор (до 3 спроб, пауза 20·i с) — лише
# мережевих кроків встановлення, кожна невдала спроба лишається ::warning:: у журналі.
# Чому джерела: образ раннера несе packages.microsoft.com, якого проєкт не використовує; 11–12.12.2026 воно відповідало
# 403 (runs 48847313977, 48908709676), і `apt-get update` валив увесь раннер, а в geo-build `update && install` мовчки
# пропускав встановлення osmium. Вимикаються лише такі джерела; архів Ubuntu лишається.
set -euo pipefail

SUDO=${PROVISION_SUDO-sudo}
SOURCES_DIR=${PROVISION_APT_SOURCES_DIR:-/etc/apt/sources.list.d}
PAUSE=${PROVISION_PAUSE_S:-20}
ATTEMPTS=3
UNUSED='packages.microsoft.com'

retry() {
  local i
  for i in $(seq 1 "$ATTEMPTS"); do
    if "$@"; then return 0; fi
    echo "::warning::install attempt $i/$ATTEMPTS failed: $*"
    if [ "$i" -lt "$ATTEMPTS" ]; then sleep $((i * PAUSE)); fi
  done
  return 1
}

drop_unused_sources() {
  local f
  for f in "$SOURCES_DIR"/*; do
    [ -f "$f" ] || continue
    case "$f" in *.disabled-by-ci) continue ;; esac
    if grep -q "$UNUSED" "$f"; then
      $SUDO mv -- "$f" "$f.disabled-by-ci"
      echo "provision: вимкнено джерело apt $f"
    fi
  done
}

sources=0
packages=()
browsers=()
for arg in "$@"; do
  case "$arg" in
    sources) sources=1 ;;
    apt:?*) packages+=("${arg#apt:}") ;;
    playwright:?*) IFS=, read -r -a browsers <<< "${arg#playwright:}" ;;
    *) echo "provision: невідомий аргумент '$arg'" >&2; exit 2 ;;
  esac
done
if [ "$sources" = 0 ] && [ "${#packages[@]}" = 0 ] && [ "${#browsers[@]}" = 0 ]; then
  echo "provision: нічого не задано" >&2; exit 2
fi

drop_unused_sources
if [ "${#packages[@]}" -gt 0 ]; then
  retry $SUDO apt-get update -q
  retry $SUDO apt-get install -y -q --no-install-recommends "${packages[@]}"
  for p in "${packages[@]}"; do
    status=$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null || true)
    if [ "$status" != "install ok installed" ]; then
      echo "provision: пакет $p не встановлено ($status)" >&2; exit 1
    fi
  done
fi
if [ "${#browsers[@]}" -gt 0 ]; then
  retry python -m playwright install --with-deps "${browsers[@]}"
fi
echo "provision: готово — джерела перевірено; apt: ${packages[*]:-—}; playwright: ${browsers[*]:-—}"
