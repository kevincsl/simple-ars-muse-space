#!/bin/bash
cd "$(dirname "$0")" || exit 1

echo "Simple-ARS Console / Simple-ARS 主控台"
echo

UV="$(command -v uv)"
if [ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ]; then
  UV="$HOME/.local/bin/uv"
fi
if [ -z "$UV" ]; then
  echo "Installing uv for this user. This happens only once and needs the internet."
  echo "正在為這個使用者安裝 uv。只有第一次需要，而且要連上網路。"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  if [ -x "$HOME/.local/bin/uv" ]; then
    UV="$HOME/.local/bin/uv"
  else
    echo
    echo "uv could not be installed. Check the internet connection, then start again."
    echo "無法安裝 uv。請檢查網路連線，再重新啟動。"
    read -r -p "Press Enter to close / 按 Enter 關閉 "
    exit 1
  fi
fi

echo "Starting the console. The first start installs Python and the packages and takes a few minutes."
echo "正在啟動主控台。第一次啟動會安裝 Python 和套件，需要幾分鐘。"
echo
"$UV" run --project app/console simple-ars-console
status=$?
if [ "$status" -ne 0 ]; then
  echo
  echo "The console stopped with an error. Read the messages above."
  echo "主控台因錯誤而停止。請看上面的訊息。"
  read -r -p "Press Enter to close / 按 Enter 關閉 "
fi
exit "$status"
