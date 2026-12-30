pxeboot
=======

Sets up a PXE server that starts computers from the network, with one menu for legacy BIOS and UEFI clients. You choose
with variables what the menu offers: Ubuntu, Rocky Linux, AlmaLinux, Kali Linux, Parrot Security, Memtest86+, Hiren's
BootCD PE, SystemRescue, Ultimate Boot CD, Clonezilla, Rescuezilla, Redo Rescue, GParted Live, Proxmox VE, Super GRUB2
Disk, Rescatux, CAINE, Kaspersky Rescue Disk, Dr.Web LiveDisk, ophcrack, chntpw and ShredOS. It also starts your own
copy of Elcomsoft System Recovery and Acronis True Image. The role works with the DHCP server you already have, or runs
one itself. It ends with a report that tells what is installed and which options your DHCP server needs.

Everything optional is off by default. A run without variables sets up the bootloaders and an empty menu.

- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Choose the boot images](#choose-the-boot-images)
- [Group the menu in categories](#group-the-menu-in-categories)
- [Add your own menu entries](#add-your-own-menu-entries)
- [Change the look of the menu](#change-the-look-of-the-menu)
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
2. It shows the menu. UEFI clients load iPXE (`snponly.efi`), which shows the menu in `autoexec.ipxe`. BIOS clients load
   PXELINUX (`pxelinux.0`), which shows the same menu from `pxelinux.cfg/default`.
3. iPXE starts the image that the user picks, with the commands in `autoexec.ipxe`. PXELINUX first loads iPXE
   (`ipxe.lkrn`) for this. The image comes over HTTP, which is much faster than TFTP.

There are two menus because iPXE for BIOS has no colors or pictures. The role generates both from the same variables.

The DHCP server needs only one bootfile per firmware type. The usual rule that recognizes iPXE by its user class is not
needed.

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
| Ubuntu Live 26.04 | 6.6 GB | 10 GB, because the ISO file is kept in memory |
| Ubuntu Live 24.04 | 6.4 GB | 10 GB, for the same reason |
| Rocky Linux and AlmaLinux 9 | 1.6 GB each | 4 GB |
| Rocky Linux and AlmaLinux 10 | 0.9 GB each | 4 GB, and an x86-64-v3 processor, see [Rocky Linux and AlmaLinux](#rocky-linux-and-almalinux) |
| Kali Linux | 0.1 GB | 2 GB |
| Parrot Security Live | 7.8 GB | 12 GB, because the whole filesystem is kept in memory |
| CAINE | 5.1 GB | 8 GB, because the ISO file is kept in memory |
| SystemRescue | 1.5 GB | 4 GB |
| Clonezilla Live | 0.5 GB | 2 GB |
| Rescuezilla | 1.7 GB | 4 GB |
| Redo Rescue | 1.0 GB | 2 GB |
| GParted Live | 0.7 GB | 2 GB |
| Proxmox VE | 1.8 GB | 8 GB, because the ISO file is kept in memory. BIOS clients can do with 6 GB. |
| Ultimate Boot CD | 0.8 GB | 1 GB |
| Super GRUB2 Disk | 25 MB | 1 GB |
| Rescatux | 0.7 GB | 2 GB |
| Kaspersky Rescue Disk | 1.1 GB | 4 GB, because the ISO file is kept in memory |
| Dr.Web LiveDisk | 0.9 GB | 4 GB, because the ISO file is kept in memory |
| ophcrack | 0.7 GB | 2 GB, because the tables are kept in memory |
| chntpw | 36 MB | 512 MB |
| ShredOS | 0.4 GB | 2 GB |
| Your own images | the size of the ISO file | Elcomsoft System Recovery was tested with 4 GB and Acronis True Image with 2 GB |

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

Playbook, `pxeboot.yml`. It enables four of the images, and another device in the network is the DHCP server:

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
2. Troubleshooting                  2. Hiren's BootCD PE 2.0.3
                                    3. Ultimate Boot CD 5.3.9
L. Boot from the local disk
S. iPXE shell                       B. Back
```

The number or letter in front of an entry starts it. On BIOS clients, press Enter as well to open a submenu.

The menu starts the local disk after 30 seconds, so that a computer that boots from the network by accident still starts.

More examples are in [examples/pxeboot](../../examples/pxeboot).

Choose the boot images
----------------------

| Variable | Image | BIOS | UEFI | How it starts |
| --- | --- | --- | --- | --- |
| `pxeboot_memtest` | [Memtest86+](https://www.memtest.org/) | yes | yes | The same file is a Linux kernel and an EFI program |
| `pxeboot_hirens` | [Hiren's BootCD PE](https://www.hirensbootcd.org/) | yes | yes | [wimboot](https://ipxe.org/wimboot) loads `boot.wim` |
| `pxeboot_ubuntu` | [Ubuntu](https://ubuntu.com/) desktop | yes | yes | Kernel and initrd, which download the ISO file into memory |
| `pxeboot_ubuntu2404` | Ubuntu 24.04 desktop | yes | yes | The same as `pxeboot_ubuntu`, so you can offer both |
| `pxeboot_rocky10`, `pxeboot_rocky9` | [Rocky Linux](https://rockylinux.org/) installer | yes | yes | Kernel, initrd and installer from this server, packages from the internet |
| `pxeboot_almalinux10`, `pxeboot_almalinux9` | [AlmaLinux](https://almalinux.org/) installer | yes | yes | The same as Rocky Linux |
| `pxeboot_kali` | [Kali Linux](https://www.kali.org/) installer | yes | yes | Kernel and initrd from this server, the rest from the internet |
| `pxeboot_parrot` | [Parrot Security](https://parrotsec.org/) live desktop | yes | yes | Kernel and initrd, which load the filesystem into memory |
| `pxeboot_systemrescue` | [SystemRescue](https://www.system-rescue.org/) | yes | yes | The same as Parrot Security |
| `pxeboot_clonezilla` | [Clonezilla](https://clonezilla.org/) live | yes | yes | The same as Parrot Security |
| `pxeboot_rescuezilla` | [Rescuezilla](https://rescuezilla.com/) | yes | yes | Kernel and initrd, which download the ISO file into memory |
| `pxeboot_redorescue` | [Redo Rescue](https://redorescue.com/) | yes | yes | Kernel and initrd, which load the filesystem over HTTP |
| `pxeboot_gparted` | [GParted Live](https://gparted.org/livecd.php) | yes | yes | Kernel and initrd, which load the filesystem over HTTP |
| `pxeboot_proxmox` | [Proxmox VE](https://www.proxmox.com/en/products/proxmox-virtual-environment/overview) installer | yes | yes | Kernel and initrd, with the ISO file added to the initrd |
| `pxeboot_ultimatebootcd` | [Ultimate Boot CD](https://www.ultimatebootcd.com/) | yes | no | iPXE offers the ISO file as a network CD-ROM drive |
| `pxeboot_supergrub` | [Super GRUB2 Disk](https://www.supergrubdisk.org/) | yes | yes | The same as Ultimate Boot CD |
| `pxeboot_rescatux` | [Rescatux](https://www.supergrubdisk.org/rescatux/) | yes | yes | Kernel and initrd, which load the filesystem over HTTP |
| `pxeboot_kaspersky` | [Kaspersky Rescue Disk](https://www.kaspersky.com/downloads/free-rescue-disk) | yes | yes | Kernel and initrd, which download the ISO file into memory. Downloaded without a checksum, see [Kaspersky Rescue Disk](#kaspersky-rescue-disk). |
| `pxeboot_drweb` | [Dr.Web LiveDisk](https://free.drweb.com/aid_admin/) | yes | yes | Kernel and initrd, with the ISO file added to the initrd. See [Dr.Web LiveDisk](#drweb-livedisk). |
| `pxeboot_ophcrack` | [ophcrack](https://ophcrack.sourceforge.io/) | yes | no | Kernel and initrd, which load the tables into memory |
| `pxeboot_chntpw` | [chntpw](https://pogostick.net/~pnh/ntpasswd/) | yes | no | The same as Ultimate Boot CD |
| `pxeboot_shredos` | [ShredOS](https://github.com/PartialVolume/shredos.x86_64) with nwipe | yes | yes | One kernel that holds everything |
| `pxeboot_elcomsoft` | [Elcomsoft System Recovery](https://www.elcomsoft.com/esr.html) | yes | yes | [Your own ISO file](#images-of-your-own), with wimboot |
| `pxeboot_acronis` | [Acronis True Image](https://www.acronis.com/) | yes | yes | Your own ISO file. Kernel and initrd, which hold everything. |

Set a variable to `true` to add an image, and to `false` to remove it from the menu. Removing an image from the menu does
not delete its files, see [Operation](#operation).

**Another version:** change the version and the checksum together. For example:

```yaml
pxeboot_parrot: true
pxeboot_parrot_version: "<release>"
pxeboot_parrot_checksum: "sha256:<checksum of the ISO file>"
```

**A build of your own under the same version:** change the URL and the checksum. The new file then replaces the old one.
When the run stops because a client is reading the old medium, unmount that medium yourself with `umount`, and run the role
again.

**A mirror of your own:** set the URL. The checksum still decides whether the file is accepted.

```yaml
pxeboot_hirens_url: "http://mirror.example.com/iso/HBCD_PE_x64_v2.0.3.iso"
```

### Rocky Linux and AlmaLinux

These entries start the graphical installer, and erase nothing until you confirm it there. The installer comes from this
server. The packages come from `pxeboot_<image>_repository`, by default on the internet, so the clients need access to it.

**Processor:** Rocky Linux 10 and AlmaLinux 10 need a processor of level x86-64-v3, which for Intel means Haswell (2013) or
later. The same goes for the processor type of a virtual machine, such as `host` on Proxmox VE. AlmaLinux 10 also has a
build for older processors of level x86-64-v2, Rocky Linux 10 does not:

```yaml
pxeboot_almalinux10: true
pxeboot_almalinux10_url: "https://repo.almalinux.org/almalinux/10.3/BaseOS/x86_64_v2/os/images"
pxeboot_almalinux10_checksums:
  vmlinuz: "sha256:69dde428cb1ca356aa171c7f87a4f574f26885aefc9ad841f921aa27a2cc1fcf"
  initrd: "sha256:2aae091aa23e8d754d599a6975fec1e4ea67e711b3b1122b3ed458f89d9e517c"
  install: "sha256:9489ba3c49858ef759e38537b8f2d2ed511f181f300ac10470d3056b557fbcb4"
pxeboot_almalinux10_repository: "https://repo.almalinux.org/almalinux/10/BaseOS/x86_64_v2/os/"
```

**Newer releases:** both projects remove a minor release from their mirrors after the next one. A server that already has the
files keeps working. For a new server, set the version and the checksums of the current release, or a URL of an archive.

**Unattended installation:** pass the location of a kickstart file. This does erase the disk of every client that starts it:

```yaml
pxeboot_rocky9_kernel_args: "inst.ks=http://192.0.2.10/images/rocky9.ks"
```

### Kali Linux and Parrot Security

Kali Linux publishes its live ISO file only as a torrent, so the role offers the network installer. That installer only
works with the packages of the same moment, and Kali Linux changes all the time. It therefore has no version: every run of
the role gets the current one, and checks it against the list of checksums at the same location. Run the role again when the
installer says that it finds no kernel modules.

Parrot Security starts as a live desktop. The client first loads the whole filesystem into memory, which takes a while.

### Proxmox VE

This entry starts the graphical installer, and erases nothing until you confirm it there. Everything it installs is in the
ISO file on this server, so the clients need no internet access. For the installer in text mode, add its kernel argument:

```yaml
pxeboot_proxmox: true
pxeboot_proxmox_kernel_args: proxtui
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

### Images of your own

These programs are commercial, so the role has no download for them. Point it to your own ISO file on the Ansible
controller, the computer that you run the playbook on. The version is free text for the menu:

```yaml
pxeboot_elcomsoft: true
pxeboot_elcomsoft_version: "7.2.628"
pxeboot_elcomsoft_file: /Users/me/iso/elcomsoft-system-recovery.iso

pxeboot_acronis: true
pxeboot_acronis_version: "2024"
pxeboot_acronis_file: /Users/me/iso/acronis-true-image.iso
```

Or on the command line: `-e pxeboot_acronis_file=/Users/me/iso/acronis-true-image.iso`. The role copies the file to the server,
and copies it again when it changes. The home directory of the SSH user on the server needs room for it during the copy.

The other way is a download, with a checksum. A location that starts with `file://` is a file that is already on the server:

```yaml
pxeboot_acronis: true
pxeboot_acronis_version: "2024"
pxeboot_acronis_url: "http://mirror.example.com/iso/acronis-true-image.iso"
pxeboot_acronis_checksum: "sha256:<checksum of the ISO file>"
```

| Image | Where the file comes from |
| --- | --- |
| `pxeboot_elcomsoft` | The program makes an ISO file with your licence. |
| `pxeboot_acronis` | The Rescue Media Builder of the program. Choose the medium based on Linux, not the one based on Windows PE or WinRE. It has the file `bootwiz.cfg`, which tells the role what to start. |

- The Windows PE media have to hold `sources/boot.wim`, `boot/bcd` and `boot/boot.sdi`, as the media of Microsoft do.
- After a network boot of Windows PE there is no medium, so everything next to `boot.wim` is missing. Elcomsoft System
  Recovery keeps its licence there, in `license.key`: it starts, and then says that the program is not registered. Use a USB
  drive for it, or ask Elcomsoft for a way to use your licence over the network.
- Most Windows PE media have the filesystem UDF. When the server blocks the kernel module `udf`, see
  [Hiren's BootCD PE](#hirens-bootcd-pe).

### Kaspersky Rescue Disk

The role downloads the ISO file from Kaspersky. Kaspersky replaces that file often, to add the latest signatures, and
publishes no checksum for it. This is therefore the only image that the role downloads without a check of its checksum: it
relies on HTTPS alone. Set `pxeboot_kaspersky_checksum` to the checksum of a file that you trust to have that check, or
`pxeboot_kaspersky_file` to use a copy on the Ansible controller.

A later run keeps the file that is there. For a newer one, remove `images/kaspersky/26/kaspersky.iso` under
`pxeboot_http_root`, and run the role again. The client can also update the signatures itself when it has internet access.

### Dr.Web LiveDisk

Dr.Web replaces the ISO file every day, to add the latest signatures, and publishes the MD5 checksum of the current file next
to it. The role checks the file against that checksum. A later run therefore downloads the file again (0.9 GB) when there is
a newer one. To stay with the file that you have, set `pxeboot_drweb_checksum` to its checksum.

### Password removal and disk erasure

ophcrack and chntpw change or reveal passwords of Windows accounts, and ShredOS erases disks. Everybody who can start a
computer from this server can use them, so only enable them in a network where that is acceptable. ShredOS erases nothing
until you select a disk and confirm it. Do not add the kernel argument `nwipe_options="--autonuke"`: it erases every
disk of each client that starts the entry, without a question.

ophcrack and chntpw are from 2013 and 2014. They have no drivers for recent hardware, such as NVMe disks in ophcrack. ophcrack
loads its tables with the network card `eth0`, and has drivers for few cards. It cracks passwords of local accounts, not of
Microsoft accounts, and does not know the encryption of the password database since Windows 10 version 1607.

### Licences

The role downloads every image from the project itself or, for Ultimate Boot CD, from a mirror that the project lists. For
[images of your own](#images-of-your-own) you provide the file, and need a licence that allows this use.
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
  starts the image after the same time again. Other submenus wait for a choice. BIOS clients start the image right after
  `pxeboot_menu_timeout`, without opening the submenu.

Add your own menu entries
-------------------------

With `pxeboot_custom: true` the menu also has the submenu Custom, below the categories. You fill it yourself, in one file on
the server:

| What | Where |
| --- | --- |
| Menu entries | `custom.ipxe` in the TFTP root, by default `/var/lib/tftpboot/custom.ipxe` |
| Kernels, initrds and ISO files | the directory `images/custom` in the HTTP root |

The role creates the file once, with examples in comments, and never changes it afterwards. An entry is a line in the menu and
a block with the same name:

```text
item --key 1 debian 1. Debian installer
```

```text
:debian
imgfree
kernel ${custom_url}/debian/linux initrd=initrd.gz || goto failed
initrd --name initrd.gz ${custom_url}/debian/initrd.gz || goto failed
boot || goto failed
```

- Clients load the file every time, so a change works without a run of the role.
- `${custom_url}` is the address of `images/custom`, and `${custom_title}` the title of the submenu. The role sets both.
- A mistake in the file only breaks the submenu Custom, not the rest of the menu.
- The submenu looks like the others. For BIOS clients the service `pxeboot-custom-menu` copies your entries to the menu of
  PXELINUX within a few seconds after a change. If an entry is missing there, look at
  `journalctl -u pxeboot-custom-menu`.
- The names of entries consist of letters, digits, `_`, `.` and `-`.
- Copy files with `cp` and not `mv` on RHEL, so they get the SELinux type of the directory.
- To start again with the examples, remove `custom.ipxe` and run the role.
- `pxeboot_custom: false` takes the submenu out of the menu and leaves your files where they are.

Change the look of the menu
---------------------------

The menu has a header with the title, and the entries in a panel below it. You can change the title, the colors and the
picture, for example to add a logo:

```yaml
pxeboot_menu_title: Example Company
pxeboot_menu_background: "{{ playbook_dir }}/files/menu.png"
pxeboot_menu_color_accent: "#f09632"
pxeboot_menu_color_selection: "#a8501c"
```

- The picture is a PNG file of 1024 by 768 pixels on the Ansible controller. Keep the header above row 112 and the panel
  between rows 160 and 680 and columns 112 and 912, because the text is at fixed places.
  [files/menu.png](files/menu.png) is an example.
- Without a picture (`pxeboot_menu_background: ""`) the menu has one background color. UEFI clients show it in a box on a
  black screen.
- Write colors as `"#RRGGBB"`, with the quotes: YAML takes the rest for a comment without them.
- A UEFI client that cannot show the picture gets a black menu with plain colors.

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

With SELinux, the role sets the type of another `pxeboot_tftp_root`. Files that were already in that directory keep their old
type, and the services may not read them. Run the role with `--tags prerequisites`, then `restorecon -R` on the directory, and
then the whole role.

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
| `pxeboot_menu_default` | `local` | `local`, or the name of an enabled image: `memtest`, `hirens`, `ubuntu`, `ubuntu2404`, `rocky10`, `rocky9`, `almalinux10`, `almalinux9`, `kali`, `parrot`, `caine`, `systemrescue`, `clonezilla`, `rescuezilla`, `redorescue`, `gparted`, `proxmox`, `ultimatebootcd`, `supergrub`, `rescatux`, `kaspersky`, `drweb`, `ophcrack`, `chntpw`, `elcomsoft`, `acronis` or `shredos`. UEFI clients use `local` instead of an image that only supports BIOS. |
| `pxeboot_custom` | `false` | Offer the submenu Custom, with [your own menu entries](#add-your-own-menu-entries) |
| `pxeboot_menu_background` | `menu.png` | PNG file behind the menu, on the Ansible controller. The default comes with the role; empty shows only colors. |
| `pxeboot_menu_color_text` | `"#e6ebf2"` | Text |
| `pxeboot_menu_color_accent` | `"#2dbeaa"` | Shortcut keys and countdown, only for BIOS clients |
| `pxeboot_menu_color_selection` | `"#1f6f78"` | Behind the selected entry |
| `pxeboot_menu_color_background` | `"#181f29"` | Behind the menu when there is no picture |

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
| `pxeboot_hirens_version` | `"2.0.3"` | Release |
| `pxeboot_hirens_url` | hirensbootcd.org | Location of the ISO file |
| `pxeboot_hirens_checksum` | of 2.0.3 | Checksum of the ISO file |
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
| `pxeboot_ubuntu2404` | `false` | Offer Ubuntu 24.04 Live |
| `pxeboot_ubuntu2404_category` | `Operating Systems` | Submenu, or empty for the main menu |
| `pxeboot_ubuntu2404_version` | `"24.04.5.1"` | Release |
| `pxeboot_ubuntu2404_url` | releases.ubuntu.com | Location of the desktop ISO file |
| `pxeboot_ubuntu2404_checksum` | of 24.04.5.1 | Checksum of the ISO file |
| `pxeboot_ubuntu2404_kernel_args` | `""` | Extra kernel arguments |
| `pxeboot_rocky10` | `false` | Offer the Rocky Linux 10 installer |
| `pxeboot_rocky10_category` | `Operating Systems` | Submenu, or empty for the main menu |
| `pxeboot_rocky10_version` | `"10.3"` | Release of the installer |
| `pxeboot_rocky10_url` | download.rockylinux.org | Location of the `images` directory of the installer |
| `pxeboot_rocky10_checksums` | of 10.3 | Checksums of `pxeboot/vmlinuz` (`vmlinuz`), `pxeboot/initrd.img` (`initrd`) and `install.img` (`install`) |
| `pxeboot_rocky10_repository` | download.rockylinux.org, latest Rocky Linux 10 | BaseOS repository that the client installs from |
| `pxeboot_rocky10_kernel_args` | `""` | Extra kernel arguments, for example `inst.ks=` for a kickstart file |
| `pxeboot_rocky9` | `false` | Offer the Rocky Linux 9 installer |
| `pxeboot_rocky9_category` | `Operating Systems` | Submenu, or empty for the main menu |
| `pxeboot_rocky9_version` | `"9.9"` | Release of the installer |
| `pxeboot_rocky9_url` | download.rockylinux.org | Location of the `images` directory of the installer |
| `pxeboot_rocky9_checksums` | of 9.9 | Checksums of `pxeboot/vmlinuz` (`vmlinuz`), `pxeboot/initrd.img` (`initrd`) and `install.img` (`install`) |
| `pxeboot_rocky9_repository` | download.rockylinux.org, latest Rocky Linux 9 | BaseOS repository that the client installs from |
| `pxeboot_rocky9_kernel_args` | `""` | Extra kernel arguments, for example `inst.ks=` for a kickstart file |
| `pxeboot_almalinux10` | `false` | Offer the AlmaLinux 10 installer |
| `pxeboot_almalinux10_category` | `Operating Systems` | Submenu, or empty for the main menu |
| `pxeboot_almalinux10_version` | `"10.3"` | Release of the installer |
| `pxeboot_almalinux10_url` | repo.almalinux.org | Location of the `images` directory of the installer |
| `pxeboot_almalinux10_checksums` | of 10.3 | Checksums of `pxeboot/vmlinuz` (`vmlinuz`), `pxeboot/initrd.img` (`initrd`) and `install.img` (`install`) |
| `pxeboot_almalinux10_repository` | repo.almalinux.org, latest AlmaLinux 10 | BaseOS repository that the client installs from |
| `pxeboot_almalinux10_kernel_args` | `""` | Extra kernel arguments, for example `inst.ks=` for a kickstart file |
| `pxeboot_almalinux9` | `false` | Offer the AlmaLinux 9 installer |
| `pxeboot_almalinux9_category` | `Operating Systems` | Submenu, or empty for the main menu |
| `pxeboot_almalinux9_version` | `"9.9"` | Release of the installer |
| `pxeboot_almalinux9_url` | repo.almalinux.org | Location of the `images` directory of the installer |
| `pxeboot_almalinux9_checksums` | of 9.9 | Checksums of `pxeboot/vmlinuz` (`vmlinuz`), `pxeboot/initrd.img` (`initrd`) and `install.img` (`install`) |
| `pxeboot_almalinux9_repository` | repo.almalinux.org, latest AlmaLinux 9 | BaseOS repository that the client installs from |
| `pxeboot_almalinux9_kernel_args` | `""` | Extra kernel arguments, for example `inst.ks=` for a kickstart file |
| `pxeboot_kali` | `false` | Offer the Kali Linux installer |
| `pxeboot_kali_category` | `Cybersecurity` | Submenu, or empty for the main menu |
| `pxeboot_kali_url` | http.kali.org, current installer | Location of the `images` directory of the installer, with its `SHA256SUMS` |
| `pxeboot_kali_kernel_args` | `""` | Extra kernel arguments, for example for a preseed file |
| `pxeboot_parrot` | `false` | Offer Parrot Security Live |
| `pxeboot_parrot_category` | `Cybersecurity` | Submenu, or empty for the main menu |
| `pxeboot_parrot_version` | `"7.5"` | Release |
| `pxeboot_parrot_url` | deb.parrot.sh | Location of the ISO file |
| `pxeboot_parrot_checksum` | of 7.5 | Checksum of the ISO file |
| `pxeboot_parrot_kernel_args` | `""` | Extra kernel arguments |
| `pxeboot_caine` | `false` | Offer CAINE |
| `pxeboot_caine_category` | `Cybersecurity` | Submenu, or empty for the main menu |
| `pxeboot_caine_version` | `"15"` | Release |
| `pxeboot_caine_url` | mirror.parrot.sh | Location of the ISO file |
| `pxeboot_caine_checksum` | of 15 | Checksum of the ISO file |
| `pxeboot_caine_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |
| `pxeboot_systemrescue` | `false` | Offer SystemRescue |
| `pxeboot_systemrescue_category` | `Troubleshooting` | Submenu, or empty for the main menu |
| `pxeboot_systemrescue_version` | `"13.04"` | Release |
| `pxeboot_systemrescue_url` | fastly-cdn.system-rescue.org | Location of the ISO file |
| `pxeboot_systemrescue_checksum` | of 13.04 | Checksum of the ISO file |
| `pxeboot_systemrescue_kernel_args` | `""` | Extra kernel arguments, for example `setkmap=nl` |
| `pxeboot_clonezilla` | `false` | Offer Clonezilla Live |
| `pxeboot_clonezilla_category` | `Disk Utilities` | Submenu, or empty for the main menu |
| `pxeboot_clonezilla_version` | `"3.3.5-12"` | Release |
| `pxeboot_clonezilla_url` | downloads.sourceforge.net | Location of the ISO file |
| `pxeboot_clonezilla_checksum` | of 3.3.5-12 | Checksum of the ISO file |
| `pxeboot_clonezilla_kernel_args` | `""` | Extra kernel arguments, for example `locales=en_US.UTF-8 keyboard-layouts=us` |
| `pxeboot_rescuezilla` | `false` | Offer Rescuezilla |
| `pxeboot_rescuezilla_category` | `Disk Utilities` | Submenu, or empty for the main menu |
| `pxeboot_rescuezilla_version` | `"2.6.2"` | Release |
| `pxeboot_rescuezilla_url` | release page on GitHub | Location of the ISO file |
| `pxeboot_rescuezilla_checksum` | of 2.6.2 | Checksum of the ISO file |
| `pxeboot_rescuezilla_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |
| `pxeboot_redorescue` | `false` | Offer Redo Rescue |
| `pxeboot_redorescue_category` | `Disk Utilities` | Submenu, or empty for the main menu |
| `pxeboot_redorescue_version` | `"5.0.0"` | Release |
| `pxeboot_redorescue_url` | downloads.sourceforge.net | Location of the ISO file |
| `pxeboot_redorescue_checksum` | of 5.0.0 | Checksum of the ISO file |
| `pxeboot_redorescue_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |
| `pxeboot_gparted` | `false` | Offer GParted Live |
| `pxeboot_gparted_category` | `Disk Utilities` | Submenu, or empty for the main menu |
| `pxeboot_gparted_version` | `"1.8.1-6"` | Release |
| `pxeboot_gparted_url` | downloads.sourceforge.net | Location of the ISO file |
| `pxeboot_gparted_checksum` | of 1.8.1-6 | Checksum of the ISO file |
| `pxeboot_gparted_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |
| `pxeboot_proxmox` | `false` | Offer the Proxmox VE installer |
| `pxeboot_proxmox_category` | `Hypervisor` | Submenu, or empty for the main menu |
| `pxeboot_proxmox_version` | `"9.3-1"` | Release |
| `pxeboot_proxmox_url` | enterprise.proxmox.com | Location of the ISO file |
| `pxeboot_proxmox_checksum` | of 9.3-1 | Checksum of the ISO file |
| `pxeboot_proxmox_kernel_args` | `""` | Extra kernel arguments, for example `proxtui` for the installer in text mode |
| `pxeboot_ultimatebootcd` | `false` | Offer Ultimate Boot CD |
| `pxeboot_ultimatebootcd_category` | `Troubleshooting` | Submenu, or empty for the main menu |
| `pxeboot_ultimatebootcd_version` | `"5.3.9"` | Release |
| `pxeboot_ultimatebootcd_url` | mirror.koddos.net | Location of the ISO file, a mirror listed by the project |
| `pxeboot_ultimatebootcd_checksum` | of 5.3.9 | Checksum of the ISO file |
| `pxeboot_supergrub` | `false` | Offer Super GRUB2 Disk |
| `pxeboot_supergrub_category` | `Troubleshooting` | Submenu, or empty for the main menu |
| `pxeboot_supergrub_version` | `"2.06s4"` | Release |
| `pxeboot_supergrub_url` | downloads.sourceforge.net | Location of the ISO file |
| `pxeboot_supergrub_checksum` | of 2.06s4 | Checksum of the ISO file |
| `pxeboot_rescatux` | `false` | Offer Rescatux |
| `pxeboot_rescatux_category` | `Troubleshooting` | Submenu, or empty for the main menu |
| `pxeboot_rescatux_version` | `"0.74"` | Release |
| `pxeboot_rescatux_url` | downloads.sourceforge.net | Location of the ISO file |
| `pxeboot_rescatux_checksum` | of 0.74 | Checksum of the ISO file |
| `pxeboot_rescatux_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |
| `pxeboot_kaspersky` | `false` | Offer Kaspersky Rescue Disk |
| `pxeboot_kaspersky_category` | `Antivirus` | Submenu, or empty for the main menu |
| `pxeboot_kaspersky_version` | `"26"` | Release |
| `pxeboot_kaspersky_file` | `""` | ISO file on the Ansible controller. The role copies it to the server instead of downloading it. |
| `pxeboot_kaspersky_url` | rescuedisk.s.kaspersky-labs.com | Location of the ISO file |
| `pxeboot_kaspersky_checksum` | `""` | Checksum of the ISO file, or empty to download it without that check |
| `pxeboot_kaspersky_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset xforcevesa` |
| `pxeboot_drweb` | `false` | Offer Dr.Web LiveDisk |
| `pxeboot_drweb_category` | `Antivirus` | Submenu, or empty for the main menu |
| `pxeboot_drweb_version` | `"900"` | Release |
| `pxeboot_drweb_url` | download.geo.drweb.com | Location of the ISO file |
| `pxeboot_drweb_checksum` | `md5:` and the URL of the checksum | Checksum of the ISO file, or the location of the checksum |
| `pxeboot_drweb_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |
| `pxeboot_ophcrack` | `false` | Offer ophcrack |
| `pxeboot_ophcrack_category` | `Password Removal` | Submenu, or empty for the main menu |
| `pxeboot_ophcrack_version` | `"3.6.0"` | Release |
| `pxeboot_ophcrack_url` | downloads.sourceforge.net | Location of the ISO file |
| `pxeboot_ophcrack_checksum` | of 3.6.0 | Checksum of the ISO file |
| `pxeboot_ophcrack_kernel_args` | `"lang=en_US kmap=us"` | Extra kernel arguments, here for the language and the keyboard |
| `pxeboot_chntpw` | `false` | Offer chntpw |
| `pxeboot_chntpw_category` | `Password Removal` | Submenu, or empty for the main menu |
| `pxeboot_chntpw_version` | `"140201"` | Release |
| `pxeboot_chntpw_url` | pogostick.net | Location of the zip file |
| `pxeboot_chntpw_checksum` | of 140201 | Checksum of the zip file |
| `pxeboot_elcomsoft` | `false` | Offer Elcomsoft System Recovery |
| `pxeboot_elcomsoft_category` | `Password Removal` | Submenu, or empty for the main menu |
| `pxeboot_elcomsoft_version` | `""` | Release. Required with `pxeboot_elcomsoft`. |
| `pxeboot_elcomsoft_file` | `""` | ISO file on the Ansible controller. The role copies it to the server instead of downloading it. |
| `pxeboot_elcomsoft_url` | `""` | Location of the ISO file. Required without `pxeboot_elcomsoft_file`. |
| `pxeboot_elcomsoft_checksum` | `""` | Checksum of the ISO file. Required without `pxeboot_elcomsoft_file`. |
| `pxeboot_acronis` | `false` | Offer Acronis True Image |
| `pxeboot_acronis_category` | `Backup` | Submenu, or empty for the main menu |
| `pxeboot_acronis_version` | `""` | Release. Required with `pxeboot_acronis`. |
| `pxeboot_acronis_file` | `""` | ISO file on the Ansible controller. The role copies it to the server instead of downloading it. |
| `pxeboot_acronis_url` | `""` | Location of the ISO file. Required without `pxeboot_acronis_file`. |
| `pxeboot_acronis_checksum` | `""` | Checksum of the ISO file. Required without `pxeboot_acronis_file`. |
| `pxeboot_acronis_kernel_args` | `""` | Extra kernel arguments |
| `pxeboot_shredos` | `false` | Offer ShredOS |
| `pxeboot_shredos_category` | `Disk Utilities` | Submenu, or empty for the main menu |
| `pxeboot_shredos_version` | `"0.43.1"` | Release |
| `pxeboot_shredos_url` | release page on GitHub | Location of the ISO file. The name also holds a build number and a date, so change it with the version. |
| `pxeboot_shredos_checksum` | of 0.43.1 | Checksum of the ISO file |
| `pxeboot_shredos_kernel_args` | `""` | Extra kernel arguments, for example `nomodeset` |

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
PXE Boot                  : enabled and installed
DHCP server               : disabled
Proxy-DHCP                : disabled
Memtest86+ 9.10           : enabled and installed
Hiren's BootCD PE 2.0.3   : disabled
Ubuntu Live 26.04.1       : disabled
...
Ultimate Boot CD 5.3.9    : enabled and installed (BIOS only)

Boot menu
---------
Troubleshooting
  - Memtest86+ 9.10
  - Ultimate Boot CD 5.3.9
Default           : local, after 30 seconds
```

Operation
---------

**Run a part of the role** with tags: `prerequisites`, `pxe`, `dhcp`, `boots`, `menu`, `firewall`, `verify`, `report`, and the
name of an image without `pxeboot_`, such as `memtest` or `rocky9`.
Tags only reach the role when the playbook uses `ansible.builtin.import_role` or `roles:`. With `include_role`, as in the
examples, Ansible skips the whole role.

**Dry run:** `--check` works. On a server where dnsmasq is not installed yet it stops after the packages. It skips the tasks
that need a file or a package that only a real run provides. A dry run can still take long when an image is new: for sites that
redirect, such as that of Hiren's BootCD PE, Ansible downloads the whole file and throws it away.

**Verification:** before the report, the role checks that every bootfile exists and that the web server offers every file
of the enabled images. Downloads are checked against their checksum, except that of
Kaspersky Rescue Disk when you give none.

**Free the space of a disabled image or an old version:** the files are in `images/<image>/<version>` under
`pxeboot_http_root`. Releases of the same system share a directory, so Rocky Linux 9 is in `images/rocky/9.9`. Kali Linux is
in `images/kali`, without a version. When there is a directory `media`, that is a mounted medium.
Unmount it first, and remove its line from `/etc/fstab`:

```shell
umount /var/lib/tftpboot/images/hirens/2.0.3/media
rm -r /var/lib/tftpboot/images/hirens/2.0.3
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
- The role generates the menu in `pxelinux.cfg/default`, and overwrites entries that you added there.
- The old files in `images/operating-systems` and `images/troubleshooting` stay on the server. You can delete them.

What has been tested
--------------------

Molecule runs the role on Ubuntu 24.04, Ubuntu 26.04, Rocky Linux 9 and Rocky Linux 10. It covers the three DHCP modes,
BIOS only and UEFI only, another TFTP root, a separate HTTP root and port, a replaced medium, a second run without changes, and
the files and DHCP answers that a client receives after a restart of the server. The scenario `images` installs every image
with a public download on Ubuntu 24.04 and Rocky Linux 9. The scenario `rescue` does that for the images from Kaspersky Rescue
Disk on, with a small ISO file instead of those without a public download.

Molecule does not start the images. That was done by hand, with VirtualBox and QEMU clients that booted from the network,
and with the memory in the table under [Requirements](#requirements). The UEFI result of Ubuntu Live 26.04.1 is from
version 3.0.0 of the collection, which had another menu:

| | BIOS | UEFI |
| --- | --- | --- |
| Menu, with and without a picture | works | works, with `snponly.efi` |
| Memtest86+ 9.10 | works | works |
| Hiren's BootCD PE 2.0.3 | desktop, with the programs of the share | desktop, with the programs of the share |
| Ubuntu Live 26.04.1 | desktop | desktop |
| Ubuntu Live 24.04.5.1 | desktop | desktop |
| Rocky Linux 9.9 | complete installation with a kickstart file | complete installation with a kickstart file |
| Rocky Linux 10.3 | first page of the installer | first page of the installer |
| AlmaLinux 9.9 | first page of the installer | first page of the installer |
| AlmaLinux 10.3 | complete installation with a kickstart file | complete installation with a kickstart file |
| AlmaLinux 10.3 for x86-64-v2 | complete installation with a kickstart file | not tested |
| Kali Linux | first page of the installer | installer, until the user accounts |
| Parrot Security Live 7.5 | desktop | desktop |
| CAINE 15 | desktop | loads the ISO file and starts the system, the desktop was not awaited |
| SystemRescue 13.04 | command line | command line |
| Clonezilla Live 3.3.5-12 | first page | first page |
| Rescuezilla 2.6.2 | desktop and the program | desktop and the program |
| Redo Rescue 5.0.0 | program | desktop |
| GParted Live 1.8.1-6 | program | question about the keyboard |
| Proxmox VE 9.3-1 | first page of the installer | first page of the installer |
| Ultimate Boot CD 5.3.9 | menu and FreeDOS | not supported |
| Super GRUB2 Disk 2.06s4 | menu | menu |
| Rescatux 0.74 | desktop | desktop |
| Kaspersky Rescue Disk 26 | desktop | desktop |
| Dr.Web LiveDisk 900 | desktop and the program | desktop |
| ophcrack 3.6.0 | desktop, and the program finds the tables | not supported |
| chntpw 140201 | first question of the program | not supported |
| ShredOS 0.43.1 | list of disks | list of disks |
| Elcomsoft System Recovery 7.2.628 | program starts, without its licence | program starts, without its licence |
| Acronis True Image 2024 and build 42980, medium based on Linux | program | program |
| Boot from the local disk | works | works |
| Internal DHCP, proxy-DHCP | works | works |
| ISC DHCP 4.4 and Kea 2.4 with the examples from the report | works | works |

Not tested, so check these yourself before you depend on them:

- Physical computers and their network cards
- Removing a password, scanning for malware, erasing a disk, and restoring a backup with the new images
- The commands for Windows DHCP
- Hiren's BootCD PE reaching the share after a UEFI boot. The virtual network card of that test had no Windows driver.
- Ultimate Boot CD's Linux programs, such as Parted Magic. They look for the CD themselves and may not find it.
- Other versions of the images than the defaults
- Backing up or restoring a disk with Clonezilla or Rescuezilla
- RHEL and AlmaLinux as the server. Only Rocky Linux was used.

Known limitations
-----------------

- Secure Boot has to be off. The iPXE files that the role installs are not signed. iPXE also publishes signed files with a
  shim, but the role does not use them, and whether the images start that way has not been tested.
- Ultimate Boot CD, ophcrack and chntpw need BIOS, or UEFI firmware with a compatibility mode (CSM).
- ESET SysRescue Live is not in the list. ESET ended it in September 2023, and offers no download or new signatures.
- BIOS clients with a virtio network card, the default for Linux guests on Proxmox VE, load Memtest86+ and Hiren's
  BootCD PE but do not start them: the virtual machine restarts or hangs. The combination of virtio and iPXE 2.0.0 causes
  this. Use the model Intel E1000E instead.
  Memtest86+ was tested with both models in QEMU. Windows PE has no virtio driver either, so Hiren's BootCD PE would not
  reach its share.
- Hiren's BootCD PE cannot be served by release 10 of the RHEL family.
- Ubuntu keeps the whole ISO file in memory, so it needs a client with much memory. The role lets that file take up to 80%
  of the memory, with a kernel option that Linux has since version 6.18. Older Ubuntu releases ignore the option, and need
  more than twice the size of the ISO file. Proxmox VE uses the same option.
- CAINE waits about two minutes for the network while it starts. The desktop appears after that.
- Parrot Security, CAINE, SystemRescue, Clonezilla, Rescuezilla, Redo Rescue, GParted Live, Rescatux, Dr.Web LiveDisk and
  the ISO file of Proxmox VE are kept in memory as well.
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
  boots/                        one file per image, or per group of images
  share.yml                     SMB share for Hiren's BootCD PE
  menu.yml, custom.yml          the menu, and the submenu with your own entries
  verify.yml, report.yml
templates/
  autoexec.ipxe.j2              the menu for UEFI clients, and the commands that start an image
  pxelinux.cfg.j2               the menu for BIOS clients
  custom.ipxe.j2                the start of the file with your own menu entries
  custom-menu.*.j2              script and service that copy your own entries to the menu for BIOS clients
  boots/                        menu entry per image
  report.txt.j2                 the report
```

To add an image: add it to `pxeboot_images` in `vars/main.yml`, to the tags in `tasks/main.yml` and to the choices in
`meta/argument_specs.yml`, and add `tasks/boots/<id>.yml` and `templates/boots/<id>.ipxe.j2`. An image that starts like
another one, such as a new release of AlmaLinux, needs no files of its own: set `recipe` to the name of the existing ones.
The menu, the verification and the report then include it.

License
-------

GPL-2.0-or-later

Author Information
------------------

redhatguru
