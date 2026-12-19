# SPDX-License-Identifier: GPL-2.0-only
"""Review a proposed guest configuration offline. Never run UCI or accept a PSK."""
import argparse
from ipaddress import ip_network

PRIVATE = tuple(map(ip_network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
NON_PUBLIC = {
    'ipv4': (*map(str, PRIVATE), '100.64.0.0/10', '169.254.0.0/16', '127.0.0.0/8',
             '224.0.0.0/4', '240.0.0.0/4', '0.0.0.0/8'),
    'ipv6': ('fc00::/7', 'fe80::/10', 'ff00::/8'),
}
ICMP6 = ('router-solicitation', 'neighbour-solicitation', 'neighbour-advertisement',
         'destination-unreachable', 'packet-too-big', 'time-exceeded',
         'bad-header', 'unknown-header-type')


def plan(radio, guest, occupied, routed_v6=None):
    """Use one BSS and no shared bridge. Reject ambiguous address inputs."""
    if radio not in ('radio0', 'radio1'):
        raise ValueError('unsupported radio')
    v4 = ip_network(guest)
    if v4.version != 4 or v4.prefixlen != 24 or not any(v4.subnet_of(n) for n in PRIVATE):
        raise ValueError('guest must be a private IPv4 /24')
    addresses = {'ipv4': v4}
    if routed_v6 is not None:
        if '%' in routed_v6:
            raise ValueError('scoped addresses are not allowed in UCI')
        v6 = ip_network(routed_v6)
        if v6.version != 6 or v6.prefixlen != 64 or not v6.subnet_of(ip_network('2000::/3')):
            raise ValueError('expected a separate routed IPv6 /64')
        addresses['ipv6'] = v6
    if len(occupied) > 16 or any('%' in item for item in occupied):
        raise ValueError('invalid occupied networks')
    used = [ip_network(item) for item in occupied]
    for net in addresses.values():
        peers = [n for n in used if n.version == net.version]
        if not peers or any(n.overlaps(net) for n in peers):
            raise ValueError('missing occupied subnet or address collision')

    iface = dict(proto='static', auto='0', ipaddr=str(v4.network_address + 1), netmask='255.255.255.0')
    dhcp = dict(interface='guest', start='100', limit='100', leasetime='2h',
                ra='disabled', dhcpv6='disabled', ndp='disabled')
    firewall = [
        ('zone', 'uw_guest', dict(name='guest', network=('guest',), input='REJECT',
                                 output='ACCEPT', forward='REJECT', auto_helper='0')),
        ('rule', 'uw_guest_lan', dict(src='guest', dest='lan', proto='all', target='REJECT')),
        ('rule', 'uw_guest_dhcp', dict(src='guest', family='ipv4', proto='udp',
                                      src_port='68', dest_port='67', target='ACCEPT')),
    ]
    if 'ipv6' in addresses:
        iface['ip6addr'] = str(v6.network_address + 1) + '/64'
        dhcp.update(ra='server', ra_slaac='1', dhcpv6='server')
        firewall.extend([
            ('rule', 'uw_guest_dhcp6', dict(src='guest', family='ipv6', proto='udp',
                                           src_port='546', dest_port='547', target='ACCEPT')),
            ('rule', 'uw_guest_icmp6', dict(src='guest', family='ipv6', proto='icmp',
                                           icmp_type=ICMP6, limit='1000/sec', target='ACCEPT')),
        ])
    for family, net in addresses.items():
        # No broad forwarding. Restrict source and family even if a guest sets
        # a manual address. A router attached to WAN Ethernet may have a LAN too.
        excluded = tuple(str(peer) for peer in used if peer.version == net.version and
                         not any(peer.subnet_of(ip_network(n)) for n in NON_PUBLIC[family]))
        firewall.extend([
            ('rule', 'uw_guest_dns_' + family, dict(src='guest', family=family,
                   proto=('tcp', 'udp'), dest_port='53', target='ACCEPT')),
            ('rule', 'uw_guest_private_' + family, dict(src='guest', dest='wan', family=family,
                   proto='all', dest_ip=NON_PUBLIC[family] + excluded, target='REJECT')),
            ('rule', 'uw_guest_wan_' + family, dict(src='guest', dest='wan', family=family,
                   proto='all', src_ip=str(net), target='ACCEPT')),
        ])
    return dict(network=[('interface', 'guest', iface)], dhcp=[('dhcp', 'guest', dhcp)],
                wireless=[('wifi-iface', 'uw_guest', dict(device=radio, mode='ap', network='guest',
                    encryption='sae', ieee80211w='2', isolate='1', disabled='1'))],
                firewall=firewall)


def render(sections):
    lines = ['# UltraWRT offline proposal only. Incomplete and disabled. No credentials.']
    for kind, name, options in sections:
        lines.append(f"\nconfig {kind} '{name}'")
        for key, value in options.items():
            if isinstance(value, tuple):
                lines.extend(f"\tlist {key} '{part}'" for part in value)
            else:
                lines.append(f"\toption {key} '{value}'")
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--radio', choices=('radio0', 'radio1'), required=True)
    parser.add_argument('--guest', required=True, help='Unused private IPv4 /24')
    parser.add_argument('--occupied', required=True, action='append', help='Existing subnet, repeat as needed')
    parser.add_argument('--routed-v6', help='Additional independently routed /64 only')
    parser.add_argument('--show', choices=('wireless', 'network', 'dhcp', 'firewall'), required=True)
    args = parser.parse_args()
    try:
        print(render(plan(args.radio, args.guest, args.occupied, args.routed_v6)[args.show]))
    except ValueError:
        parser.error('Invalid subnet, missing occupied range or address conflict')
