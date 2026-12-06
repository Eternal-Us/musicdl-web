#!/usr/bin/env bash
# 证书部署后的收尾：校验证书、修正权限、重启 MCSM 实例、等健康检查通过。
# 证书工具把文件放到 playbook 里配置的路径后，后置命令调用这个脚本即可。
set -uo pipefail

ROOT="${MUSICDL_WEB_ROOT:-/opt/musicdl-web}"
CERT="${MUSICDL_TLS_CERT:-$ROOT/certs/fullchain.pem}"
KEY="${MUSICDL_TLS_KEY:-$ROOT/certs/privkey.pem}"
DOMAIN="${MUSICDL_DOMAIN:-}"
UUID="${MCSM_INSTANCE:-}"
HEALTH="https://127.0.0.1:${MUSICDL_PORT:-8778}/api/health"

fail() { echo "[cert] $*" >&2; exit 1; }

[ -s "$CERT" ] || fail "证书不存在或为空: $CERT"
[ -s "$KEY" ] || fail "私钥不存在或为空: $KEY"
command -v openssl >/dev/null || fail "缺 openssl"

chown root:root "$CERT" "$KEY" 2>/dev/null || true
chmod 644 "$CERT"
chmod 600 "$KEY"

# 证书与私钥必须是一对，否则 uvicorn 起不来（比重启后才发现更好）
pub_cert="$(openssl x509 -in "$CERT" -noout -pubkey 2>/dev/null | openssl md5 2>/dev/null)"
pub_key="$(openssl pkey -in "$KEY" -pubout 2>/dev/null | openssl md5 2>/dev/null)"
[ -n "$pub_cert" ] || fail "证书解析失败（不是 PEM 格式？）: $CERT"
[ "$pub_cert" = "$pub_key" ] || fail "证书与私钥不匹配，已放弃重启"

san="$(openssl x509 -in "$CERT" -noout -ext subjectAltName 2>/dev/null | tail -n 1 | sed 's/^ *//')"
cn="$(openssl x509 -in "$CERT" -noout -subject 2>/dev/null | sed 's/^subject=//')"
echo "[cert] subject: $cn"
echo "[cert] SAN    : ${san:-无}"
echo "[cert] 到期   : $(openssl x509 -in "$CERT" -noout -enddate 2>/dev/null | cut -d= -f2)"
case "$san$cn" in
    *"$DOMAIN"*) : ;;
    *) echo "[cert] 警告：证书里没有 $DOMAIN，浏览器会报名称不匹配" ;;
esac

echo "[cert] 重启 MCSM 实例 $UUID ..."
if /usr/bin/python3 "$ROOT/deploy/mcsm_ctl.py" restart "$UUID" >/dev/null 2>&1; then
    echo "[cert] 已下发重启"
else
    echo "[cert] 重启调用失败，请到 MCSM 面板手动点重启" >&2
fi

for _ in $(seq 1 30); do
    code="$(curl -sk -o /dev/null -w '%{http_code}' --max-time 3 "$HEALTH" 2>/dev/null)"
    if [ "$code" = "200" ]; then
        echo "[cert] OK：https://$DOMAIN:${MUSICDL_PORT:-8778} 健康检查 200"
        exit 0
    fi
    sleep 1
done

echo "[cert] 重启后健康检查没通过（$HEALTH），去 MCSM 实例控制台看日志" >&2
exit 3
