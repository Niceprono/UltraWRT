#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# One-shot local AW1000 Ultra diagnostic and supervised CCMNI RPS experiment.
# No startup hook, UCI changes, packet generator or wireless modifications.
set -u
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
umask 077
net=/sys/class/net
online=/sys/devices/system/cpu/online
lock=/tmp/ultrawrt-rps.lock

fail() { printf '%s\n' "$1" >&2; exit 1; }
usage() { fail 'usage: profile.sh [standard | plan PROFILE [HEX] | trial SECONDS PROFILE [HEX] --experimental]'; }
read_one() { cat "$1" 2>/dev/null || printf '?'; }
config() { uci -q get "$1" 2>/dev/null || printf '?'; }

mobile() {
    # netifd can reconnect on a different PDN. Do not infer it from carrier.
    status=$(ubus -t 3 call network.interface.wan status 2>/dev/null) || return 1
    [ "$(printf '%s\n' "$status" | jsonfilter -e '@.up')" = true ] || return 1
    [ "$(printf '%s\n' "$status" | jsonfilter -e '@.proto')" = telstra ] || return 1
    name=$(printf '%s\n' "$status" | jsonfilter -e '@.l3_device') || return 1
    case "$name" in ccmni[0-9]*) ;; *) return 1 ;; esac
    case "${name#ccmni}" in *[!0-9]*) return 1 ;; esac
    [ "$(read_one "$net/$name/type")" = 519 ] || return 1 # ARPHRD_RAWIP
    printf '%s\n' "$name"
}

irq_numbers() {
    # Only unshared IRQs corresponding to the driver's request_irq labels.
    awk -v label="$1" '$1 ~ /^[0-9]+:$/ && $NF == label && !/,/ {
        sub(/:$/, "", $1); print $1
    }' /proc/interrupts
}

mask() {
    # cpumask formatting depends on nr_cpu_ids.
    sed -n 's/^0*\([0-9a-f]\)$/\1/p' "$1" 2>/dev/null
}

report() {
    printf 'online=%s mobile=%s\n' "$(read_one "$online")" "$(mobile || printf '?')"
    printf 'steering=%s offload=%s offload_hw=%s\n' "$(config network.globals.packet_steering)" \
        "$(config 'firewall.@defaults[0].flow_offloading')" "$(config 'firewall.@defaults[0].flow_offloading_hw')"
    awk '/^cpu[0-9]+ /' /proc/stat
    awk '/^ *(NET_RX|NET_TX):/' /proc/softirqs
    awk '/^(MemTotal|MemAvailable):/' /proc/meminfo
    for label in DPMAIF_AP CCIF_AP_DATA; do
        ids=$(irq_numbers "$label")
        printf '%s=%s\n' "$label" "${ids:-?}"
        for irq in $ids; do
            awk -v id="$irq:" '$1==id {
                printf "%s counts", $NF
                for(i=2; i<=NF && $i~/^[0-9]+$/; i++) printf " %s",$i
                print ""
            }' /proc/interrupts
            printf 'irq=%s affinity=%s effective=%s\n' "$irq" \
                "$(read_one "/proc/irq/$irq/smp_affinity")" "$(read_one "/proc/irq/$irq/effective_affinity")"
        done
    done
    for f in /sys/class/thermal/thermal_zone*/temp /sys/devices/system/cpu/cpufreq/policy*/scaling_governor; do
        [ -r "$f" ] && printf '%s=%s\n' "$f" "$(read_one "$f")"
    done
    # Only standard device names. Never dump addresses, SSIDs, cells or UCI.
    for path in "$net"/*; do
        dev=${path##*/}
        case "$dev" in *[!a-z0-9-]*) continue ;; esac
        printf '%s\n' "$dev" | grep -Eq '^((ccmni|eth|lan|wlan)[0-9]+|phy[0-9]+-ap[0-9]+)$' || continue
        printf '%s carrier=%s' "$dev" "$(read_one "$path/carrier")"
        case "$dev" in
            ccmni*) printf ' rx_bytes=%s tx_bytes=%s' "$(read_one "$path/statistics/rx_bytes")" "$(read_one "$path/statistics/tx_bytes")" ;;
            eth*|lan*) printf ' speed_Mbps=%s' "$(read_one "$path/speed")" ;;
        esac
        for f in "$path"/queues/rx-*/rps_cpus "$path"/queues/tx-*/xps_cpus; do
            [ -r "$f" ] && printf ' %s=%s' "${f#"$path"/queues/}" "$(read_one "$f")"
        done
        printf '\n'
        tc qdisc show dev "$dev" 2>/dev/null | awk '$1=="qdisc"{print "  qdisc=" $2}'
        if command -v ethtool >/dev/null; then
            ethtool -k "$dev" 2>/dev/null | awk '/^(generic-receive|generic-segmentation|tcp-segmentation)-offload:/ {print "  " $1,$2}'
        fi
    done
    iw reg get 2>/dev/null | awk '/^country [A-Z0-9][A-Z0-9]:/ {print $1,$2,$3; n++} END {if (!n) print "country ?"}'
    for phy in /sys/class/ieee80211/phy*; do
        [ -d "$phy" ] || continue
        iw phy "${phy##*/}" info 2>/dev/null | awk -v phy="${phy##*/}" '
            /Band [0-9]+:|Iftypes:/ {ap=($0 ~ /HE Iftypes:.*[ ,]AP([ ,]|$)/); if (ap) he=1}
            ap && /HE40\/HE80\/5GHz/ {w80=1}
            ap && /HE160\/5GHz/ {w160=1}
            END {print phy,"HE_AP=" (he?"advertised":"?"),"HE80=" (w80?"advertised":"?"),"HE160=" (w160?"advertised":"?")}'
    done
}

