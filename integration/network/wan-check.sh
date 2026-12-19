#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# One read-only snapshot. Never infer Internet reachability from a route.
set -uf
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
fail() { printf 'unavailable=%s\n' "$1"; exit 1; }
get() { uci -q get "$1" 2>/dev/null; }
field() { printf '%s\n' "$1" | jsonfilter -q -e "@.$2" 2>/dev/null; }

[ "$#" = 0 ] || fail arguments
[ "$(tr '\000' '\n' </proc/device-tree/compatible)" = "telstra,meteor2
mediatek,mt6890" ] || fail hardware
case "$(uname -r)" in 6.12.122|6.12.122-*) ;; *) fail kernel ;; esac
[ "$(tr ' ' '\n' </proc/cmdline | grep '^bootslot=')" = bootslot=a ] || fail slot
[ "$(tr ' ' '\n' </proc/cmdline | grep '^root=')" = root=/dev/mmcblk0p28 ] || fail slot
[ "$(get network.wan.proto)" = telstra ] || fail topology
[ "$(get network.wanb.proto)" = dhcp ] || fail topology
[ "$(get network.wanb.device)" = eth0 ] || fail topology
[ "$(get network.globals.packet_steering)" = 0 ] || fail steering
[ "$(get 'firewall.@defaults[0].flow_offloading')" = 0 ] || fail offload
case "$(get 'firewall.@defaults[0].flow_offloading_hw')" in ''|0) ;; *) fail hardware_offload ;; esac
[ ! -e /etc/config/sqm ] || fail sqm
[ ! -e /etc/config/mwan3 ] || fail other_manager
[ ! -e /etc/config/5gmodem ] || fail other_manager
for section in network firewall; do
    changes=$(uci -q changes "$section" 2>/dev/null) || fail pending
    [ -z "$changes" ] || fail pending
done
for iface in wan wanb; do
    case "$(get "network.$iface.defaultroute")" in ''|1) ;; *) fail default_route ;; esac
    [ -z "$(get "network.$iface.ip4table")$(get "network.$iface.ip6table")" ] || fail policy_routing
done
mobile=$(ubus -t 3 call network.interface.wan status 2>/dev/null) || fail mobile
wired=$(ubus -t 3 call network.interface.wanb status 2>/dev/null) || fail wired
[ "$(field "$mobile" proto)" = telstra ] || fail protocol
[ "$(field "$wired" proto)" = dhcp ] || fail protocol
[ "$(field "$mobile" up)" = true ] || fail mobile
[ "$(field "$mobile" pending)" = false ] || fail mobile
[ "$(field "$wired" up)" = true ] || fail wired
[ "$(field "$wired" pending)" = false ] || fail wired
[ "$(field "$wired" l3_device)" = eth0 ] || fail wired
dev=$(field "$mobile" l3_device) || fail mobile
printf '%s\n' "$dev" | grep -Eq '^ccmni[0-9]{1,10}$' || fail mobile
case "$dev" in *[!a-z0-9]*) fail mobile ;; esac
[ "$(cat "/sys/class/net/$dev/type" 2>/dev/null)" = 519 ] || fail raw_ip
for link in "$dev" eth0; do
    [ "$(cat "/sys/class/net/$link/carrier" 2>/dev/null)" = 1 ] || fail link
done
disc=$(tc qdisc show dev "$dev" 2>/dev/null) || fail qdisc
printf '%s\n' "$disc" | awk 'NR==1 && $1=="qdisc" && $2=="fq_codel" && $4=="root"{ok=1} END{exit !(ok && NR==1)}' || fail qdisc

# Reject multipath, extra defaults, missing metrics, source-specific and stale
# routes instead of guessing the preferred link. No actual packet is sent.
for family in 4 6; do
    routes=$(ip "-$family" route show default 2>/dev/null) || fail routing
    printf '%s\n' "$routes" | awk -v cell="$dev" -v family="$family" '
        NF {
            dev=""; metric=""; total++
            if ($1!="default") bad=1
            for(i=2;i<=NF;i++) {
                if ($i=="dev") { if(dev!="") bad=1; dev=$(++i) }
                else if ($i=="metric") { if(metric!="") bad=1; metric=$(++i) }
                else if ($i~/^(from|nexthop|linkdown|dead|expires)$/) bad=1
            }
            if (metric!~/^[0-9]+$/ || (dev!=cell && dev!="eth0")) bad=1
            metrics[dev]=metric+0
        }
        END {
            out="unknown"
            if (!bad && total==2 && cell in metrics && "eth0" in metrics && metrics[cell]!=metrics["eth0"])
                out=(metrics[cell]<metrics["eth0"]?"mobile":"wired")
            print "ipv" family "_lower_main_metric=" out
        }' || fail parse
done
echo 'reachability=untested'
