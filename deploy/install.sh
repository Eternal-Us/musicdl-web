#!/usr/bin/env bash
# musicdl-web 安装脚本：装依赖、建虚拟环境、生成配置、挂常驻服务。
#
#   bash deploy/install.sh                  # 交互式，会问 5 个问题
#   bash deploy/install.sh --yes            # 全部用默认值
#   bash deploy/install.sh --dry-run        # 只打印将要写入的配置，不动系统
#   bash deploy/install.sh --uninstall      # 停服务、删 unit（保留数据）
#
# 目标机器：Debian/Ubuntu 系（apt）、RHEL 系（dnf/yum）、Arch（pacman）。
# 需要：Python 3.11+、能出网（搜索和下载都要访问第三方平台）。
set -euo pipefail

REPO_URL="https://github.com/Eternal-Us/musicdl-web.git"
UNIT_NAME="musicdl-web"

DIR=""
LIBRARY=""
PORT=""
MODE=""
MIRROR=""
REPO=""
YES=0
DRY=0
UNINSTALL=0
FNOS=0
RM_DATA=0

say()  { printf '%s\n' "$*"; }
step() { printf '\n[%s] %s\n' "$1" "$2"; }
warn() { printf '  ! %s\n' "$*" >&2; }
die()  { printf '\n× %s\n' "$*" >&2; exit 1; }

usage() {
  sed -n '3,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
  exit 0
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dir)       DIR="${2:?}"; shift 2 ;;
    --library)   LIBRARY="${2:?}"; shift 2 ;;
    --port)      PORT="${2:?}"; shift 2 ;;
    --mode)      MODE="${2:?}"; shift 2 ;;
    --mirror)    MIRROR="${2:?}"; shift 2 ;;
    --repo)      REPO="${2:?}"; shift 2 ;;
    --yes|-y)    YES=1; shift ;;
    --dry-run)   DRY=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --purge)     RM_DATA=1; shift ;;
    -h|--help)   usage ;;
    *) die "未知参数：$1（--help 看用法）" ;;
  esac
done

# 非交互环境（管道、CI）直接降级成 --yes，避免卡住
if [ ! -t 0 ]; then YES=1; fi
if [ "$YES" = 1 ] && [ -z "${PS1:-}" ]; then :; fi

# ---------- 基础探测 ----------

OS_ID=""; PKG=""
if [ -r /etc/os-release ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  OS_ID="${ID:-}"
fi
for c in apt-get dnf yum pacman; do
  if command -v "$c" >/dev/null 2>&1; then PKG="$c"; break; fi
done

SUDO=""
if [ "$(id -u)" != 0 ]; then
  if command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi
fi

RUN_USER="${SUDO_USER:-$(id -un)}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

pip_index() {
  case "${1:-}" in
    tuna)   printf 'https://pypi.tuna.tsinghua.edu.cn/simple' ;;
    aliyun) printf 'https://mirrors.aliyun.com/pypi/simple' ;;
    none|"") printf '' ;;
    *)      printf '%s' "$1" ;;
  esac
}

# ---------- 卸载 ----------

if [ "$UNINSTALL" = 1 ]; then
  step 1 "停止并移除服务"
  if [ -f "/etc/systemd/system/$UNIT_NAME.service" ]; then
    $SUDO systemctl disable --now "$UNIT_NAME" 2>/dev/null || true
    $SUDO rm -f "/etc/systemd/system/$UNIT_NAME.service"
    $SUDO systemctl daemon-reload || true
    say "  已移除 $UNIT_NAME.service"
  else
    say "  没有找到 systemd unit：$UNIT_NAME.service"
  fi

  step 2 "数据"
  TARGET="${DIR:-$SCRIPT_ROOT}"
  if [ "$RM_DATA" = 1 ]; then
    say "  删除目录：$TARGET"
    if [ "$DRY" = 0 ]; then rm -rf "$TARGET"; fi
  else
    say "  保留 $TARGET（含 data/、config.json、certs/）"
    say "  想连目录一起删：加 --purge"
  fi
  say ""
  say "卸载完成。"
  exit 0
fi

# ---------- 交互提问 ----------

ask() {
  # ask 提示 默认值 -> stdout
  local prompt="$1" def="${2:-}" ans=""
  if [ "$YES" = 1 ]; then printf '%s' "$def"; return; fi
  if [ -n "$def" ]; then
    printf '%s [%s]: ' "$prompt" "$def" >&2
  else
    printf '%s: ' "$prompt" >&2
  fi
  read -r ans || ans=""
  [ -z "$ans" ] && ans="$def"
  printf '%s' "$ans"
}