case "${1:-standard}" in
    standard) [ "$#" -le 1 ] || usage; report; exit 0 ;;
    plan) shift; seconds=0 ;;
    trial)
        seconds=${2:-}
        case "$seconds" in [1-9]|[1-9][0-9]|[12][0-9][0-9]|300) ;; *) usage ;; esac
        shift 2 ;;
    *) usage ;;
esac
profile=${1:-}
case "$profile" in
    performance) target=6 ;;
    latency) target=2 ;;
    eco) target=0 ;;
    custom) case "${2:-}" in [0-9a-f]) target=$2; shift ;; *) usage ;; esac ;;
    *) usage ;;
esac
shift
if [ "$seconds" = 0 ]; then
    [ "$#" = 0 ] || usage
    printf 'plan profile=%s rps=%s mobile=%s (read only)\n' "$profile" "$target" "$(mobile || printf '?')"
    exit 0
fi
[ "$#" = 1 ] || usage
[ "$1" = --experimental ] || usage

# Strict scope for this experiment. The existing upstream policy owns the
# standard mask. Never overwrite an unknown baseline, qdisc or affinity.
[ "$(tr '\000' '\n' </proc/device-tree/compatible)" = "telstra,meteor2
mediatek,mt6890" ] || fail 'wrong hardware'
case "$(uname -r)" in 6.12.122|6.12.122-*) ;; *) fail 'unexpected kernel' ;; esac
awk '{for(i=1;i<=NF;i++) {
    if($i ~ /^bootslot=/) slot += ($i=="bootslot=a"?1:2)
    if($i ~ /^root=/) root += ($i=="root=/dev/mmcblk0p28"?1:2)
}} END {exit !(slot==1 && root==1)}' /proc/cmdline || fail 'not slot A'
[ "$(read_one "$online")" = 0-3 ] || fail 'unexpected CPUs'
[ "$(config network.globals.packet_steering)" = 0 ] || fail 'steering'
[ "$(config 'firewall.@defaults[0].flow_offloading')" = 0 ] || fail 'offload'
case "$(uci -q get 'firewall.@defaults[0].flow_offloading_hw')" in ''|0) ;; *) fail 'hardware offload' ;; esac
[ ! -e /etc/config/sqm ] || fail 'SQM configured'
for label in DPMAIF_AP CCIF_AP_DATA; do
    irq=$(irq_numbers "$label")
    case "$irq" in ''|*[!0-9]*) fail 'missing or ambiguous IRQ' ;; esac
    [ "$(mask "/proc/irq/$irq/smp_affinity")" = 2 ] || fail 'nonstandard IRQ'
    if [ -r "/proc/irq/$irq/effective_affinity" ]; then
        [ "$(mask "/proc/irq/$irq/effective_affinity")" = 2 ] || fail 'effective IRQ'
    fi
done
dev=$(mobile) || fail 'no active raw-IP mobile WAN'
index=$(read_one "$net/$dev/ifindex")
case "$index" in ''|*[!0-9]*) fail 'ifindex' ;; esac
disc=$(tc qdisc show dev "$dev") || fail 'tc'
printf '%s\n' "$disc" | awk '$1=="qdisc" && $2=="fq_codel" && $4=="root"{n++} END{exit !(n==1 && NR==1)}' || fail 'qdisc'
set -- "$net/$dev"/queues/rx-*
[ "$#" = 1 ] || fail 'unexpected RX count'
[ "$1" = "$net/$dev/queues/rx-0" ] || fail 'unexpected RX layout'
[ "$(read_one "$1/rps_flow_cnt")" = 0 ] || fail 'RFS'
file=$1/rps_cpus
[ -w "$file" ] || fail 'RPS not writable'
[ "$(mask "$file")" = 4 ] || fail 'nonstandard RPS'
[ "$target" != 4 ] || fail 'already standard'

same_device() { [ "$(read_one "$net/$dev/ifindex")" = "$index" ]; }
restore() {
    rc=$?
    trap - EXIT
    trap '' HUP INT TERM PIPE
    if [ "$armed" = 1 ]; then
        if ! same_device; then
            echo 'device replaced, restore skipped' >&2; rc=1
        elif [ "$(mask "$file")" = "$target" ]; then
            if printf '4\n' >&4 && [ "$(mask "$file")" = 4 ]; then
                echo 'restored rps=4'
            else
                echo 'restore failed, inspect RPS locally' >&2; rc=1
            fi
        else
            echo 'RPS changed externally, restore skipped' >&2; rc=1
        fi
    fi
    rmdir "$lock" || rc=1
    exit "$rc"
}

mkdir "$lock" || fail 'another trial or stale lock'
armed=0
trap restore EXIT
trap 'exit 1' HUP INT TERM PIPE
# Pin both writes to the same device, even if the name is later reused.
exec 3<>"$file" 4<>"$file"
same_device || fail 'device replaced'
[ "$(mask "$file")" = 4 ] || fail 'device changed'
armed=1
printf '%s\n' "$target" >&3 || fail 'RPS write'
[ "$(mask "$file")" = "$target" ] || fail 'RPS readback'
printf 'trial %s rps=%s seconds=%s\n' "$dev" "$target" "$seconds"
while [ "$seconds" -gt 0 ]; do
    sleep 1 || exit 1
    same_device || fail 'device replaced'
    [ "$(mask "$file")" = "$target" ] || fail 'trial interrupted'
    if [ $((seconds % 10)) = 1 ]; then
        [ "$(mobile)" = "$dev" ] || fail 'mobile WAN changed'
    fi
    seconds=$((seconds - 1))
done
