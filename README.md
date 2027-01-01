# Ansible Collection - redhatguru.general

General purpose Ansible roles and modules maintained by redhatguru.

## Requirements

- ansible-core >= 2.15
- The following collections (installed automatically as dependencies, or via `requirements.yml`):
  - `community.general` >= 8.0.0
  - `community.crypto` >= 2.0.0
  - `community.postgresql` >= 3.0.0
  - `ansible.posix` >= 1.5.0
  - `kubernetes.core` >= 3.0.0

## Installation

```bash
ansible-galaxy collection install redhatguru.general
```

Or, from source:

```bash
ansible-galaxy collection build
ansible-galaxy collection install redhatguru-general-*.tar.gz
```

Either way, also install the collection's own dependencies:

```bash
ansible-galaxy collection install -r requirements.yml
```

This file takes them from GitHub, at fixed release tags, so it needs `git` and works when Ansible Galaxy does not. Install it
first when you install from source: `ansible-galaxy` then finds the dependencies in place.

## Roles

| Role | Description | Supported platforms |
| --- | --- | --- |
| [`postgresql`](roles/postgresql) | Install PostgreSQL at a pinned release and hold it there, configure the server from variables, and create databases with their users and extensions. | Rocky Linux 9/10, Ubuntu 24.04/26.04 |
| [`patching`](roles/patching) | Update all packages, or only security updates, via `dnf`/`apt`, and optionally let hosts install security updates by themselves. Reboots only when a reboot is actually required and explicitly allowed (`patching_reboot: true`). | Rocky Linux 9/10, Ubuntu 24.04/26.04 |
| [`k3s`](roles/k3s) | Install, configure and harden a K3s cluster — single node, single control plane with workers, or an HA embedded-etcd control plane, all derived from the inventory. Includes OS preparation, a node-role aware firewall that stays enabled, CIS-style hardening, MetalLB, Traefik (HA), cert-manager, etcd snapshots, post-install validation and a rolling upgrade. | RHEL/Rocky/AlmaLinux 9+, Ubuntu 22.04+, Debian 12+ (x86_64, ARM64) |
| [`k3s_app`](roles/k3s_app) | Deploy applications onto an existing cluster from a declarative definition — namespace, workload, Service, Ingress, ConfigMaps, Secrets, PVCs and NetworkPolicies — plus raw manifests and Helm releases. Restricted Pod Security Standards and a default-deny NetworkPolicy by default. | Any host with a kubeconfig for the cluster |
| [`gitlab`](roles/gitlab) | Install and configure a single-node GitLab (Omnibus) on Ubuntu, with the whole of `gitlab.rb` rendered from variables. Checks the host against GitLab's hardware requirements before installing anything, schedules both halves of a restorable backup (data and secrets), verifies the instance after every run, and provides a guarded upgrade path that backs up first, refuses an unsupported version jump and proves the new release is the one serving requests. | Ubuntu 22.04/24.04/26.04 (x86_64, ARM64) |
| [`gitlab_runner`](roles/gitlab_runner) | Install GitLab Runner and the Docker engine, configure the docker executor from variables, and register the runner to an instance, group or project — creating it through GitLab's API to obtain its authentication token, since registration tokens no longer exist. Installs the certificate of a GitLab no public CA signed for, and has GitLab itself confirm the runner is registered. | Ubuntu 22.04/24.04/26.04 (x86_64, ARM64) |
| [`awx`](roles/awx) | Deploy AWX on an existing Kubernetes cluster via the AWX Operator, using an external PostgreSQL database. | Any host with a `kubeadm` Kubernetes cluster already applied |
| [`elasticsearch`](roles/elasticsearch) | Install Elasticsearch at a pinned release and form the cluster the inventory describes — a standalone node or any number of nodes with any combination of node roles. TLS on HTTP and transport from an internal CA or your own certificates, native security with roles and users from variables, a cluster check after every run, and a rolling upgrade in Elastic's order. | RHEL/Rocky/AlmaLinux 9/10, Ubuntu 24.04/26.04 |
| [`kibana`](roles/kibana) | Install Kibana for the cluster in the inventory or one given by URL, after checking the cluster's release. HTTPS, a service account token instead of a password, secrets in the keystore. | RHEL/Rocky/AlmaLinux 9/10, Ubuntu 24.04/26.04 |
| [`logstash`](roles/logstash) | Install Logstash with plugins and several pipelines, each checked by Logstash before it is used, writing to the cluster as a dedicated user. | RHEL/Rocky/AlmaLinux 9/10, Ubuntu 24.04/26.04 |
| [`fleetserver`](roles/fleetserver) | Install Elastic Agent as a Fleet Server, set Fleet up in Kibana through its API, and enroll it with a service account token. | RHEL/Rocky/AlmaLinux 9/10, Ubuntu 24.04/26.04 |
| [`elastic_agent`](roles/elastic_agent) | Install Elastic Agent and enroll it into Fleet through the Fleet Server, with an agent policy created when needed. | RHEL/Rocky/AlmaLinux 9/10, Ubuntu 24.04/26.04 |
| [`pxeboot`](roles/pxeboot) | Set up a PXE network boot server with one iPXE menu for BIOS and UEFI clients. Ubuntu, Rocky Linux, AlmaLinux, Kali Linux, Parrot Security, Memtest86+, Hiren's BootCD PE, SystemRescue, Clonezilla, Rescuezilla, Redo Rescue, GParted Live, Proxmox VE, Ultimate Boot CD, Super GRUB2 Disk, Rescatux, CAINE, Kaspersky Rescue Disk, Dr.Web LiveDisk, ophcrack, chntpw and ShredOS are switched on and off with variables, and so are your own copies of Elcomsoft System Recovery and Acronis True Image. Works with an external DHCP server and reports the options it needs, adds them itself as proxy-DHCP, or runs the DHCP server. | RHEL/Rocky/AlmaLinux 9/10, Ubuntu 24.04/26.04 (x86_64) |

