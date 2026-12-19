#!/bin/bash
RES="$(cd "$(dirname "$0")" && pwd)"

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
    M_COPY="正在準備這個版本的主控台，需要幾秒鐘。"
    M_COPY_FAILED="無法把主控台的檔案複製到你的使用者資料夾。請確認磁碟還有空間，再重新啟動。"
    M_CLOSE="按 Enter 關閉 "
    ;;
  *)
    export SIMPLE_ARS_CONSOLE_LANG="en"
    M_TITLE="Simple-ARS Console"
    M_INSTALL="Installing uv for this user. This happens only once and needs the internet."
    M_NO_UV="uv could not be installed. Check the internet connection, then start again."
    M_START="Starting the console. The first start installs Python and the packages and takes a few minutes."
    M_FAILED="The console stopped with an error. Read the messages above."
    M_COPY="Preparing this version of the console. This takes a few seconds."
    M_COPY_FAILED="The console's files could not be copied to your user folder. Check that the disk has free space, then start again."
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

# The app may sit on a read-only copy, so it never writes next to itself: the console runs from the user folder.
DATA="$HOME/Library/Application Support/simple-ars-console"
BUILD="$(head -n 1 "$RES/app/console-build")"
if [ -z "$BUILD" ]; then
  echo "$M_COPY_FAILED"
  read -r -p "$M_CLOSE"
  exit 1
fi
TARGET="$DATA/app/$BUILD"

# A folder under $TARGET exists only after a complete copy.
if [ ! -d "$TARGET" ]; then
  echo "$M_COPY"
  INCOMING="$DATA/app/.incoming-$$"
  if mkdir -p "$DATA/app" && rm -rf "$INCOMING" \
      && ditto --noqtn "$RES/app" "$INCOMING" \
      && chmod -R u+w "$INCOMING" && mv "$INCOMING" "$TARGET"; then
    :
  else
    rm -rf "$INCOMING"
    echo
    echo "$M_COPY_FAILED"
    read -r -p "$M_CLOSE"
    exit 1
  fi
fi

# Clean up other versions and half copies only when no console is running.
if ! curl -s -m 2 http://127.0.0.1:8300/api/healthz | grep -q '"simple-ars-console"'; then
  for entry in "$DATA/app"/* "$DATA/app"/.[!.]*; do
    [ -e "$entry" ] || continue
    [ "$entry" = "$TARGET" ] && continue
    rm -rf "$entry"
  done
fi

echo "$M_START"
echo
UV_PROJECT_ENVIRONMENT="$DATA/python" "$UV" run --frozen --project "$TARGET/console" simple-ars-console
status=$?
if [ "$status" -ne 0 ]; then
  echo
  echo "$M_FAILED"
  read -r -p "$M_CLOSE"
fi
exit "$status"