ask_choice() {
  # ask_choice 提示 默认下标 选项...
  local prompt="$1" def="$2"; shift 2
  local opts=("$@") i=1
  if [ "$YES" = 1 ]; then printf '%s' "${opts[$def]}"; return; fi
  printf '%s\n' "$prompt" >&2
  for o in "${opts[@]}"; do printf '  %d) %s\n' "$i" "$o" >&2; i=$((i+1)); done
  local ans
  printf '选择 [%d]: ' "$((def+1))" >&2
  read -r ans || ans=""
  if [ -z "$ans" ]; then ans="$((def+1))"; fi
  printf '%s' "${opts[$((ans-1))]:-${opts[$def]}}"
}

ask_yn() {
  local prompt="$1" def="${2:-n}" ans=""
  if [ "$YES" = 1 ]; then printf '%s' "$def"; return; fi
  printf '%s [%s]: ' "$prompt" "$([ "$def" = y ] && echo Y/n || echo y/N)" >&2
  read -r ans || ans=""
  [ -z "$ans" ] && ans="$def"
  case "$ans" in y|Y|yes|YES) printf 'y' ;; *) printf 'n' ;; esac
}

port_busy() {
  local p="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -lnt 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$p\$"
  else
    return 1
  fi
}

is_repo() { [ -d "$1/.git" ] && [ -f "$1/deploy/serve.py" ]; }

# ---------- 1. 环境 ----------

step 1 "检查环境"

if ! command -v python3 >/dev/null 2>&1; then
  die "没找到 python3。先装 Python 3.11 以上，再重跑。"
fi
PY_OK=0
if python3 -c 'import sys; raise SystemExit(0 if sys.version_info[:2] >= (3, 11) else 1)' 2>/dev/null; then PY_OK=1; fi
[ "$PY_OK" = 1 ] || die "Python 版本太低：$(python3 -V 2>&1)。需要 3.11 以上。"
say "  Python $(python3 -c 'import platform;print(platform.python_version())')"

if [ -z "$PKG" ]; then
  warn "没识别出包管理器，系统依赖（python3-venv、ffmpeg）请自行确认"
else
  say "  包管理器：$PKG（${OS_ID:-未知发行版}）"
fi

MEM_MB=0
if [ -r /proc/meminfo ]; then
  MEM_MB=$(awk '/MemTotal/{print int($2/1024)}' /proc/meminfo)
fi
[ "$MEM_MB" -ge 1900 ] || warn "内存只有 ${MEM_MB}MB，下载并发会被降到 1"

# ---------- 2. 安装目录 ----------

step 2 "安装目录"

if [ -z "$DIR" ]; then
  DEF_DIR="/opt/musicdl-web"
  is_repo "$SCRIPT_ROOT" && DEF_DIR="$SCRIPT_ROOT"
  DIR="$(ask "安装目录" "$DEF_DIR")"