See each role's README for its full variable list and an example playbook.
[`docs/elastic-stack.md`](docs/elastic-stack.md) describes how the five Elastic
roles work together, with a complete example.

## Contents

- `roles/` — reusable Ansible roles (see table above)
- `playbooks/` — `gitlab.yml`, `gitlab-example.yml`,
  `gitlab-backup.yml`, `gitlab-upgrade.yml` and `gitlab-runner.yml` for GitLab,
  `elastic-stack.yml`, `elastic-upgrade.yml`, `elasticsearch.yml`,
  `kibana.yml`, `logstash.yml`, `fleetserver.yml` and `elastic-agent.yml` for
  the Elastic Stack,
  plus other utility playbooks
- `inventories/` — worked inventory examples (`lab-gitlab`, `lab-elastic`)
- `examples/k3s/` — the playbooks for the K3s roles, with a worked inventory for a
  single node and for a cluster
- `examples/postgresql/` — the playbooks and a worked inventory for PostgreSQL
- `docs/` — documentation that spans several roles (`elastic-stack.md`)
- `plugins/` — custom modules, filters, and other plugins

## Testing

Every role has at least one Molecule scenario that runs it in VirtualBox VMs
via Vagrant, typically across Rocky Linux 9, Rocky Linux 10, Ubuntu 24.04 and
Ubuntu 26.04 (see each role's README for its exact scenarios — `k3s` has
`default`, `rockylinux`, a two-VM `upgrade` and a four-VM `cluster-ha` scenario, `awx` a two-VM
scenario on both Ubuntu 26.04 and Rocky Linux 9, `gitlab` one Ubuntu 24.04
scenario that installs, backs up and upgrades in sequence, and `gitlab_runner`
a two-VM scenario that registers a runner against a GitLab built by the
`gitlab` role, and the Elastic roles a `unit` scenario without any machine and
a `default` scenario on Rocky Linux 9 and Ubuntu 26.04, plus `cluster` and an
end-to-end `stack` scenario for `elasticsearch` — see
[`docs/elastic-stack.md`](docs/elastic-stack.md#testing)).
From inside a role directory:

```bash
pip install molecule "molecule-plugins[vagrant]" python-vagrant
ansible-galaxy collection install -r requirements.yml

molecule test
```

Requires Vagrant and VirtualBox installed locally. Molecule's Vagrant driver
uses the `community.vagrant` collection, which it also installs by itself.

The VMs use addresses in `192.168.56.0/21`, the range VirtualBox allows for
host-only networks without extra configuration. Start scenarios one after the
other: VMs created at the same moment can be given the same forwarded SSH port.

Linting (`ansible-lint` and `yamllint`) runs on every pull request via
`.github/workflows/ansible-lint.yml`, and
`.github/workflows/elastic-stack.yml` adds, per Elastic role, its playbook's
syntax check and its `unit` scenario. To run the linters locally:

```bash
pip install ansible-lint yamllint
yamllint .
ansible-lint -c ansible-lint.cfg .
```

## License

GPL-2.0-or-later
