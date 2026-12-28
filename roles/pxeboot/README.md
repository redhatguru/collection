pxeboot
=======

Sets up a PXE server that starts computers from the network, with one menu for legacy BIOS and UEFI clients. You choose
with variables what the menu offers: Memtest86+, Hiren's BootCD PE, Ubuntu Live and Ultimate Boot CD. The role works with
the DHCP server you already have, or runs one itself. It ends with a report that tells what is installed and which options
your DHCP server needs.

Everything optional is off by default. A run without variables sets up the bootloaders and an empty menu.

- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Choose the boot images](#choose-the-boot-images)
- [Group the menu in categories](#group-the-menu-in-categories)
- [Choose the DHCP mode](#choose-the-dhcp-mode)
- [Configure an external DHCP server](#configure-an-external-dhcp-server)
- [BIOS and UEFI](#bios-and-uefi)
- [Variables](#variables)
- [Report](#report)
- [Operation](#operation)
- [Upgrade from version 2 of the collection](#upgrade-from-version-2-of-the-collection)
- [What has been tested](#what-has-been-tested)
- [Known limitations](#known-limitations)
- [Role structure](#role-structure)

How it works
------------

1. The client asks for an address. DHCP also gives it the server and the bootfile for its firmware.
2. It loads iPXE over TFTP. UEFI clients load `snponly.efi`. BIOS clients load `pxelinux.0`, which does nothing but start
   iPXE (`ipxe.lkrn`).
3. iPXE loads the menu, `autoexec.ipxe`, from the same TFTP server.
4. The image that the user picks is loaded over HTTP, which is much faster than TFTP.

Because the menu always comes from `autoexec.ipxe`, the DHCP server needs only one bootfile per firmware type. The usual
rule that recognizes iPXE by its user class is not needed.

Requirements
------------

| | |
| --- | --- |
| Server | x86_64 with Ubuntu 24.04 or 26.04, or release 9 or 10 of RHEL, Rocky Linux or AlmaLinux |
| Ansible | 2.15 or later |
| Collections | `ansible.posix` and `community.general`, see [requirements.yml](requirements.yml) |
| Internet access | GitHub for iPXE, and the sites of the enabled images. Every location is a variable, so a mirror works too. |
| Network | The clients are in the same network as the server, or a DHCP relay is in between |

| Image | Disk space on the server | Memory of the client |
| --- | --- | --- |
| Memtest86+ | 1 MB | any |
| Hiren's BootCD PE | 6.1 GB | 6 GB, the project advises at least 4 GB for its USB version |
| Ubuntu Live | 6.6 GB | 10 GB, because the ISO file is kept in memory |
| Ultimate Boot CD | 0.8 GB | 1 GB |

The role replaces `/etc/dnsmasq.conf` and `/etc/nginx/nginx.conf`. Do not use it on a host where dnsmasq or nginx has
another task. In `/etc/samba/smb.conf` it only manages a block of its own.

Quick start
-----------

Install the collections:

```shell
ansible-galaxy collection install -r requirements.yml
```

Inventory, `inventory.yml`:

```yaml
pxe_server:
  hosts:
    pxe-server-01:
      ansible_host: 192.0.2.10
```

Playbook, `pxeboot.yml`. All images are enabled, and another device in the network is the DHCP server:

```yaml
- name: Deploy a PXE boot server
  hosts: pxe_server
  tasks:
    - name: Set up the PXE boot server
      ansible.builtin.include_role:
        name: redhatguru.general.pxeboot
      vars:
        pxeboot_dhcp: false

        pxeboot_memtest: true
        pxeboot_hirens: true
        pxeboot_ubuntu: true
        pxeboot_ultimatebootcd: true
```

Run it, and set the options from the report on your DHCP server:

```shell
ansible-playbook -i inventory.yml pxeboot.yml
```

A client then shows the menu on the left, and a submenu per category. UEFI clients do not see Ultimate Boot CD.

```text
PXE Boot Menu                       PXE Boot Menu - Troubleshooting

1. Operating Systems                1. Memtest86+ 9.10
2. Troubleshooting                  2. Hiren's BootCD PE 2.0.2
                                    3. Ultimate Boot CD 5.3.9
L. Boot from the local disk
S. iPXE shell                       B. Back
```

The menu starts the local disk after 30 seconds, so that a computer that boots from the network by accident still starts.

More examples are in [examples/pxeboot](../../examples/pxeboot).

Choose the boot images
----------------------

| Variable | Image | BIOS | UEFI | How it starts |
| --- | --- | --- | --- | --- |
| `pxeboot_memtest` | [Memtest86+](https://www.memtest.org/) | yes | yes | The same file is a Linux kernel and an EFI program |
| `pxeboot_hirens` | [Hiren's BootCD PE](https://www.hirensbootcd.org/) | yes | yes | [wimboot](https://ipxe.org/wimboot) loads `boot.wim` |
| `pxeboot_ubuntu` | [Ubuntu](https://ubuntu.com/) desktop | yes | yes | Kernel and initrd, which download the ISO file into memory |
| `pxeboot_ultimatebootcd` | [Ultimate Boot CD](https://www.ultimatebootcd.com/) | yes | no | iPXE offers the ISO file as a network CD-ROM drive |

Set a variable to `true` to add an image, and to `false` to remove it from the menu. Removing an image from the menu does
not delete its files, see [Operation](#operation).

**Another version:** change the version and the checksum together. For Ubuntu 24.04:

```yaml
pxeboot_ubuntu: true
pxeboot_ubuntu_version: "24.04.4"
pxeboot_ubuntu_checksum: "sha256:3a4c9877b483ab46d7c3fbe165a0db275e1ae3cfe56a5657e5a47c2f99a99d1e"
```

**A mirror of your own:** set the URL. The checksum still decides whether the file is accepted.

```yaml
pxeboot_hirens_url: "http://mirror.example.com/iso/HBCD_PE_x64_v2.0.2.iso"
```

### Hiren's BootCD PE

Most programs of Hiren's BootCD PE are not in `boot.wim` but on the medium. After a network boot there is no medium. The
role therefore shares the content of the ISO file over SMB, read-only and without a password, and adds a small script to
`boot.wim` that connects drive `Y:` to it. Hiren's BootCD PE recognizes that drive as its medium. The client needs a
network card that Windows has a driver for.

The server needs wimlib for this. It is a package in Debian and Ubuntu, and comes from EPEL on release 9 of RHEL. EPEL has
no wimlib for release 10, so the role refuses `pxeboot_hirens` there.

The server also needs the kernel module `udf`, the filesystem of the ISO file. Hardening guides such as the CIS benchmarks
often block it. The role then stops before it changes anything, and leaves your hardening alone. To allow the module,
remove the line `install udf /bin/true`, `install udf /bin/false` or `blacklist udf` from the files in `/etc/modprobe.d`,
and from whatever put it there. Otherwise the line comes back, and the medium is not mounted after a restart.

### Licences

The role downloads every image from the project itself or, for Ultimate Boot CD, from a mirror that the project lists.
It distributes nothing. Your PXE server does distribute the images to its clients, so check whether your use is allowed:

- Hiren's BootCD PE is based on Windows PE, which is meant for deployment and recovery and not as a general operating
  system. Some of its programs are free for personal use only. See its [FAQ](https://www.hirensbootcd.org/faq/).
- Ultimate Boot CD bundles programs with licences of their own.
- Memtest86+, iPXE and wimboot are available under the GPL.

Group the menu in categories
----------------------------

Every image has a category next to its other settings. Images with the same category share a submenu:

```yaml
pxeboot_ubuntu: true
pxeboot_ubuntu_category: Operating Systems

pxeboot_memtest: true
pxeboot_memtest_category: Memory tests

pxeboot_hirens: true
pxeboot_hirens_category: Rescue tools
```

- The names are free. A new name makes a new submenu, and the submenus are in alphabetical order.
- Only enabled images count, so a submenu is never empty.
- An image with an empty category (`""`) is in the main menu, below the submenus.
- When `pxeboot_menu_default` is an image in a submenu, the client opens that submenu after `pxeboot_menu_timeout`, and
  starts the image after the same time again. Other submenus wait for a choice.

Choose the DHCP mode
--------------------

| Mode | Settings | Who hands out addresses | Who hands out boot options |
| --- | --- | --- | --- |
| External (default) | none | your DHCP server | your DHCP server, with the options from the report |
| Proxy | `pxeboot_dhcp_proxy_enabled: true` | your DHCP server | this server |
| Internal | `pxeboot_dhcp: true` | this server | this server |

Use **external** when you can set DHCP options per firmware type. Use **proxy** when you cannot, for example with a simple
router: nothing changes on the router. Use **internal** only in a network without another DHCP server. Two DHCP servers in
one network give clients wrong addresses.

Internal:

```yaml
pxeboot_interface: eth1
pxeboot_dhcp: true
pxeboot_dhcp_range_start: 192.0.2.100
pxeboot_dhcp_range_end: 192.0.2.199
pxeboot_dhcp_router: 192.0.2.1
pxeboot_dhcp_dns_servers:
  - 192.0.2.1
```

Proxy:

```yaml
pxeboot_dhcp_proxy_enabled: true
```

Configure an external DHCP server
---------------------------------

The examples use `192.0.2.10` as the PXE server. The report has the same examples with your own values.

| Option | Value | Meaning |
| --- | --- | --- |
| next-server (`siaddr`) | `192.0.2.10` | The TFTP server. Most firmware uses this field. |
| 66 | `192.0.2.10` | TFTP Server Name. Set it as well, because some firmware uses this instead. |
| 67 | `pxelinux.0` or `snponly.efi` | Bootfile Name for BIOS or UEFI |
| 60 | not set | Only needed (`PXEClient`) when the DHCP server and a PXE service such as WDS share one machine |
| 93 | sent by the client | Firmware type: `0` is BIOS, `7` and `9` are 64-bit UEFI |

### ISC DHCP

```text
option client-architecture code 93 = unsigned integer 16;

subnet 192.0.2.0 netmask 255.255.255.0 {
  range 192.0.2.100 192.0.2.199;
  next-server 192.0.2.10;
  option tftp-server-name "192.0.2.10";
  if option client-architecture = 00:07 or option client-architecture = 00:09 {
    filename "snponly.efi";
  } else {
    filename "pxelinux.0";
  }
}
```

### Kea DHCP

Inside `Dhcp4`:

```json
"client-classes": [
  {
    "name": "pxe-bios",
    "test": "option[93].hex == 0x0000",
    "next-server": "192.0.2.10",
    "boot-file-name": "pxelinux.0"
  },
  {
    "name": "pxe-uefi",
    "test": "option[93].hex == 0x0007 or option[93].hex == 0x0009",
    "next-server": "192.0.2.10",
    "boot-file-name": "snponly.efi"
  }
]
```

### Windows DHCP

Policies select the bootfile by vendor class. For BIOS, and the same for UEFI with `00007` and `00009`:

```powershell
$scope = "192.0.2.0"
Add-DhcpServerv4Class -Name "PXE BIOS" -Type Vendor -Data "PXEClient:Arch:00000"
Add-DhcpServerv4Policy -ScopeId $scope -Name "PXE BIOS" -Condition OR -VendorClass EQ,"PXE BIOS*"
Set-DhcpServerv4OptionValue -ScopeId $scope -PolicyName "PXE BIOS" -OptionId 66 -Value "192.0.2.10"
Set-DhcpServerv4OptionValue -ScopeId $scope -PolicyName "PXE BIOS" -OptionId 67 -Value "pxelinux.0"
```

BIOS and UEFI
-------------

A BIOS client cannot start a UEFI bootfile, and the other way around. That is why the DHCP server has to look at option 93.
A DHCP server that can send only one bootfile serves only one firmware type. Use the proxy mode in that case.

| | BIOS | UEFI (64-bit) |
| --- | --- | --- |
| Bootfile | `pxelinux.0` | `snponly.efi`, or `ipxe.efi` with `pxeboot_uefi_bootfile` |
| Network driver | from iPXE | from the firmware with `snponly.efi`, from iPXE with `ipxe.efi` |
| Secure Boot | does not exist | has to be off |
| Switch off with | `pxeboot_bios_enabled: false` | `pxeboot_uefi_enabled: false` |

Try `ipxe.efi` when a UEFI client loads `snponly.efi` but then finds no network.

Variables
---------

### Network and directories

| Variable | Default | Description |
| --- | --- | --- |
| `pxeboot_interface` | interface of the default route | Interface that faces the clients |
| `pxeboot_server_ip` | address of `pxeboot_interface` | Address of this server for the clients |
| `pxeboot_tftp_root` | `/var/lib/tftpboot` | Directory served over TFTP |
| `pxeboot_http_enabled` | `true` | Serve the images over HTTP. Only Memtest86+ works without. |
| `pxeboot_http_port` | `80` | Port of the HTTP server |
| `pxeboot_http_root` | `pxeboot_tftp_root` | Directory served over HTTP. The images are in `images/`. |
| `pxeboot_download_dir` | `/var/cache/pxeboot` | Keeps the archives of iPXE and Memtest86+ |
| `pxeboot_firewall_enabled` | `true` | Open the ports in ufw or firewalld |

### Bootloader and menu

| Variable | Default | Description |
| --- | --- | --- |
| `pxeboot_bios_enabled` | `true` | Support BIOS clients |
| `pxeboot_uefi_enabled` | `true` | Support 64-bit UEFI clients |
| `pxeboot_uefi_bootfile` | `snponly.efi` | `snponly.efi` or `ipxe.efi` |
| `pxeboot_ipxe_version` | `"2.0.0"` | iPXE release |
| `pxeboot_ipxe_url` | release page on GitHub | Location of `ipxe.iso` and `ipxeboot.tar.gz` |
| `pxeboot_ipxe_archive_checksum` | of 2.0.0 | Checksum of `ipxeboot.tar.gz` |
| `pxeboot_ipxe_iso_checksum` | of 2.0.0 | Checksum of `ipxe.iso` |
| `pxeboot_menu_title` | `PXE Boot Menu` | Title of the menu |
| `pxeboot_menu_timeout` | `30` | Seconds before the default starts. `0` waits for a choice. |
| `pxeboot_menu_default` | `local` | `local`, `memtest`, `hirens`, `ubuntu` or `ultimatebootcd`. UEFI clients use `local` instead of `ultimatebootcd`. |

### DHCP

| Variable | Default | Description |
| --- | --- | --- |
| `pxeboot_dhcp` | `false` | Run a DHCP server on this host |
| `pxeboot_dhcp_range_start` | `""` | First address to hand out. Required with `pxeboot_dhcp`. |
| `pxeboot_dhcp_range_end` | `""` | Last address to hand out. Required with `pxeboot_dhcp`. |
| `pxeboot_dhcp_netmask` | netmask of `pxeboot_interface` | Netmask of the range |
| `pxeboot_dhcp_lease_time` | `12h` | Lease time |
| `pxeboot_dhcp_router` | `""` | Default gateway. Empty hands out none. |
| `pxeboot_dhcp_dns_servers` | `[]` | DNS servers |
| `pxeboot_dhcp_domain` | `""` | Domain name |
| `pxeboot_dhcp_proxy_enabled` | `false` | Add boot options to the answers of another DHCP server |
| `pxeboot_dhcp_proxy_address` | network of `pxeboot_interface` | Subnet of the clients for proxy-DHCP |

### Boot images

| Variable | Default | Description |
| --- | --- | --- |
| `pxeboot_memtest` | `false` | Offer Memtest86+ |
| `pxeboot_memtest_category` | `Troubleshooting` | Submenu, or empty for the main menu |
| `pxeboot_memtest_version` | `"9.10"` | Release |
| `pxeboot_memtest_url` | memtest.org | Location of the zip file |
| `pxeboot_memtest_checksum` | of 9.10 | Checksum of the zip file |
| `pxeboot_hirens` | `false` | Offer Hiren's BootCD PE |
| `pxeboot_hirens_category` | `Troubleshooting` | Submenu, or empty for the main menu |
| `pxeboot_hirens_version` | `"2.0.2"` | Release |
| `pxeboot_hirens_url` | hirensbootcd.org | Location of the ISO file |
| `pxeboot_hirens_checksum` | of 2.0.2 | Checksum of the ISO file |
| `pxeboot_epel_enabled` | `true` | Install `epel-release` on RHEL for wimlib, only with `pxeboot_hirens`. Set it to `false` when you manage EPEL yourself, which is needed on RHEL itself because its repositories have no `epel-release`. |
| `pxeboot_wimboot_version` | `"2.9.0"` | wimboot release |
| `pxeboot_wimboot_url` | release page on GitHub | Location of wimboot |
| `pxeboot_wimboot_checksum` | of 2.9.0 | Checksum of wimboot |
| `pxeboot_ubuntu` | `false` | Offer Ubuntu Live |
| `pxeboot_ubuntu_category` | `Operating Systems` | Submenu, or empty for the main menu |
| `pxeboot_ubuntu_version` | `"26.04.1"` | Release |
| `pxeboot_ubuntu_url` | releases.ubuntu.com | Location of the desktop ISO file |
| `pxeboot_ubuntu_checksum` | of 26.04.1 | Checksum of the ISO file |
| `pxeboot_ubuntu_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |
| `pxeboot_ultimatebootcd` | `false` | Offer Ultimate Boot CD |
| `pxeboot_ultimatebootcd_category` | `Troubleshooting` | Submenu, or empty for the main menu |
| `pxeboot_ultimatebootcd_version` | `"5.3.9"` | Release |
| `pxeboot_ultimatebootcd_url` | mirror.koddos.net | Location of the ISO file, a mirror listed by the project |
| `pxeboot_ultimatebootcd_checksum` | of 5.3.9 | Checksum of the ISO file |

Report
------

The last task of the role prints a report. Nothing is written to the server. The report lists the general configuration, the
state of every component, and with an external DHCP server the options and examples for ISC DHCP, Kea and Windows with your
own values. To see it again, run the role with `--tags report`.
An excerpt:

```text
General
-------
Distribution      : Ubuntu 24.04
Server address    : 192.0.2.10 (eth0)
TFTP root         : /var/lib/tftpboot
HTTP root         : /var/lib/tftpboot (port 80)
Bootloader        : iPXE 2.0.0, started by PXELINUX on BIOS
Firmware          : Legacy BIOS, UEFI x86-64 (Secure Boot off)
DHCP              : external - set the options below on the DHCP server of the network

Components
----------
PXE Boot              : enabled and installed
DHCP server           : disabled
Proxy-DHCP            : disabled
Memtest86+            : enabled and installed, version 9.10
Hiren's BootCD PE     : disabled
Ubuntu Live           : disabled
Ultimate Boot CD      : enabled and installed, version 5.3.9 (BIOS only)

Boot menu
---------
Troubleshooting
  - Memtest86+
  - Ultimate Boot CD
Default           : local, after 30 seconds
```

Operation
---------

**Run a part of the role** with tags: `prerequisites`, `pxe`, `dhcp`, `boots`, `memtest`, `hirens`, `ubuntu`,
`ultimatebootcd`, `menu`, `firewall`, `verify` and `report`.
Tags only reach the role when the playbook uses `ansible.builtin.import_role` or `roles:`. With `include_role`, as in the
examples, Ansible skips the whole role.

**Dry run:** `--check` works. On a server where dnsmasq is not installed yet it stops after the packages.

**Verification:** before the report, the role checks that every bootfile exists and that the web server offers every file
of the enabled images. Downloads are checked against their checksum.

**Free the space of a disabled image or an old version:** the files are in `images/<image>/<version>` under
`pxeboot_http_root`. Unmount the medium of Hiren's BootCD PE first, and remove its line from `/etc/fstab`:

```shell
umount /var/lib/tftpboot/images/hirens/2.0.2/media
rm -r /var/lib/tftpboot/images/hirens/2.0.2
```

**Ports:** 69/udp (TFTP), `pxeboot_http_port`/tcp, 67/udp with the internal or proxy mode, 4011/udp with the proxy mode, and
445/tcp with Hiren's BootCD PE. The role does not close ports that are no longer needed.

| Problem | Look at |
| --- | --- |
| The client gets no bootfile | `journalctl -u dnsmasq`, and options 66 and 67 on the DHCP server |
| `PXE-E23`, or the bootfile loads but does not start | The bootfile is for the other firmware type |
| UEFI refuses the bootfile | Secure Boot is on |
| iPXE says that no DHCP server answered | Try the other `pxeboot_uefi_bootfile`. The network port may also need time (spanning tree). |
| `unknown filesystem type 'udf'`, or the role stops because of `udf` | `grep -rw udf /etc/modprobe.d`, see [Hiren's BootCD PE](#hirens-bootcd-pe) |
| A virtual machine restarts or hangs right after an image is loaded | The model of its network card, see [Known limitations](#known-limitations) |
| Hiren's BootCD PE misses programs | `X:\pxeboot.log` on the client, and the network driver |

Upgrade from version 2 of the collection
-----------------------------------------

Version 3 changes defaults and files:

- Memtest86+ is off by default. Set `pxeboot_memtest: true` to keep it.
- Proxy-DHCP is off by default. Set `pxeboot_dhcp_proxy_enabled: true` to keep it.
- UEFI clients now get a menu. With an external DHCP server, change the UEFI bootfile from
  `images/troubleshooting/memtest/memtest.efi` to `snponly.efi`. The bootfile for BIOS stays `pxelinux.0`.
- `pxelinux.cfg/default` no longer holds a menu. The role overwrites entries that you added there.
- The old files in `images/operating-systems` and `images/troubleshooting` stay on the server. You can delete them.

What has been tested
--------------------

Molecule runs the role on Ubuntu 24.04, Ubuntu 26.04, Rocky Linux 9 and Rocky Linux 10. It covers the three DHCP modes,
BIOS only and UEFI only, a separate HTTP root and port, a second run without changes, and the files and DHCP answers that
a client receives. A second scenario installs every image on Ubuntu 24.04 and Rocky Linux 9.

Molecule does not start the images. That was done by hand, with VirtualBox clients that booted from the network:

| | BIOS | UEFI |
| --- | --- | --- |
| Menu | works | works, with `snponly.efi` and `ipxe.efi` |
| Memtest86+ 9.10 | works | works |
| Hiren's BootCD PE 2.0.2 | desktop, and a program from the share | desktop |
| Ubuntu Live 26.04.1 | desktop | desktop |
| Ultimate Boot CD 5.3.9 | menu and FreeDOS | not supported |
| Boot from the local disk | works | works |
| Internal DHCP, proxy-DHCP | works | works |
| ISC DHCP 4.4 and Kea 2.4 with the examples from the report | works | works |

Not tested, so check these yourself before you depend on them:

- Physical computers and their network cards
- The commands for Windows DHCP
- Hiren's BootCD PE reaching the share after a UEFI boot. The virtual network card of that test had no Windows driver.
- Ultimate Boot CD's Linux programs, such as Parted Magic. They look for the CD themselves and may not find it.
- Other versions of the images than the defaults, including the Ubuntu 24.04 example
- RHEL and AlmaLinux. Only Rocky Linux was used.

Known limitations
-----------------

- Secure Boot has to be off. The iPXE files that the role installs are not signed. iPXE also publishes signed files with a
  shim, but the role does not use them, and whether the images start that way has not been tested.
- Ultimate Boot CD needs BIOS, or UEFI firmware with a compatibility mode (CSM).
- BIOS clients with a virtio network card, the default for Linux guests on Proxmox VE, load Memtest86+ and Hiren's
  BootCD PE but do not start them: the virtual machine restarts or hangs. The combination of virtio and iPXE 2.0.0 causes
  this. Use the model Intel E1000E instead.
  Memtest86+ was tested with both models in QEMU. Windows PE has no virtio driver either, so Hiren's BootCD PE would not
  reach its share.
- Hiren's BootCD PE cannot be served by release 10 of the RHEL family.
- Ubuntu keeps the whole ISO file in memory, so it needs a client with much memory. The role lets that file take up to 80%
  of the memory, with a kernel option that Linux has since version 6.18. Older Ubuntu releases ignore the option, and need
  more than twice the size of the ISO file.
- 32-bit UEFI and ARM clients are not supported.
- TFTP, HTTP and the SMB share have no password. Everybody in the network can read the images. Use a separate network when
  that matters.
- The role does not remove files, packages or firewall rules of components that you disable later.
- Only IPv4 is supported.

Role structure
--------------

```text
defaults/main.yml               every variable
vars/                           list of images, file names per OS family
tasks/
  main.yml                      the order of the parts
  validate.yml                  checks of the variables
  prerequisites.yml             packages and firewall per OS family, directories
  pxe.yml                       bootloader.yml and http.yml
  dhcp.yml                      internal, proxy or external mode
  tftp.yml                      dnsmasq
  boots/                        one file per image
  share.yml                     SMB share for Hiren's BootCD PE
  menu.yml, verify.yml, report.yml
templates/
  autoexec.ipxe.j2              the menu
  boots/                        menu entry per image
  report.txt.j2                 the report
```

To add an image: add it to `pxeboot_images` in `vars/main.yml` and to the choices in `meta/argument_specs.yml`, and add `tasks/boots/<id>.yml` and
`templates/boots/<id>.ipxe.j2`. The menu, the verification and the report then include it.

License
-------

GPL-2.0-or-later

Author Information
------------------

redhatguru