fi
case "$DIR" in /*) ;; *) die "安装目录必须是绝对路径：$DIR" ;; esac
say "  $DIR"

GIT_SRC="$REPO"
[ -z "$GIT_SRC" ] && GIT_SRC="$REPO_URL"

if is_repo "$DIR"; then
  say "  已存在仓库，将执行 git pull 升级"
elif [ "$DRY" = 0 ]; then
  command -v git >/dev/null 2>&1 || die "需要 git 才能拉代码（或者先把仓库放到 $DIR）"
  $SUDO mkdir -p "$(dirname "$DIR")"
  if [ ! -w "$(dirname "$DIR")" ] && [ -z "$SUDO" ]; then
    die "没有写权限：$(dirname "$DIR")，用 sudo 重跑"
  fi
fi

# ---------- 3. 音乐库 ----------

step 3 "音乐库目录（下完的歌存这里）"

if [ -z "$LIBRARY" ]; then
  LIBRARY="$(ask "音乐库目录" "$DIR/music")"
fi
case "$LIBRARY" in /*) ;; *) die "必须是绝对路径：$LIBRARY" ;; esac

if [ "$DRY" = 0 ]; then
  $SUDO mkdir -p "$LIBRARY"
  if $SUDO test -w "$LIBRARY" 2>/dev/null || [ -w "$LIBRARY" ]; then
    say "  可写 ✓"
  else
    warn "目录不可写：$LIBRARY（服务会以 $RUN_USER 运行，注意权限）"
  fi
  if mountpoint -q "$LIBRARY" 2>/dev/null || grep -q " $LIBRARY " /proc/mounts 2>/dev/null; then
    say "  检测到这是挂载点（NFS/SMB）"
    say "  飞牛音乐要到文件：属主需要是 1000:1001，见 docs/DEPLOY.md 第 5 节"
  fi
else
  say "  （dry-run 不创建目录）"
fi

# ---------- 4. 端口 ----------

step 4 "监听端口"

if [ -z "$PORT" ]; then
  DEF_PORT=8778
  n=8778
  while port_busy "$n" && [ "$n" -lt 8800 ]; do n=$((n+1)); done
  [ "$n" != 8778 ] && DEF_PORT="$n"
  PORT="$(ask "端口" "$DEF_PORT")"
fi
case "$PORT" in ''|*[!0-9]*) die "端口必须是数字：$PORT" ;; esac
[ "$PORT" -ge 1 ] && [ "$PORT" -le 65535 ] || die "端口超出范围：$PORT"
if port_busy "$PORT"; then
  warn "端口 $PORT 已被占用，服务可能起不来"
else
  say "  空闲 ✓"
fi

# ---------- 5. 常驻方式 ----------

step 5 "怎么常驻"

if [ -z "$MODE" ]; then
  DEF_MODE=0
  if ! command -v systemctl >/dev/null 2>&1; then DEF_MODE=1; fi
  CHOSEN="$(ask_choice "选择常驻方式" "$DEF_MODE" "systemd（开机自启，推荐）" "MCSM 面板托管" "不常驻（只跑一次）")"
  case "$CHOSEN" in
    systemd*) MODE="systemd" ;;
    MCSM*)    MODE="mcsm" ;;
    *)        MODE="none" ;;
  esac
fi
say "  $MODE"
if [ "$MODE" = systemd ] && ! command -v systemctl >/dev/null 2>&1; then
  warn "这台机器没有 systemd，改用手动方式"
  MODE="none"
fi
if [ "$MODE" = systemd ] && [ "$(id -u)" != 0 ] && [ -z "$SUDO" ]; then
  die "装 systemd 服务需要 root：用 sudo 重跑，或 --mode none"
fi

# ---------- 6. HTTPS ----------

step 6 "HTTPS"

TLS_READY=0
for c in "$DIR/certs/fullchain.pem" "$DIR/certs/privkey.pem"; do :; done
if [ -f "$DIR/certs/fullchain.pem" ] && [ -f "$DIR/certs/privkey.pem" ]; then
  TLS_READY=1
  say "  已有证书，自动启用 HTTPS"
else
  say "  没有证书，先用 HTTP"
  if [ "$(ask_yn "证书放好后要自动切 HTTPS 吗（放到 $DIR/certs/）" y)" = y ]; then
    say "  放好两个文件后重启服务即可，不用改配置"
  fi
fi

# ---------- 7. 飞牛歌单 ----------

step 7 "飞牛音乐歌单（可选）"

if [ "$(ask_yn "要在页面里显示飞牛音乐里已有的歌单吗" n)" = y ]; then
  FNOS=1
else
  FNOS=0
fi

# ---------- 8. 汇总 ----------

step 8 "安装计划"

BIND="::"
if [ "$MEM_MB" -gt 0 ] && [ "$MEM_MB" -lt 1900 ]; then MAXDL=1; else MAXDL=2; fi

say "  安装目录   $DIR"
say "  音乐库     $LIBRARY"
say "  端口       $PORT（bind $BIND）"
say "  常驻方式   $MODE"
say "  HTTPS      $([ "$TLS_READY" = 1 ] && echo 是 || echo 否)"
say "  并发下载   $MAXDL"
say "  运行用户   $RUN_USER"

if [ "$DRY" = 1 ]; then
  say ""
  say "dry-run：以下内容不会执行。"
  say "  会把配置写进 $DIR/config.json："
  say "    library=$LIBRARY port=$PORT bind=$BIND max_downloads=$MAXDL"
  [ "$FNOS" = 1 ] && say "  会提示你在 NAS 上安装歌单导出脚本"
  say "  会创建 $DIR/.venv 并安装 requirements.txt"
  [ "$MODE" = systemd ] && say "  会写 /etc/systemd/system/$UNIT_NAME.service 并启动"
  exit 0
fi

# ---------- 9. 装系统依赖 ----------

step 9 "系统依赖"

install_pkgs() {
  case "$PKG" in
    apt-get)
      $SUDO apt-get update -qq || warn "apt-get update 失败，继续"
      $SUDO DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "$@" ;;
    dnf)    $SUDO dnf install -y -q "$@" ;;
    yum)    $SUDO yum install -y -q "$@" ;;
    pacman) $SUDO pacman -Sy --noconfirm --needed "$@" ;;
    *)      warn "跳过：$*（未识别包管理器）" ;;
  esac
}

case "$PKG" in
  apt-get) PKGS=(git python3-venv python3-pip curl) ;;
  dnf|yum) PKGS=(git python3-pip curl) ;;
  pacman) PKGS=(git python curl) ;;
  *) PKGS=() ;;
esac
if [ "${#PKGS[@]}" -gt 0 ]; then
  say "  安装：${PKGS[*]}"
  PKGLOG=$(mktemp)
  if ! install_pkgs "${PKGS[@]}" >"$PKGLOG" 2>&1; then
    warn "系统依赖没装全（仓库里已有的依赖不受影响），原因："
    tail -3 "$PKGLOG" | sed 's/^/    /'
  fi
  rm -f "$PKGLOG"
fi
command -v ffmpeg >/dev/null 2>&1 || {
  say "  可选：ffmpeg（部分源的分片下载与写标签用）"
  if [ "$(ask_yn "要一起装 ffmpeg 吗" y)" = y ]; then install_pkgs ffmpeg >/dev/null 2>&1 || warn "ffmpeg 安装失败，不影响主流程"; fi
}

# ---------- 10. 代码 ----------

step 10 "代码"

if is_repo "$DIR"; then
  if [ -n "$(git -C "$DIR" status --porcelain 2>/dev/null | head -1)" ]; then
    warn "$DIR 有未提交的改动，跳过 git pull"
  else
    say "  git pull"
    git -C "$DIR" pull --ff-only >/dev/null 2>&1 || warn "git pull 失败（网络或本地改动），继续用当前代码"
  fi
else
  say "  git clone $GIT_SRC → $DIR"
  $SUDO mkdir -p "$DIR"
  $SUDO chown "$RUN_USER" "$DIR" 2>/dev/null || true
  if ! git clone --depth 1 "$GIT_SRC" "$DIR"; then
    ssh_url="$GIT_SRC"
    case "$GIT_SRC" in
      https://github.com/*/*) ssh_url="git@github.com:${GIT_SRC#https://github.com/}" ;;
    esac
    if [ "$ssh_url" != "$GIT_SRC" ]; then
      warn "HTTPS 拉取失败，改用 SSH 再试一次（需要本机已配好 GitHub 密钥）"
      rm -rf "$DIR"
      git clone --depth 1 "$ssh_url" "$DIR" || die "clone 失败：网络不通，或用 --repo <你的镜像地址>"
    else
      die "clone 失败：网络不通，或用 --repo <你的镜像地址>"
    fi
  fi
