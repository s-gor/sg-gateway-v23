#!/usr/bin/env bash
set -Eeuo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
[[ -c /dev/kvm ]] || { echo "Hardware virtualization unavailable"; exit 1; }
RUN="$(realpath "$1")"
NODE="$(realpath "$(dirname "$0")/ci_2307_node.py")"
LAB="$(mktemp -d "$RUNNER_TEMP/sg2307-two.XXXXXX")"
chmod 700 "$LAB"
cd "$LAB"
A=10.77.31.11; B=10.77.31.12
BR=sglab2307
WAN="$(ip -4 route show default | awk 'NR==1 {print $5}')"
cleanup() {
  set +e
  for f in "$LAB"/vm-*.pid; do [[ -f "$f" ]] && sudo kill "$(sudo cat "$f")" 2>/dev/null; done
  if [[ -f "$LAB/client.pid" ]]; then kill "$(cat "$LAB/client.pid")" 2>/dev/null; fi
  if [[ -f "$LAB/origin.pid" ]]; then kill "$(cat "$LAB/origin.pid")" 2>/dev/null; fi
  sudo iptables -t nat -D POSTROUTING -s 10.77.31.0/24 -o "$WAN" -j MASQUERADE
  sudo iptables -D FORWARD -i "$BR" -o "$WAN" -j ACCEPT
  sudo iptables -D FORWARD -o "$BR" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  sudo ip link delete "$BR"
  rm -f "$LAB"/client-config.json "$LAB"/bundle.json "$LAB"/key "$LAB"/key.pub
}
diagnostics() {
  set +e
  for ip in "$A" "$B"; do
    remote "$ip" 'sudo systemctl show xray mihomo sg-gateway-cascade sg-gateway-cascade-awg-ingress sg-gateway-awg31 -p Id -p ActiveState -p SubState -p Result -p NRestarts -p ExecMainStatus' 2>/dev/null || true
    remote "$ip" 'sudo journalctl -u xray -u mihomo -u sg-gateway-cascade -u sg-gateway-cascade-awg-ingress -n 150 --no-pager --output=cat | grep -Ei "start request repeated|start-limit|failed|exit-code|address already in use|permission denied|timed out|restart counter" | cut -c1-240' 2>/dev/null || true
  done
}
trap cleanup EXIT
trap 'rc=$?; diagnostics; exit "$rc"' ERR
sudo apt-get update -qq
sudo apt-get install -y -qq qemu-system-x86 qemu-utils cloud-image-utils tcpdump
series="${SG_LAB_UBUNTU_SERIES:-noble}"
case "$series" in noble|resolute) ;; *) echo "Unsupported lab series"; exit 1 ;; esac
image="$series-server-cloudimg-amd64.img"
base="https://cloud-images.ubuntu.com/$series/current"
minimal="${SG_LAB_MINIMAL_BOOTSTRAP_ONLY:-0}"
nodes=(11 12)
if [[ "$minimal" == 1 ]]; then
  [[ "$series" == resolute ]]
  image="ubuntu-26.04-minimal-cloudimg-amd64.img"
  base="https://cloud-images.ubuntu.com/minimal/releases/resolute/release"
  nodes=(11)
fi
memory="${SG_LAB_VM_MEMORY_MB:-1536}"
[[ "$memory" =~ ^[0-9]+$ ]]
echo "Ubuntu $series: $memory MiB per guest"
curl -fLS --retry 3 "$base/$image" -o "$image"
curl -fLS --retry 3 "$base/SHA256SUMS" -o SHA256SUMS
grep -E "[ *]$image$" SHA256SUMS | sha256sum -c -
ssh-keygen -q -t ed25519 -N '' -f key
pub="$(cat key.pub)"
sudo ip link add "$BR" type bridge
sudo ip address add 10.77.31.1/24 dev "$BR"
sudo ip link set "$BR" up
sudo sysctl -w net.ipv4.ip_forward=1
sudo iptables -t nat -A POSTROUTING -s 10.77.31.0/24 -o "$WAN" -j MASQUERADE
sudo iptables -I FORWARD -i "$BR" -o "$WAN" -j ACCEPT
sudo iptables -I FORWARD -o "$BR" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
for n in "${nodes[@]}"; do
  ipaddr="10.77.31.$n"
  mac="52:54:00:23:07:$n"
  cat > "user-$n" <<EOF
