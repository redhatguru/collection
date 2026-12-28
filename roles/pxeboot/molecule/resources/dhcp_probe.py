#!/usr/bin/env python3
"""Broadcast a DHCPDISCOVER like a PXE client does and print every offer as JSON.

Usage: dhcp_probe.py INTERFACE ARCHITECTURE
"""
import json
import os
import socket
import struct
import sys
import time

interface, architecture = sys.argv[1], int(sys.argv[2])
transaction = os.urandom(4)
with open(f"/sys/class/net/{interface}/address", encoding="ascii") as address:
    mac = bytes.fromhex(address.read().strip().replace(":", ""))


def option(code, value):
    return bytes([code, len(value)]) + value


packet = struct.pack("!BBBB4sHH", 1, 1, 6, 0, transaction, 0, 0x8000) + bytes(16)
packet += mac.ljust(16, b"\0") + bytes(192) + b"\x63\x82\x53\x63"
packet += option(53, b"\x01") + option(55, bytes([1, 3, 6, 43, 54, 60, 66, 67]))
packet += option(60, b"PXEClient:Arch:%05d:UNDI:003000" % architecture)
packet += option(93, struct.pack("!H", architecture)) + option(94, b"\x01\x03\x00") + option(97, bytes(17)) + b"\xff"

client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
client.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
client.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
client.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, interface.encode())
client.bind(("", 68))
client.sendto(packet, ("255.255.255.255", 67))

offers = {}
end = time.time() + 8
while time.time() < end:
    client.settimeout(max(0.1, end - time.time()))
    try:
        reply, (server, _) = client.recvfrom(4096)
    except socket.timeout:
        break
    if reply[0] != 2 or reply[4:8] != transaction:
        continue
    options, position = {}, 240
    while position < len(reply) and reply[position] != 255:
        if reply[position] == 0:
            position += 1
            continue
        length = reply[position + 1]
        options[reply[position]] = reply[position + 2:position + 2 + length]
        position += 2 + length
    bootfile = options.get(67, reply[108:236]).split(b"\0")[0].decode()
    offers[server] = {
        "address": socket.inet_ntoa(reply[16:20]),
        "next_server": socket.inet_ntoa(reply[20:24]),
        "bootfile": bootfile,
        "routers": [socket.inet_ntoa(options.get(3, b"")[i:i + 4]) for i in range(0, len(options.get(3, b"")), 4)],
        "dns": [socket.inet_ntoa(options.get(6, b"")[i:i + 4]) for i in range(0, len(options.get(6, b"")), 4)],
    }
print(json.dumps(offers))
