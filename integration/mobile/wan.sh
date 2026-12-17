#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Local evidence only. 0 = usable, 1 = stale, 2 = unknown / no authority.
# Never infer the WAN by scanning ccmni* (other contexts can be active).
uw_field() { printf '%s\n' "$1" | jsonfilter -q -e "$2" 2>/dev/null; }
uw_snapshot() {
	local dev addr addrs routes carrier
	[ "$(uw_field "$1" '@.proto')" = telstra ] &&
		[ "$(uw_field "$1" '@.up')" = true ] &&
		[ "$(uw_field "$1" '@.pending')" = false ] || return 2
	dev=$(uw_field "$1" '@.l3_device') || return 2
	case "$dev" in ccmni[0-9]*) ;; *) return 2;; esac
	case "${dev#ccmni}" in *[!0-9]*) return 2;; esac
	[ "${#dev}" -le 15 ] || return 2
	printf '%s\n' "$dev"
	[ -d "/sys/class/net/$dev" ] || return 1
	# Linux can return EINVAL on carrier when IFF_UP was cleared.
	carrier=$(cat "/sys/class/net/$dev/carrier" 2>/dev/null) || carrier=
	case "$carrier" in
		1) ;;
		0) return 1;;
		*) [ "$(cat "/sys/class/net/$dev/operstate" 2>/dev/null)" != down ] || return 1
		   return 2;;
	esac
	addr=$(uw_field "$1" '@["ipv4-address"][0].address') || addr=
	if [ -n "$addr" ]; then
		case "$addr" in *[!0-9.]*) return 2;; esac
		printf '%s\n' "$addr" | awk -F'[.]' 'NF!=4||!$1||$1==127||$1>=224{exit 1}
			{for(i=1;i<=4;i++)if($i==""||$i>255||$i~/^0[0-9]/)exit 1}' || return 2
		addrs=$(ip -4 addr show dev "$dev" 2>/dev/null) || return 2
		printf '%s\n' "$addrs" | awk -v a="$addr" '$1=="inet"{split($2,x,"/");if(x[1]==a)ok=1}END{exit !ok}' || return 1
		routes=$(ip -4 route show default 2>/dev/null) || return 2
		printf '%s\n' "$routes" | awk -v dev="$dev" '$1=="default"{
			for(i=2;i<NF;i++)if($i=="dev"&&$(i+1)==dev)ok=1
		}END{exit !ok}' || return 1
	else
		addrs=$(ip -6 addr show dev "$dev" scope global 2>/dev/null) || return 2
		printf '%s\n' "$addrs" | awk '$1=="inet6"{ok=1}END{exit !ok}' || return 2
		routes=$(ip -6 route show default 2>/dev/null) || return 2
		printf '%s\n' "$routes" | awk -v dev="$dev" '$1=="default"{
			for(i=2;i<NF;i++)if($i=="dev"&&$(i+1)==dev)ok=1
		}END{exit !ok}' || return 1
	fi
}
uw_reg_ok() {
	local reg roaming
	roaming=${1:-$(uci -q get network.wan.roaming)}
	reg=$(timeout -s KILL 6 telstra-cli --check_nw_status 2>/dev/null |
		grep -o 'MIPC_NW_REGISTER_STATE_[A-Z_]*' | tail -1)
	case "$reg" in
		MIPC_NW_REGISTER_STATE_HOME) return 0;;
		MIPC_NW_REGISTER_STATE_ROAMING) [ "$roaming" = 1 ]; return;;
		*) return 1;;
	esac
}
uw_read() { timeout -s KILL 3 ifstatus wan 2>/dev/null; }
uw_current() {
	local json
	json=$(uw_read) || return 2
	uw_snapshot "$json"
}
# A forced reconnect is only appropriate for the standard, managed WAN.
uw_managed() {
	[ "$(uw_field "$1" '@.autostart')" = true ] &&
		[ "$(uw_field "$1" '@.available')" = true ] &&
		[ "$(uci -q get network.wan.proto)" = telstra ] &&
		[ -z "$(uci -q changes network)" ] || return 1
	case "$(uci -q get network.wan.defaultroute)" in ''|1) ;; *) return 1;; esac
	[ -z "$(uci -q get network.wan.ip4table)" ]
}
# Only for the owner of a completed radio trial. Never reload all networks.
uw_resume() {
	local json dev rc
	[ -d /tmp/ultrawrt-radio ] && [ -f /tmp/telstra/OK ] || return 1
	json=$(uw_read) && uw_managed "$json" || return 1
	dev=$(uw_snapshot "$json"); rc=$?
	[ "$rc" = 1 ] && [ "$dev" = "$1" ] || return 1
	[ -z "$(uci -q get network.wan.band_mask)" ] || return 1
	case "$(uci -q get network.wan.band_steer)" in ''|0) ;; *) return 1;; esac
	uw_reg_ok || return 1
	[ "$(timeout -s KILL 6 telstra-cli --nw_radio_state_get 2>/dev/null |
		grep -o 'MIPC_NW_RADIO_STATE_[A-Z]*' | tail -1)" = MIPC_NW_RADIO_STATE_ON ] || return 1
	# Refuse a changed owner or a spontaneous recovery while checking radio.
	json=$(uw_read) && uw_managed "$json" || return 1
	dev=$(uw_snapshot "$json"); rc=$?
	[ "$rc" = 1 ] && [ "$dev" = "$1" ] || return 1
	timeout -s KILL 8 ubus call network.interface down '{"interface":"wan"}' >/dev/null
	# Even on a lost down acknowledgement, request up for the same WAN.
	timeout -s KILL 8 ubus call network.interface up '{"interface":"wan"}' >/dev/null
}
