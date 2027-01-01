patching
=========

Role to update packages on Rocky Linux 9/10 and Ubuntu 24.04/26.04 hosts,
and reboot only when the update actually requires it (e.g. a kernel or
glibc update) and rebooting has been explicitly allowed.

# Requirements
------------

- A Rocky Linux 9/10 or Ubuntu 24.04/26.04 host, reachable with `become: true`.
- The role installs what it needs itself: `dnf-utils` on Rocky Linux and
  `update-notifier-common` on Ubuntu to detect a required reboot, and
  `dnf-automatic` or `unattended-upgrades` for security updates.
- Debian itself is not supported.

### Collections

This role only uses modules built into `ansible-core` (`ansible.builtin.*`),
so no extra collections need to be installed.

# Role Variables
--------------

| Variable | Default | Purpose |
| --- | --- | --- |
| `patching_reboot` | `false` | Reboot the host when its updates require it |
| `patching_reboot_timeout` | `600` | Seconds to wait for the host to come back after a reboot |
| `patching_security` | `false` | Install only security updates, instead of every available update |
| `patching_auto_security` | `false` | Let the host install security updates by itself every day |

## Reboots

The role asks the host whether a reboot is required: `needs-restarting -r` on Rocky
Linux, and `/var/run/reboot-required` on Ubuntu. With the default
`patching_reboot: false` it only reports that. The result is in
`patching_needs_reboot`, so that a playbook can drain a node and reboot it itself.

## Only security updates

With `patching_security: true` a run leaves all other updates alone. The next run
with `false` installs those as well.

- **Rocky Linux:** `dnf` installs the packages that have a security advisory. A
  repository without advisories, as many third-party ones are, gives no updates.
- **Ubuntu:** `unattended-upgrades` installs them. It reads
  `/etc/apt/apt.conf.d/50unattended-upgrades`, which by default allows only the
  security updates of Ubuntu. When you allow more there, this role installs more.

## Automatic security updates

With `patching_auto_security: true` the host installs security updates every day
between 6:00 and 7:00, also when you do not run this role. This is independent of
`patching_security`, which is about the run itself.

- **Rocky Linux:** `dnf-automatic.timer`, with the settings in
  `/etc/dnf/patching-auto-security.conf`. `/etc/dnf/automatic.conf` is not changed.
- **Ubuntu:** `unattended-upgrades`, switched on in
  `/etc/apt/apt.conf.d/52patching-auto-security`.

The role does not make the host reboot after such an update. The next run with
`patching_reboot: true` does that.

With `false` the role removes its own settings. Ubuntu Server often has automatic
security updates switched on already, in `20auto-upgrades`; the role leaves that
file as it is.

An automatic update restarts the services it updates, on all hosts in the same hour.
Packages that are held or locked, such as those of the `postgresql` and
`elasticsearch` roles, are left alone.

# Dependencies
------------

No dependencies

# Inventory
------------

The role needs no group of its own. Set the variables per group or per host where
they differ:

```yaml
# inventory/hosts.yml
all:
  children:
    webservers:
      hosts:
        web-01:
          ansible_host: 10.10.0.21
        web-02:
          ansible_host: 10.10.0.22
      vars:
        patching_auto_security: true
    databases:
      hosts:
        db-01:
          ansible_host: 10.10.0.31
      vars:
        patching_security: true
```

# Example Playbook
----------------

See [examples/patching/patching.yml](../../examples/patching/patching.yml):

```yaml
---
- name: Patch servers
  hosts: all
  serial: 1
  become: true
  vars:
    patching_reboot: true

  tasks:
    - name: Patching
      ansible.builtin.include_role:
        name: redhatguru.general.patching
```

`serial: 1` keeps the hosts from rebooting together, and stops the run at the first
host that fails. It does not wait for a cluster to recover. Patch the nodes of k3s or
Elasticsearch in a play of their own, with a health check in `post_tasks`.

Install only the security updates, once:

```shell
ansible-playbook -i inventory patching.yml -e patching_security=true
```

# Testing
------------

This role has two Molecule scenarios, which run in VirtualBox VMs (via Vagrant) on
Rocky Linux 9, Rocky Linux 10, Ubuntu 24.04 and Ubuntu 26.04:

- `default` installs all updates, and sets up automatic security updates.
- `security` installs only security updates, and removes the automatic ones.

```shell
pip install molecule "molecule-plugins[vagrant]" python-vagrant
ansible-galaxy collection install -r requirements.yml

molecule test
molecule test -s security
```

Requires Vagrant and VirtualBox installed locally.

License
-------

license (BSD, MIT)

Author Information
------------------

for questions, Contact guido-_@live.nl