fi

# ---------- 11. 虚拟环境 ----------

step 11 "Python 依赖（约 500MB，第一次会慢）"

VENV="$DIR/.venv"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV" || die "创建虚拟环境失败（缺 python3-venv？）"
fi
PIP="$VENV/bin/pip"
"$PIP" install -q --upgrade pip >/dev/null 2>&1 || true

try_pip() {
  # 默认源卡住时不要无限等：单包 20 秒超时、失败重试 2 次即放弃，交给下一个源
  local idx="$1" args=(-q --timeout 20 --retries 2 -r "$DIR/requirements.txt")
  [ -n "$idx" ] && args+=(-i "$idx")
  "$PIP" install "${args[@]}"
}

if [ -n "$MIRROR" ]; then
  say "  使用源：$MIRROR"
  try_pip "$(pip_index "$MIRROR")" || die "依赖安装失败"
else
  say "  先试默认源…"
  if ! try_pip ""; then
    say "  默认源失败，换清华镜像…"
    if ! try_pip "$(pip_index tuna)"; then
      say "  换阿里云镜像…"
      try_pip "$(pip_index aliyun)" || die "依赖安装失败：检查网络，或用 --mirror <你的镜像>"
    fi
  fi
fi
say "  完成：$("$VENV/bin/python" -c 'import musicdl;print("musicdl", musicdl.__version__)' 2>/dev/null || echo ok)"

# ---------- 12. 配置 ----------

step 12 "写配置 config.json"

CFG="$DIR/config.json"
export MLC_LIBRARY="$LIBRARY" MLC_PORT="$PORT" MLC_BIND="$BIND" MLC_MAXDL="$MAXDL" MLC_CFG="$CFG" MLC_DIR="$DIR"
"$VENV/bin/python" - <<'PY'
import json, os, pathlib, shutil, sys

cfg_path = pathlib.Path(os.environ["MLC_CFG"])
root = pathlib.Path(os.environ["MLC_DIR"])
old = {}
if cfg_path.exists():
    try:
        old = json.loads(cfg_path.read_text(encoding="utf-8") or "{}")
    except Exception:
        old = {}
    shutil.copy2(cfg_path, cfg_path.with_suffix(".json.bak"))

