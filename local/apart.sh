#!/bin/sh
# Runs a command as USER in a network of its own, whose only way out is a cable that nobody answers on and whose bytes are counted.
#     sudo local/apart.sh USER COMMAND...
# What a program tries to send (a name to look up, a connection to open) leaves a trace in the counter even though it never arrives.
set -eu
user=$1
shift
net=iye-apart
ip netns del "$net" 2>/dev/null || true
mkdir -p "/etc/netns/$net"
echo "nameserver 10.99.0.1" > "/etc/netns/$net/resolv.conf"
ip netns add "$net"
ip netns exec "$net" sysctl -qw net.ipv6.conf.all.disable_ipv6=1 net.ipv6.conf.default.disable_ipv6=1 2>/dev/null || true
ip link add iye-out type veth peer name iye-in
ip link set iye-in netns "$net"
ip link set iye-out up
ip -n "$net" link set lo up
ip -n "$net" addr add 10.99.0.2/24 dev iye-in
ip -n "$net" link set iye-in up
ip -n "$net" route add default via 10.99.0.1
# A fixed neighbour, so that packets are really sent and not only asked for.
ip -n "$net" neigh replace 10.99.0.1 lladdr 02:00:00:00:00:01 dev iye-in nud permanent
code=0
if [ "$user" = root ]; then ip netns exec "$net" "$@" || code=$?; else ip netns exec "$net" sudo --preserve-env=PLAYWRIGHT_BROWSERS_PATH -u "$user" "$@" || code=$?; fi
ip netns del "$net"
rm -rf "/etc/netns/$net"
exit "$code"