#cloud-config
hostname: sg-lab-$n
users:
  - name: ubuntu
    sudo: ALL=(ALL) NOPASSWD:ALL
    groups: [adm, sudo]
    shell: /bin/bash
    ssh_authorized_keys:
      - $pub
package_update: false
package_upgrade: false
ssh_pwauth: false
runcmd:
  - [touch, /etc/sg2307-ci-disposable]
EOF
  cat > "meta-$n" <<EOF
instance-id: sg2307-ci-$n
local-hostname: sg-lab-$n
EOF
  cat > "net-$n" <<EOF
version: 2
ethernets:
  lab:
    match:
      macaddress: "$mac"
    set-name: eth0
    addresses: [$ipaddr/24]
    routes:
      - to: default
        via: 10.77.31.1
    nameservers:
      addresses: [1.1.1.1, 8.8.8.8]
EOF
  cloud-localds --network-config="net-$n" "seed-$n.img" "user-$n" "meta-$n"
  qemu-img create -f qcow2 -F qcow2 -b "$LAB/$image" "disk-$n.qcow2" 20G
  sudo ip tuntap add "sgtap$n" mode tap
  sudo ip link set "sgtap$n" master "$BR"
  sudo ip link set "sgtap$n" up
  sudo qemu-system-x86_64 -daemonize -pidfile "$LAB/vm-$n.pid" -accel kvm -cpu host -m "$memory" -smp 2 \
    -drive "file=$LAB/disk-$n.qcow2,if=virtio" -drive "file=$LAB/seed-$n.img,format=raw,if=virtio" \
    -netdev "tap,id=net0,ifname=sgtap$n,script=no,downscript=no" -device "virtio-net-pci,netdev=net0,mac=$mac" \
    -display none -monitor none -serial "file:$LAB/serial-$n.log"