new = dict(old)
new.setdefault("bind", os.environ["MLC_BIND"])
new.setdefault("port", int(os.environ["MLC_PORT"]))
new.setdefault("library", os.environ["MLC_LIBRARY"])
new.setdefault("max_downloads", int(os.environ["MLC_MAXDL"]))
new.setdefault("data_dir", str(root / "data"))
new.setdefault("tls_cert", str(root / "certs/fullchain.pem"))
new.setdefault("tls_key", str(root / "certs/privkey.pem"))
new.setdefault("frontend_dir", str(root / "frontend"))
new.setdefault("search_size", 10)
new.setdefault("source_timeout", 90)
new.setdefault("cache_ttl", 1800)
new.setdefault("playlist_limit", 300)

cfg_path.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"  library={new['library']}  port={new['port']}  bind={new['bind']}")
if old:
    print("  已保留原有配置，备份在 config.json.bak")
PY

# ---------- 13. 常驻 ----------

step 13 "启动"

start_direct() {
  say "  直接启动（前台会占住终端，后台用 nohup 或 --mode systemd）"
}

if port_busy "$PORT"; then
  PID_HINT=""
  command -v ss >/dev/null 2>&1 && PID_HINT="$(ss -lntp 2>/dev/null | grep -E "[:.]$PORT\b" | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -1)"
  warn "端口 $PORT 已被占用${PID_HINT:+（pid $PID_HINT）}，启动会失败"
  say "    先停掉它：kill $PID_HINT   （或换个 --port）"
fi

if [ "$MODE" = systemd ]; then
  UNIT="/etc/systemd/system/$UNIT_NAME.service"
  $SUDO tee "$UNIT" >/dev/null <<UNIT_EOF
[Unit]
Description=musicdl-web
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$RUN_USER
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python $DIR/deploy/serve.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT_EOF
  $SUDO systemctl daemon-reload
  $SUDO systemctl enable "$UNIT_NAME" >/dev/null 2>&1 || true
  $SUDO systemctl restart "$UNIT_NAME"
  say "  systemd: $UNIT_NAME 已启动（开机自启）"
elif [ "$MODE" = mcsm ]; then
  say "  MCSM 需要你在面板里新建「通用实例」："
  say "    启动命令  bash $DIR/deploy/run.sh"
  say "    工作目录  $DIR"
  say "    端口      $PORT"
  say "    自动启动/自动重启 都打开"
  say "  仓库里的 deploy/mcsm_ctl.py 可以在面板外启停实例（要实例 uuid）"
else
  start_direct
fi

# ---------- 14. 健康检查 ----------

SCHEME="http"
[ -f "$DIR/certs/fullchain.pem" ] && [ -f "$DIR/certs/privkey.pem" ] && SCHEME="https"

if [ "$MODE" != none ]; then
  step 14 "健康检查"
  OK=0
  for i in $(seq 1 30); do
    if curl -sk -m 2 "$SCHEME://127.0.0.1:$PORT/api/health" -o /dev/null 2>/dev/null; then OK=1; break; fi
    sleep 1
  done
  if [ "$OK" = 1 ]; then
    say "  /api/health 正常"
  else
    warn "30 秒内没起来：看日志 journalctl -u $UNIT_NAME -n 50 或 $DIR/data/musicdl.log"
  fi
fi

# ---------- 15. 收尾 ----------

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
[ -z "$IP" ] && IP="<本机IP>"

say ""
say "────────────────────────────────────────"
say " 完成"
say "  打开      $SCHEME://$IP:$PORT"
say "  音乐库    $LIBRARY"
say "  配置      $DIR/config.json"
say "  日志      $DIR/data/musicdl.log"
[ "$MODE" = systemd ] && say "  服务      systemctl status $UNIT_NAME / journalctl -u $UNIT_NAME -f"
say "  卸载      bash $DIR/deploy/install.sh --uninstall"
say "────────────────────────────────────────"

if [ "$FNOS" = 1 ]; then
  say ""
  say " 飞牛歌单：在 NAS 上执行（不是这台机器）"
  say "   install -m755 $DIR/deploy/fnos/fnos-playlists-export.py /usr/local/bin/"
  say "   install -m644 $DIR/deploy/fnos/fnos-playlists.cron /etc/cron.d/fnos-playlists"
  say "   然后编辑 /etc/cron.d/fnos-playlists 里的 FNOS_MUSIC_DB 和 FNOS_PLAYLISTS_OUT"
fi
