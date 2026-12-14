#!/bin/bash
cd "$(dirname "$0")" || exit 1

# Messages follow the system language: any Chinese setting shows Traditional Chinese, anything else English.
SYS_LANG="$(defaults read -g AppleLanguages 2>/dev/null | sed -n '2p' | tr -d ' ",')"
[ -z "$SYS_LANG" ] && SYS_LANG="${LC_ALL:-${LANG:-}}"
case "$SYS_LANG" in
  zh*)
    export SIMPLE_ARS_CONSOLE_LANG="zh-TW"
    M_TITLE="Simple-ARS 主控台"
    M_INSTALL="正在為這個使用者安裝 uv。只有第一次需要，而且要連上網路。"
    M_NO_UV="無法安裝 uv。請檢查網路連線，再重新啟動。"
    M_START="正在啟動主控台。第一次啟動會安裝 Python 和套件，需要幾分鐘。"
    M_FAILED="主控台因錯誤而停止。請看上面的訊息。"
    M_CLOSE="按 Enter 關閉 "
    ;;
  *)
    export SIMPLE_ARS_CONSOLE_LANG="en"
    M_TITLE="Simple-ARS Console"
    M_INSTALL="Installing uv for this user. This happens only once and needs the internet."
    M_NO_UV="uv could not be installed. Check the internet connection, then start again."
    M_START="Starting the console. The first start installs Python and the packages and takes a few minutes."
    M_FAILED="The console stopped with an error. Read the messages above."
    M_CLOSE="Press Enter to close "
    ;;
esac

echo "$M_TITLE"
echo

UV="$(command -v uv)"
if [ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ]; then
  UV="$HOME/.local/bin/uv"
fi
if [ -z "$UV" ]; then
  echo "$M_INSTALL"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  if [ -x "$HOME/.local/bin/uv" ]; then
    UV="$HOME/.local/bin/uv"
  else
    echo
    echo "$M_NO_UV"
    read -r -p "$M_CLOSE"
    exit 1
  fi
fi

echo "$M_START"
echo
"$UV" run --project app/console simple-ars-console
status=$?
if [ "$status" -ne 0 ]; then
  echo
  echo "$M_FAILED"
  read -r -p "$M_CLOSE"
fi
exit "$status"