done
opts=(-i "$LAB/key" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o "UserKnownHostsFile=$LAB/known_hosts" -o ConnectTimeout=3)
remote(){ local ip="$1"; shift; ssh "${opts[@]}" "ubuntu@$ip" "$@"; }
copy(){ scp "${opts[@]}" "$1" "ubuntu@$2:$3"; }
wait_ssh() {
  for i in $(seq 1 100); do remote "$1" true >/dev/null 2>&1 && return 0; sleep 3; done
  return 1
}
install_node() {
  local ip="$1"
  wait_ssh "$ip"
  remote "$ip" 'sudo cloud-init status --wait; test -f /etc/sg2307-ci-disposable'
  copy "$RUN" "$ip" /home/ubuntu/sg2307.run
  copy "$NODE" "$ip" /home/ubuntu/lab-node.py
  remote "$ip" 'set -e; umask 077; openssl rand -hex 24 > /home/ubuntu/install.pw; sudo env SG_GATEWAY_ADMIN_PASSWORD_FILE=/home/ubuntu/install.pw bash /home/ubuntu/sg2307.run > /home/ubuntu/sg-install.log 2>&1 || { grep -E '\''\[ERROR\]|Traceback|FAILED|Error:'\'' /home/ubuntu/sg-install.log | tail -n 25 || true; rm -f /home/ubuntu/install.pw; exit 1; }; rm -f /home/ubuntu/install.pw'
  # Private laboratory addresses only, no protocol/runtime source modification.
  remote "$ip" "sudo sed -i -E 's/^SG_GATEWAY_PUBLIC_ADDRESS=.*/SG_GATEWAY_PUBLIC_ADDRESS=$ip/;s/^SG_GATEWAY_PUBLIC_IPV4=.*/SG_GATEWAY_PUBLIC_IPV4=$ip/' /etc/sg-gateway/sg-gateway.env /etc/sg-gateway/runtime.env; sudo systemctl restart sg-hostd sg-gateway; sudo nginx -t"
}
node(){ local ip="$1"; shift; remote "$ip" "sudo /opt/sg-gateway/.venv/bin/python /home/ubuntu/lab-node.py $*"; }
if [[ "$minimal" == 1 ]]; then
  wait_ssh "$A"
  remote "$A" 'sudo cloud-init status --wait; test -f /etc/sg2307-ci-disposable; cat /etc/os-release; free -m; sudo apt-get update -qq'
  # Compare exact old and new APT requests on the same untouched image.
  remote "$A" 'set -e; dpkg -l > /home/ubuntu/packages-before.txt; ! grep -Eq "^ii +(build-essential|gcc|g\+\+|python3-dev|python3-pip|dkms) " /home/ubuntu/packages-before.txt; apt-get -s -o APT::Install-Recommends=true install ca-certificates curl tar gzip unzip zstd jq openssl python3 python3-venv python3-pip > /home/ubuntu/apt-before.txt; apt-get -s --no-install-recommends install ca-certificates curl tar gzip unzip zstd jq openssl python3 python3-venv > /home/ubuntu/apt-after.txt; echo "OLD BOOTSTRAP PLAN"; grep -E "^(Inst |[0-9]+ upgraded)" /home/ubuntu/apt-before.txt; echo "NEW BOOTSTRAP PLAN"; grep -E "^(Inst |[0-9]+ upgraded)" /home/ubuntu/apt-after.txt; ! grep -Eq "^Inst (build-essential|gcc(-[0-9]+)?|g\+\+(-[0-9]+)?|python3-dev|python3-pip|dkms)( |$)" /home/ubuntu/apt-after.txt; test "$(grep -c "^Inst " /home/ubuntu/apt-after.txt || true)" -lt "$(grep -c "^Inst " /home/ubuntu/apt-before.txt)"'
  install_node "$A"
  remote "$A" 'set -e; tr "\r" "\n" < /home/ubuntu/sg-install.log | grep -E "\[OK\].*Этап (1|5)/22"; sudo /opt/sg-gateway/.venv/bin/python -m pip --version; sudo /opt/sg-gateway/.venv/bin/python -c "import flask, waitress"; sudo /usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json; sudo nginx -t; for svc in sg-gateway sg-hostd xray mihomo nginx sg-gateway-awg31; do sudo systemctl is-active --quiet "$svc"; done; test "$(sudo /opt/sg-gateway/awg31/bin/awg show awg31 listen-port)" = 10451; test "$(sudo systemctl show sg-gateway-awg31.service -p NRestarts --value)" = 0; sudo test -x /opt/sg-gateway/awg31/bin/amneziawg-go; echo "Minimal Ubuntu 26.04 full installation with venv-only pip and live AWG31 userspace: PASS"'
  exit 0
fi
if [[ -n "${SG_LAB_OLD_RUN:-}" ]]; then
  old_run="$(realpath "$SG_LAB_OLD_RUN")"
  new_run="$RUN"
  RUN="$old_run"
  install_node "$A"
  RUN="$new_run"
  remote "$A" 'set -e; test "$(sudo cat /opt/sg-gateway/VERSION)" = 0.1.0-023.06; ! sudo systemctl is-active --quiet sg-gateway-cascade.service; sudo install -d -m 0700 /root/sg-upgrade-proof'
  copy "$(dirname "$NODE")/ci_2306_upgrade_snapshot.py" "$A" /home/ubuntu/ci-upgrade-snapshot.py
  remote "$A" 'sudo python3 /home/ubuntu/ci-upgrade-snapshot.py before'
  install_node "$A"
  remote "$A" 'set -e; test "$(sudo cat /opt/sg-gateway/VERSION)" = 0.1.0-023.07; grep -F "Выполняется безопасное обновление" /home/ubuntu/sg-install.log; sudo python3 /home/ubuntu/ci-upgrade-snapshot.py after; sudo /usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json; for svc in sg-gateway sg-hostd nginx xray mihomo; do sudo systemctl is-active --quiet "$svc"; done; echo "Actual 23.06 to 23.07 in-place upgrade: PASS"'
  install_node "$B"
else
  install_node "$A" & apid=$!
  install_node "$B" & bpid=$!
  wait "$apid"; wait "$bpid"
fi
node "$B" exit
scp "${opts[@]}" "ubuntu@$B:/home/ubuntu/bundle.json" "$LAB/bundle.json"
copy "$LAB/bundle.json" "$A" /home/ubuntu/bundle.json
node "$A" client
scp "${opts[@]}" "ubuntu@$A:/home/ubuntu/client-config.json" "$LAB/client-config.json"
remote "$A" 'sudo cat /usr/local/bin/xray' > "$LAB/xray"
chmod 700 "$LAB/xray"
"$LAB/xray" run -test -config "$LAB/client-config.json"
"$LAB/xray" run -config "$LAB/client-config.json" > "$LAB/client.log" 2>&1 &
echo "$!" > client.pid
sleep 5
# A separate external destination makes packet attribution independent of
# the identical public NAT address used by the two guest VMs.
origin=example.com
origin_ip="$(getent ahostsv4 "$origin" | awk 'NR==1{print $1}')"
[[ -n "$origin_ip" ]]
probe(){
  local want="$1" other="$2" label="$3" trace="$LAB/$3.pcap"
  sudo timeout --signal=INT 22 tcpdump -ni "$BR" -s 96 -U -w "$trace" "tcp and dst host $origin_ip and dst port 443 and (src host $A or src host $B)" >/dev/null 2>&1 &
  local cap=$!
  sleep 2
  curl --noproxy '' --proxy socks5://127.0.0.1:19090 --resolve "$origin:443:$origin_ip" --fail --silent --show-error --max-time 15 "https://$origin/" -o /dev/null
  wait "$cap" || test "$?" -eq 124
  sudo tcpdump -nnr "$trace" 2>/dev/null | grep -F "$want." > /dev/null
  if sudo tcpdump -nnr "$trace" 2>/dev/null | grep -F "$other." >/dev/null; then echo "$label leaked through wrong VM"; exit 1; fi
  echo "$label: expected VM egress $want PASS"
}
probe "$A" "$B" direct
node "$A" import
node "$A" save-transaction
probe "$B" "$A" save_transaction
# Use public HTTPS destinations instead of private .test targets, which can
# be rejected by Xray's native private-address safety policy.
# Resolve on the runner AND both guests to cover DNS answer differences.
origin_ips(){
  local name="$1"
  { getent ahostsv4 "$name"; remote "$A" "getent ahostsv4 '$name'"; remote "$B" "getent ahostsv4 '$name'"; } | awk '$2=="STREAM"{print $1}' | sort -u
}
mapfile -t domain_ips < <(origin_ips example.com)
mapfile -t ip_ips < <(origin_ips api4.ipify.org)
mapfile -t cascade_ips < <(origin_ips www.iana.org)
(( ${#domain_ips[@]} > 0 && ${#ip_ips[@]} > 0 && ${#cascade_ips[@]} > 0 ))
# Fail explicitly if the three origin sets overlap; no ambiguous attribution.
for item in "${domain_ips[@]}" "${cascade_ips[@]}"; do
  for ip in "${ip_ips[@]}"; do [[ "$item" != "$ip" ]] || { echo "Split origins overlap"; exit 1; }; done
done
node "$A" split-routing example.com "${ip_ips[@]}"
sleep 5
split_probe(){
  local name="$1" want="$2" other="$3" mode="$4" label="$5"; shift 5
  local ip filter="" trace="$LAB/$label.pcap"
  for ip in "$@"; do filter="${filter:+$filter or }dst host $ip"; done
  sudo timeout --signal=INT 22 tcpdump -ni "$BR" -s 96 -U -w "$trace" "tcp and dst port 443 and ($filter) and (src host $A or src host $B)" >/dev/null 2>&1 &
  local cap=$!
  sleep 2
  if [[ "$mode" == literal ]]; then
    # Send the real public IP through SOCKS and retain TLS hostname verification.
    curl --noproxy '' --proxy socks5://127.0.0.1:19090 --resolve "$name:443:$1" --fail --silent --show-error --max-time 15 "https://$name/" -o /dev/null
    remote "$A" "curl --noproxy '' --proxy socks5://127.0.0.1:10492 --resolve '$name:443:$1' --fail --silent --show-error --max-time 15 'https://$name/' -o /dev/null"
  else
    curl --noproxy '' --proxy socks5h://127.0.0.1:19090 --fail --silent --show-error --max-time 15 "https://$name/" -o /dev/null
    remote "$A" "curl --noproxy '' --proxy socks5h://127.0.0.1:10492 --fail --silent --show-error --max-time 15 'https://$name/' -o /dev/null"
  fi
  wait "$cap" || test "$?" -eq 124
  local packets
  packets="$(sudo tcpdump -nnr "$trace" 2>/dev/null)"
  grep -F "$want." <<<"$packets" >/dev/null
  if grep -F "$other." <<<"$packets" >/dev/null; then echo "$label leaked through wrong VM"; exit 1; fi
  echo "Split routing $label: native/shared egress $want PASS"
}
split_probe example.com "$A" "$B" domain domain_direct "${domain_ips[@]}"
split_probe api4.ipify.org "$A" "$B" literal literal_direct "${ip_ips[@]}"
split_probe api4.ipify.org "$A" "$B" domain resolved_direct "${ip_ips[@]}"
split_probe www.iana.org "$B" "$A" domain other_cascade "${cascade_ips[@]}"
# Switching the selected transport must not overwrite the user policy.
node "$A" mode reality_tcp
sleep 5
split_probe example.com "$A" "$B" domain domain_after_switch "${domain_ips[@]}"
split_probe www.iana.org "$B" "$A" domain cascade_after_switch "${cascade_ips[@]}"
node "$A" restore-cascade-policy
for channel in reality_tcp xhttp_reality awg31 mieru; do
  node "$A" mode "$channel"
  sleep 8
  probe "$B" "$A" "$channel"
done
node "$A" disable
if curl --noproxy '' --proxy socks5://127.0.0.1:19090 --resolve "$origin:443:$origin_ip" --fail --silent --max-time 10 "https://$origin/" -o /dev/null; then
  echo "Disabled Cascade leaked traffic"; exit 1
fi
node "$A" enable
node "$A" mode reality_tcp
# Exercise repeated rapid switches without hiding a failed operation with retries.
for channel in mieru reality_tcp xhttp_reality awg31 reality_tcp; do
  node "$A" mode "$channel"
done
probe "$B" "$A" repeated_switches
before_a="$(remote "$A" cat /proc/sys/kernel/random/boot_id)"
before_b="$(remote "$B" cat /proc/sys/kernel/random/boot_id)"
remote "$A" 'sudo systemctl reboot --no-block' || true
remote "$B" 'sudo systemctl reboot --no-block' || true
sleep 15
for ip in "$A" "$B"; do wait_ssh "$ip"; done
[[ "$(remote "$A" cat /proc/sys/kernel/random/boot_id)" != "$before_a" ]]
[[ "$(remote "$B" cat /proc/sys/kernel/random/boot_id)" != "$before_b" ]]
for ip in "$A" "$B"; do
  remote "$ip" 'for i in sg-gateway sg-hostd nginx xray sg-gateway-awg31; do sudo systemctl is-active --quiet "$i" || exit 1; done; test "$(sudo systemctl show sg-gateway-awg31 -p NRestarts --value)" = 0'
done
node "$A" check reality_tcp
sleep 8
probe "$B" "$A" rebooted
node "$A" no-heartbeat
node "$A" cpu & pida=$!
node "$B" cpu & pidb=$!
wait "$pida"; wait "$pidb"
echo "Two-server Cascade and Routing lifecycle: PASS"
if [[ "$series" == resolute ]]; then
  remote "$A" 'set -e; test -f /etc/sg2307-ci-disposable; sudo cp /opt/sg-gateway/deploy/full-uninstall-ubuntu.sh /home/ubuntu/uninstall-test.sh; sudo env SG_GATEWAY_UNINSTALL_CONFIRM="DELETE SG-GATEWAY" bash /home/ubuntu/uninstall-test.sh; sudo nginx -t'
  install_node "$A"
  remote "$A" 'set -e; for svc in sg-gateway sg-hostd nginx xray mihomo sg-gateway-awg31; do sudo systemctl is-active --quiet "$svc.service"; done; sudo systemctl is-enabled --quiet mihomo.service; sudo nginx -t; curl -fsS --max-time 10 http://127.0.0.1:63443/login -o /dev/null'
  echo "Ubuntu 26.04 configured Cascade uninstall and same-guest reinstall: PASS"
fi
