k3s
===

Installs, configures and hardens a [K3s](https://k3s.io) Kubernetes cluster.
One role covers every topology — single node, a single control plane with
workers, or a highly available control plane — because the topology is derived
from the Ansible inventory rather than selected by a variable.

What it delivers, in one run, with no manual step afterwards:

- OS preparation (packages, kernel modules, sysctl, time sync, `/etc/hosts`)
- K3s, from a checksum-verified binary, configured through
  `/etc/rancher/k3s/config.yaml`
- A host firewall that **stays enabled**, with rules that depend on the node's
  role in the cluster
- CIS-style cluster hardening: Secret encryption at rest, API audit logging,
  Pod Security Admission, root-only credentials, `protect-kernel-defaults`
- [MetalLB](https://metallb.universe.tf) for LoadBalancer addresses
- [Traefik](https://traefik.io) as the ingress controller, highly available on
  a multi-node cluster and a single replica on one node
- Optional [cert-manager](https://cert-manager.io) with self-signed, internal
  CA and ACME issuers
- Scheduled etcd snapshots
- Post-install validation, and an opt-in rolling upgrade

Applications are **not** this role's job — that is
[`k3s_app`](../k3s_app), so applications can be added without
touching the cluster.

Contents
--------

1. [Architecture](#1-architecture)
2. [Requirements](#2-requirements)
3. [Supported operating systems](#3-supported-operating-systems)
4. [Inventory](#4-inventory)
5. [Variables](#5-variables)
6. [Single-node installation](#6-single-node-installation)
7. [HA installation](#7-ha-installation)
8. [Worker nodes](#8-worker-nodes)
9. [MetalLB](#9-metallb)
10. [Traefik](#10-traefik)
11. [DNS](#11-dns)
12. [TLS](#12-tls)
13. [Applications](#13-applications)
14. [Helm](#14-helm)
15. [Firewall](#15-firewall)
16. [Hardening](#16-hardening)
17. [Storage](#17-storage)
18. [Backup](#18-backup)
19. [Upgrade](#19-upgrade)
20. [Troubleshooting](#20-troubleshooting)
21. [Disaster recovery](#21-disaster-recovery)

Deeper background lives in [docs/architecture.md](docs/architecture.md) (why
K3s, the full port matrix, the trade-offs taken) and
[docs/security.md](docs/security.md) (what is hardened, what is deliberately
not, and every exemption).

1. Architecture
---------------

```text
                            DNS
       app1.example.com ──┐
       app2.example.com ──┼──► 10.10.50.100   (one shared address)
     grafana.example.com ─┘          │
                                     ▼
                       MetalLB (layer 2, announced by one node,
                                failed over to another if it dies)
                                     │
                                     ▼
                            Traefik  (3 replicas, one per node,
                                      PodDisruptionBudget, probes)
                                     │
                   ┌─────────────────┼─────────────────┐
                   ▼                 ▼                 ▼
                k8s-01            k8s-02            k8s-03     control plane
             server + etcd     server + etcd     server + etcd  (quorum of 3)
                   └─────────────────┼─────────────────┘
                                     ▼
                              k8s-04 … k8s-NN                   workers
```

On a single node the same picture collapses without any configuration change:
MetalLB announces the address from the one node it has, Traefik runs one
replica without a disruption budget, and etcd runs as a single member.

2. Requirements
---------------

- `ansible-core` >= 2.19 on the controller, which the release of
  `community.general` in `requirements.yml` needs
- Collections: `ansible.posix`, `community.general`, `kubernetes.core`
  (`ansible-galaxy collection install -r requirements.yml`)
- Each node reachable with `become: true`
- Outbound HTTPS from each node to `github.com`, `update.k3s.io`,
  `raw.githubusercontent.com`, `get.helm.sh`, `rpm.rancher.io` (SELinux policy on RHEL),
  the chart repositories, and the container registries
- Minimum per node (adjustable, see `k3s_preflight_*`): 2 vCPU,
  1536 MB RAM, 10 GB free under `/var`
- Free addresses on the nodes' own layer-2 segment for MetalLB, outside the
  DHCP range

The play must target **all** cluster nodes at once. The firewall rules and the
API registration address are derived from the other nodes' facts, so a run with
`--limit` is rejected by the preflight checks rather than silently producing a
half-configured firewall.

3. Supported operating systems
------------------------------

| Family | Releases | Firewall | Package manager |
| --- | --- | --- | --- |
| Debian | Ubuntu 22.04, 24.04 and newer; Debian 12+ | `ufw` | `apt` |
| RedHat | RHEL 9+, Rocky Linux 9+, AlmaLinux 9+ | `firewalld` | `dnf` |

Architectures: `x86_64` and `aarch64` (ARM64). The architecture only changes
which release asset is downloaded; everything else is identical.

The OS family is detected from `ansible_facts['os_family']`, and
`vars/Debian.yml` / `vars/RedHat.yml` supply the distribution-specific package
names, firewall backend and service names. Anything unsupported is rejected in
preflight with the reason, rather than failing halfway through an install.

4. Inventory
------------

Two groups decide everything. Their names are configurable
(`k3s_control_plane_group`, `k3s_worker_group`) so an existing
inventory only has to map onto them.

```yaml
all:
  children:
    k8s_control_plane:
      hosts:
        k8s-01: {ansible_host: 10.10.50.11}
        k8s-02: {ansible_host: 10.10.50.12}
        k8s-03: {ansible_host: 10.10.50.13}
    k8s_workers:
      hosts:
        k8s-04: {ansible_host: 10.10.50.14}
```

The derived topology:

| Control plane | Workers | `k3s_topology` | Result |
| --- | --- | --- | --- |
| 1 | 0 | `single-node` | Everything on one host, Traefik ×1 |
| 1 | 1+ | `single-server` | One API server, workloads on every node unless `k3s_taint_control_plane` is set |
| 3, 5, 7… | 0+ | `ha` | Embedded etcd quorum, Traefik spread over nodes |

Rejected by `assert`, with the reason:

- **2 control-plane nodes** — the etcd quorum becomes 2, so losing either node
  stops the cluster. Strictly worse than one node. Use 1 or 3.
- **An even number of control-plane nodes** — same problem.
- **A host in both groups** — puts unprivileged workloads next to etcd. Allow
  it deliberately with `k3s_allow_control_plane_as_worker: true`.
- **Duplicate node names or addresses** — two nodes would fight over one Node
  object.
- **An HA topology with `k3s_cluster_init: false`** — the sqlite
  backend cannot be shared.
- **A cluster node missing from the play** — see [Requirements](#2-requirements).
- **MetalLB enabled with no address pool** — there is no safe default for
  addresses on someone else's network, so the role will not guess.
- **MetalLB and K3s' ServiceLB both enabled** — they would fight over every
  LoadBalancer service.
- **Two default StorageClasses** — which class a PVC without an explicit
  `storageClassName` gets would become unpredictable.

- **An empty bootstrap node next to servers that have data** — it would start a
  second cluster. See [Disaster recovery](#21-disaster-recovery).

Ready-made examples: [`examples/k3s/inventory/single`](../../examples/k3s/inventory/single)
and [`examples/k3s/inventory/cluster`](../../examples/k3s/inventory/cluster).

5. Variables
------------

Full list with comments: [`defaults/main.yml`](defaults/main.yml). Values the
role derives itself (topology, port matrix, package names) are in
[`vars/`](vars/) and are deliberately not overridable — overriding a derived
topology would let the preflight checks pass while the cluster is built from
different facts.

Every variable is prefixed `k3s_`. That is not cosmetic: `ansible-lint`'s
production profile fails a role that defines variables without its own name as
the prefix.

### Topology and identity

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_control_plane_group` | `k8s_control_plane` | Inventory group with the control-plane nodes |
| `k3s_worker_group` | `k8s_workers` | Inventory group with the workers |
| `k3s_init_host` | first control-plane host | Node that starts the cluster and runs the cluster-wide tasks |
| `k3s_allow_control_plane_as_worker` | `false` | Accept a host in both groups |
| `k3s_taint_control_plane` | `false` | Keep workloads off the control plane with the taint `CriticalAddonsOnly=true:NoExecute` |
| `k3s_node_name` | the host's hostname | Name this node registers under |
| `k3s_node_ip` | address of the default route | Address the cluster reaches this node on |
| `k3s_node_external_ip` | `""` | Public address, when it differs from `k3s_node_ip` |
| `k3s_api_registration_address` | address of `k3s_init_host` | Address nodes join through. Point it at a VIP for an endpoint that survives the loss of a node |
| `k3s_api_port` | `6443` | Port of the Kubernetes API on the control-plane nodes |
| `k3s_api_extra_tls_san` | `[]` | Extra names and addresses on the certificate of the API server |

### K3s

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_version` | `""` | Exact release, such as `v1.37.4+k3s1`. Empty uses `k3s_channel` for a new cluster. A normal run never changes a running cluster: see [§19](#19-upgrade) |
| `k3s_channel` | `stable` | Release channel used when `k3s_version` is empty |
| `k3s_channel_url` | `https://update.k3s.io/v1-release/channels` | Location of the channel server |
| `k3s_release_url` | `https://github.com/k3s-io/k3s/releases/download` | Location of the K3s binaries and their checksums |
| `k3s_install_script_url` | `""` | Location of the install script. Empty takes the one from the source of the release |
| `k3s_install_script_checksum` | `""` | Checksum of the install script, as `sha256:<hash>`. Empty reads it from `<url>.sha256sum` |
| `k3s_bin_dir` | `/usr/local/bin` | Directory of the K3s binary |
| `k3s_cluster_init` | `true` | Use embedded etcd instead of sqlite |
| `k3s_token` | `""` | Secret of the control plane, from Ansible Vault. Empty keeps the token of an existing cluster, or generates one. A value that differs from the token of the cluster is refused |
| `k3s_token_file` | `/etc/rancher/k3s/token` | File K3s reads its token from |
| `k3s_agent_token` | `""` | Secret the workers join with, from Ansible Vault. Empty keeps the one of an existing cluster, or generates one. It cannot be changed later |
| `k3s_agent_token_file` | `/etc/rancher/k3s/agent-token` | File the control-plane nodes read the agent token from |
| `k3s_data_dir` | `/var/lib/rancher/k3s` | Directory with the data of K3s |
| `k3s_config_dir` | `/etc/rancher/k3s` | Directory with the configuration of K3s |
| `k3s_write_kubeconfig_mode` | `0600` | Mode of the kubeconfig that K3s writes on the control-plane nodes |
| `k3s_cluster_cidr` | `10.42.0.0/16` | Network of the pods |
| `k3s_service_cidr` | `10.43.0.0/16` | Network of the services |
| `k3s_cluster_dns` | `10.43.0.10` | Address of the cluster DNS, within `k3s_service_cidr` |
| `k3s_cluster_domain` | `cluster.local` | DNS domain of the cluster |
| `k3s_flannel_backend` | `vxlan` | Backend for the traffic between pods on different nodes: `vxlan`, `host-gw`, `wireguard-native` or `none` |
| `k3s_flannel_iface` | `""` | Interface for that traffic. Empty uses the one that holds `k3s_node_ip` |
| `k3s_network_policy_controller_enabled` | `true` | Enforce NetworkPolicies with the controller of K3s |
| `k3s_servicelb_enabled` | `false` | Use the load balancer of K3s instead of MetalLB |
| `k3s_metrics_server_enabled` | `true` | Install metrics-server |
| `k3s_disable_extra` | `[]` | More components of K3s to switch off, such as `coredns` |
| `k3s_extra_config` | `{}` | Settings added as they are to `config.yaml`, for options this role does not have |
| `k3s_extra_server_args` | `[]` | Lines added as they are to `config.yaml` on the control-plane nodes |
| `k3s_extra_agent_args` | `[]` | Lines added as they are to `config.yaml` on the workers |
| `k3s_extra_kubelet_args` | `[]` | Extra arguments for the kubelet |
| `k3s_extra_apiserver_args` | `[]` | Extra arguments for the API server |

### kubeconfig

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_kubeconfig_user` | the user Ansible connects as | User that gets `~/.kube/config` on the control-plane nodes. Empty installs none |
| `k3s_kubeconfig_mode` | `0600` | Mode of that file |
| `k3s_kubeconfig_fetch` | `false` | Copy the kubeconfig to the Ansible controller. It gives full access to the cluster |
| `k3s_kubeconfig_fetch_path` | `""` | File on the controller to copy it to |

### Operating system

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_os_prepare_enabled` | `true` | Prepare the operating system: packages, kernel modules, sysctl and time |
| `k3s_manage_hostname` | `true` | Set the hostname to `k3s_node_name` |
| `k3s_manage_etc_hosts` | `true` | Keep every cluster node in `/etc/hosts` |
| `k3s_manage_time_sync` | `true` | Install and start chrony |
| `k3s_require_time_sync` | `true` | Stop when the clock is not synchronised |
| `k3s_kernel_modules` | `["overlay", "br_netfilter"]` | Kernel modules to load, now and at boot |
| `k3s_sysctl_settings` | see defaults | Kernel parameters the container network needs |
| `k3s_os_limits` | `[]` | Entries for `/etc/security/limits.d`, each with `domain`, `limit_type`, `limit_item` and `value` |

### Firewall

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_firewall_enabled` | `true` | Manage the host firewall |
| `k3s_firewall_backend` | `""` | `firewalld` or `ufw`. Empty uses the one of the OS family |
| `k3s_firewall_manage_state` | `true` | Install and start the firewall as well |
| `k3s_firewall_zone` | `""` | firewalld zone for the rules. Empty uses the default zone |
| `k3s_firewall_ssh_port` | `22` | Port sshd listens on. The run stops when Ansible connects to another one |
| `k3s_firewall_ssh_sources` | `[]` | Networks that may use SSH. Empty means any |
| `k3s_firewall_api_sources` | `[]` | Networks that may use the Kubernetes API. Empty means any |
| `k3s_firewall_ingress_sources` | `[]` | Networks that may use the ingress. Empty means any |
| `k3s_firewall_ingress_ports` | `[80, 443]` | Ports of the ingress |
| `k3s_firewall_cluster_sources_extra` | `[]` | Extra networks to trust like the pod and service networks |
| `k3s_firewall_extra_tcp_ports` | `[]` | Extra TCP ports to open |
| `k3s_firewall_extra_udp_ports` | `[]` | Extra UDP ports to open |
| `k3s_firewall_nodeport_enabled` | `false` | Open the NodePort range |
| `k3s_firewall_nodeport_range` | `30000-32767` | The NodePort range |

### Hardening

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_hardening_enabled` | `true` | Master switch for this section |
| `k3s_disable_swap` | `true` | Turn swap off, now and at boot |
| `k3s_disable_unused_services` | `true` | Mask services that break the container network, such as `nm-cloud-setup` |
| `k3s_sysctl_hardening_enabled` | `true` | Apply `k3s_sysctl_hardening_settings` |
| `k3s_sysctl_hardening_settings` | see defaults | Kernel parameters: no redirects, no source routing, SYN cookies, martian logging |
| `k3s_file_permissions_hardening` | `true` | Make credentials, keys and the datastore readable by root only |
| `k3s_secrets_encryption_enabled` | `true` | Encrypt Secrets at rest in etcd |
| `k3s_protect_kernel_defaults` | `true` | Make the kubelet refuse to start instead of changing kernel parameters |
| `k3s_protect_kernel_sysctls` | see defaults | The kernel parameters it then needs |
| `k3s_api_audit_enabled` | `true` | Write an audit log of the API server |
| `k3s_audit_log_max_age` | `30` | Days to keep an audit log |
| `k3s_audit_log_max_backup` | `10` | Number of old audit logs to keep |
| `k3s_audit_log_max_size` | `100` | Size in MB at which the audit log is rotated |
| `k3s_audit_policy_rules` | `[]` | Rules of the audit policy. Empty uses the rules in `vars/main.yml`, which never log the contents of a Secret |
| `k3s_pod_security_enabled` | `true` | Set cluster-wide defaults for Pod Security Admission |
| `k3s_pod_security_enforce` | `baseline` | Level that is enforced: `privileged`, `baseline` or `restricted` |
| `k3s_pod_security_audit` | `restricted` | Level that is written to the audit log |
| `k3s_pod_security_warn` | `restricted` | Level that gives the user a warning |
| `k3s_pod_security_exempt_namespaces` | `["kube-system", "kube-node-lease", "kube-public"]` | Namespaces without these defaults. The one of MetalLB is added |

### Network policies

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_network_policy_enabled` | `true` | Manage the NetworkPolicies of `k3s_network_policy_namespaces` |
| `k3s_network_policy_namespaces` | `[]` | Namespaces that deny all traffic except DNS, the ingress and the API |
| `k3s_network_policy_ingress_namespace` | `k3s_traefik_namespace` | Namespace of the ingress controller, which may reach those pods |
| `k3s_network_policy_allow_api_server` | `true` | Let those pods reach the Kubernetes API |

### Helm

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_helm_enabled` | `true` | Install Helm on the control-plane nodes. The add-ons below need it |
| `k3s_helm_version` | `v4.3.3` | Release of Helm. Empty installs the newest, on every run |
| `k3s_helm_release_url` | `https://get.helm.sh` | Location of the Helm archives and their checksums |
| `k3s_helm_latest_version_url` | `https://get.helm.sh/helm-latest-version` | Location of the number of the newest release |
| `k3s_helm_bin_dir` | `/usr/local/bin` | Directory of the Helm binary |

### MetalLB

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_metallb_enabled` | `true` | Install MetalLB |
| `k3s_metallb_namespace` | `metallb-system` | Namespace of MetalLB |
| `k3s_metallb_chart_repo_name` | `metallb` | Name of the chart repository on the node |
| `k3s_metallb_chart_repo_url` | `https://metallb.github.io/metallb` | Location of the chart repository |
| `k3s_metallb_chart_ref` | `metallb/metallb` | Chart to install |
| `k3s_metallb_chart_version` | `0.16.2` | Version of the chart. Empty installs the newest, on every run |
| `k3s_metallb_mode` | `layer2` | `layer2` or `bgp` |
| `k3s_metallb_address_pools` | `[]` | Addresses to hand out, required with MetalLB: see [§9](#9-metallb) |
| `k3s_metallb_bgp_peers` | `[]` | BGP peers, required with mode `bgp` |
| `k3s_metallb_frr_enabled` | `false` | Use FRR for BGP |
| `k3s_metallb_extra_values` | `{}` | Values merged into the ones this role writes for the chart |

### Traefik

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_traefik_enabled` | `true` | Install Traefik |
| `k3s_traefik_namespace` | `traefik` | Namespace of Traefik |
| `k3s_traefik_chart_repo_name` | `traefik` | Name of the chart repository on the node |
| `k3s_traefik_chart_repo_url` | `https://traefik.github.io/charts` | Location of the chart repository |
| `k3s_traefik_chart_ref` | `traefik/traefik` | Chart to install |
| `k3s_traefik_chart_version` | `43.4.0` | Version of the chart |
| `k3s_traefik_ingress_class` | `traefik` | Name of the IngressClass |
| `k3s_traefik_ingress_class_is_default` | `true` | Make it the default IngressClass |
| `k3s_traefik_replicas` | `""` | Number of replicas. Empty runs one per node that takes workloads, up to `k3s_traefik_max_replicas` |
| `k3s_traefik_max_replicas` | `3` | Highest number of replicas when `k3s_traefik_replicas` is empty |
| `k3s_traefik_pod_anti_affinity` | `true` | Prefer another node for each replica |
| `k3s_traefik_topology_spread` | `true` | Spread the replicas evenly over the nodes |
| `k3s_traefik_pdb_min_available` | `1` | Replicas that stay up during a drain, with more than one replica |
| `k3s_traefik_loadbalancer_ip` | `""` | Address of the ingress. Empty takes a free one from the pool |
| `k3s_traefik_address_pool` | `""` | MetalLB pool to take the address from |
| `k3s_traefik_external_traffic_policy` | `Cluster` | `Cluster` or `Local`: see [§10](#10-traefik) |
| `k3s_traefik_http_redirect_enabled` | `true` | Redirect HTTP to HTTPS |
| `k3s_traefik_tls_min_version` | `VersionTLS12` | Lowest TLS version |
| `k3s_traefik_default_tls_secret` | `""` | Secret with the default certificate. Empty uses the self-signed one of Traefik |
| `k3s_traefik_dashboard_enabled` | `false` | Enable the dashboard |
| `k3s_traefik_log_level` | `INFO` | Log level |
| `k3s_traefik_access_log_enabled` | `false` | Write an access log |
| `k3s_traefik_resources` | see defaults | Resource requests and limits |
| `k3s_traefik_extra_values` | `{}` | Values merged into the ones this role writes for the chart |

### cert-manager

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_cert_manager_enabled` | `false` | Install cert-manager |
| `k3s_cert_manager_namespace` | `cert-manager` | Namespace of cert-manager |
| `k3s_cert_manager_chart_repo_name` | `jetstack` | Name of the chart repository on the node |
| `k3s_cert_manager_chart_repo_url` | `https://charts.jetstack.io` | Location of the chart repository |
| `k3s_cert_manager_chart_ref` | `jetstack/cert-manager` | Chart to install |
| `k3s_cert_manager_chart_version` | `v1.22.0` | Version of the chart. Empty installs the newest, on every run |
| `k3s_cert_manager_extra_values` | `{}` | Values merged into the ones this role writes for the chart |
| `k3s_cert_manager_issuers` | `[]` | ClusterIssuers to create: see [§12](#12-tls) |
| `k3s_cert_manager_raw_issuers` | `[]` | Complete manifests, for issuers this role does not have |
| `k3s_cert_manager_acme_servers` | Let's Encrypt | Locations of the ACME servers that `acme_server` refers to |

### Storage

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_storage_enabled` | `true` | Manage the storage classes |
| `k3s_storage_local_path_enabled` | `true` | Use the local-path provisioner of K3s as the default class |
| `k3s_storage_local_path` | `/var/lib/rancher/k3s/storage` | Directory for its volumes |
| `k3s_storage_extra_classes` | `[]` | Extra StorageClasses: see [§17](#17-storage) |

### etcd snapshots

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_etcd_backup_enabled` | `true` | Take scheduled snapshots |
| `k3s_etcd_backup_schedule` | `0 */12 * * *` | Schedule, in cron format |
| `k3s_etcd_backup_retention` | `10` | Number of snapshots to keep |
| `k3s_etcd_backup_dir` | `/var/lib/rancher/k3s/server/db/snapshots` | Directory for the snapshots |

### Upgrade

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_upgrade_enabled` | `false` | Allow an upgrade |
| `k3s_upgrade_drain_enabled` | `true` | Drain a node before its upgrade |
| `k3s_upgrade_drain_timeout` | `300` | Seconds a drain may take |
| `k3s_upgrade_snapshot_before` | `true` | Take an etcd snapshot before the upgrade of a control-plane node |

### Checks and general

| Variable | Default | Purpose |
| --- | --- | --- |
| `k3s_preflight_enabled` | `true` | Check the hosts and the inventory first |
| `k3s_preflight_min_cpu` | `2` | Lowest number of vCPUs |
| `k3s_preflight_min_memory_mb` | `1536` | Lowest amount of memory, in MB |
| `k3s_preflight_min_disk_free_mb` | `10240` | Lowest amount of free disk space, in MB |
| `k3s_preflight_disk_path` | `/var` | Mount point to measure that on |
| `k3s_preflight_check_node_connectivity` | `true` | Check that the nodes can reach each other. Skipped when SSH is limited to `k3s_firewall_ssh_sources` |
| `k3s_validate_enabled` | `true` | Check the cluster at the end of the run |
| `k3s_validate_ingress_hosts` | `[]` | Hostnames to request through the ingress, each with `host`, and optionally `path` and `status` |
| `k3s_download_retries` | `5` | Attempts for each download |
| `k3s_download_delay` | `5` | Seconds between those attempts |
| `k3s_wait_timeout` | `600` | Seconds to wait for a node, a chart or the API server |
| `k3s_debug` | `false` | Print all nodes, pods, services and ingresses in the report |

K3s' bundled Traefik is **always** disabled, regardless of
`k3s_traefik_enabled`: K3s deploys it through its own HelmChart addon,
which cannot be version-pinned or spread across nodes the way the upstream
chart can. This role installs Traefik with Helm instead.

### Tags

`preflight`, `os`, `hardening`, `firewall`, `k3s`, `cluster`, `kubeconfig`,
`helm`, `storage`, `metallb`, `traefik`, `cert-manager`, `network-policies`,
`etcd-backup`, `validate`, `report`, and `upgrade` (which also carries `never`,
so it is unreachable unless asked for explicitly). A tag runs that part and what it
needs to know about the nodes; it does not install what an earlier part would have.

```bash
ansible-playbook -i <inventory> examples/k3s/k3s.yml --tags firewall
```

6. Single-node installation
---------------------------

```yaml
# inventories/lab/hosts.yml
all:
  children:
    k8s_control_plane:
      hosts:
        k8s-01: {ansible_host: 10.10.50.10}
    k8s_workers:
      hosts: {}
```

```yaml
# inventories/lab/group_vars/all.yml
k3s_metallb_address_pools:
  - name: default
    addresses: ["10.10.50.100-10.10.50.110"]
k3s_traefik_loadbalancer_ip: "10.10.50.100"
k3s_firewall_api_sources: ["10.10.0.0/16"]
```

```bash
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventories/lab/hosts.yml examples/k3s/k3s.yml
```

Afterwards, on the node:

```bash
kubectl get nodes          # ~/.kube/config is installed for the connecting user
sudo k3s kubectl get pods -A
```

7. HA installation
------------------

Add two more control-plane hosts and nothing else:

```yaml
k8s_control_plane:
  hosts:
    k8s-01: {ansible_host: 10.10.50.11}
    k8s-02: {ansible_host: 10.10.50.12}
    k8s-03: {ansible_host: 10.10.50.13}
```

The role then:

- bootstraps `k8s-01` with `cluster-init: true`
- joins `k8s-02` and `k8s-03` **one at a time** — adding several etcd members
  at once to a freshly initialised cluster races on the member list. The K3s
  unit is `Type=notify`, so systemd does not report a start complete until that
  node's API server is serving, which makes the next node's turn safe
- puts every control-plane name and address on the API server certificate
- runs Traefik with three replicas, pod anti-affinity, topology spread
  constraints and a PodDisruptionBudget

**One honest limitation.** `k3s_api_registration_address` defaults to
the bootstrap node, which is a single point of failure *for joining new nodes*
— running nodes keep working without it. For an endpoint that survives losing
that node, put a VIP or an external load balancer in front of all three and set:

```yaml
k3s_api_registration_address: "10.10.50.10"   # the VIP
```

The role adds it to the certificate automatically.

8. Worker nodes
---------------

Workers are agents: no API server, no etcd, and a firewall that reflects that
(no 6443, no 2379/2380). Add them to `k8s_workers` and re-run the playbook.

Workers join with a token of their own, `k3s_agent_token`. It does not admit a
control-plane node, which `k3s_token` does. K3s records the agent token when the
cluster is built, and cannot change it afterwards: every server would refuse its
second start. The role therefore sets one in every new cluster, also without
workers, and refuses another `k3s_agent_token` later.

**A cluster that was built before release 5.0.0 has no agent token**, and its
workers keep using the token of the control plane. A worker of such a cluster can
add a control-plane node. Only a rebuilt cluster gets a separate token.

To replace the token of the control plane, run `sudo k3s token rotate` on the
bootstrap node. When you use `k3s_token`, set it to the new value. Then re-run the
playbook, which gives it to the other nodes. Keep the old token as long as you keep
snapshots from before the change: they can only be restored with that one.

To keep application workloads off the control plane:

```yaml
k3s_taint_control_plane: true
```

The role adds the matching tolerations to MetalLB, Traefik and cert-manager, so
turning this on cannot strand the add-ons. Do bear in mind what it means for
the ingress: with the control plane tainted, Traefik can only run on the
workers, so **HA ingress needs at least two or three workers**. With a single
worker, leave the taint off.

9. MetalLB
----------

```yaml
k3s_metallb_enabled: true
k3s_metallb_mode: layer2
k3s_metallb_address_pools:
  - name: default
    addresses:
      - 10.10.50.100-10.10.50.110
  - name: dedicated
    addresses:
      - 10.10.50.120/29
    auto_assign: false      # only handed out when asked for by name
```

The addresses must be free on the nodes' own layer-2 segment and outside the
DHCP range. Nothing has to be configured on the network.

Layer 2 is **highly available but not load balanced**: one node answers ARP for
a given address at a time, and another takes over if it fails. All ingress
traffic therefore enters through a single node. For real load distribution, use
BGP:

```yaml
k3s_metallb_mode: bgp
k3s_metallb_bgp_peers:
  - name: core
    my_asn: 64513
    peer_asn: 64512
    peer_address: 10.10.0.1
```

Pools and advertisements are written into K3s' auto-deploying manifests
directory, so they are reconciled on every K3s start and removing one from the
inventory removes it from the cluster.

`k3s_metallb_frr_enabled` is `false`, and stated explicitly in the chart values
rather than left to the chart. The chart defaults it to **true**, which deploys
an extra `frr-k8s` DaemonSet and status cleaner and pulls two more container
images — for BGP machinery that layer-2 mode never touches and that MetalLB's
own native BGP speaker does not need either. Turn it on only for FRR-specific
features such as BFD or multi-protocol BGP.

10. Traefik
-----------

Installed with Helm from the upstream chart. Highly available by default on a
multi-node cluster and a single replica on one node, without configuration:

```yaml
k3s_traefik_replicas: ""        # one per schedulable node, capped at 3
k3s_traefik_max_replicas: 3
k3s_traefik_pod_anti_affinity: true
k3s_traefik_topology_spread: true
k3s_traefik_pdb_min_available: 1
```

The disruption budget is only created when there is more than one replica — a
1-of-1 budget would block every node drain, upgrades included. Anti-affinity is
*preferred* rather than required, so more replicas than nodes does not leave
pods permanently `Pending`.

Other defaults worth knowing:

- HTTP redirects to HTTPS (`k3s_traefik_http_redirect_enabled`)
- TLS 1.2 minimum (`k3s_traefik_tls_min_version`)
- The dashboard and the insecure API are off
- `allowCrossNamespace: false` — an IngressRoute cannot point at a Service in
  another namespace
- `globalArguments: []` — the chart's defaults phone home for version checks
  and usage statistics
- Non-root, read-only root filesystem, all capabilities dropped
- `externalTrafficPolicy: Cluster`. `Local` preserves the client address but
  only works while a Traefik pod runs on the node MetalLB currently announces
  from, so it can blackhole traffic — see
  [docs/architecture.md](docs/architecture.md) before changing it

Anything the variables do not cover goes in
`k3s_traefik_extra_values`, merged into the values this role writes. On the same key
yours wins, and the keys next to it stay. A list is replaced as a whole.

11. DNS
-------

No DNS provider is configured or assumed. Two models work:

**Model B — one shared address (recommended).** Every hostname resolves to the
same ingress address and Traefik routes on the hostname:

```text
app1.example.com    ─┐
app2.example.com    ─┼──►  10.10.50.100
grafana.example.com ─┘
```

Adding the fiftieth application costs one more DNS record and no extra address.
Set `k3s_traefik_loadbalancer_ip` explicitly so the address does not move
when the pool is re-ordered.

**Model A — an address per application.** Give an application its own
LoadBalancer Service from a non-auto-assigned pool. Meant for protocols other
than HTTP and for clients that need a fixed IP; for a website it spends an
address on routing Traefik already does for free. The `k3s_app` role does this
with `service.type: LoadBalancer` and prints the DNS records to create.

`kubectl get ingress -A` shows the address each hostname needs, because the role
enables Traefik's `publishedService`.

12. TLS
-------

Without cert-manager, Traefik serves its own self-signed certificate — fine for
a lab, and the validation step deliberately does not disable certificate
verification to paper over it.

With cert-manager:

```yaml
k3s_cert_manager_enabled: true
k3s_cert_manager_issuers:
  # An internal CA: a self-signed root created once, then real certificates
  # issued from it. The right choice for an internal zone.
  - name: internal-ca
    type: ca
    ca_common_name: "Lab Root CA"
    ca_duration: "87600h"

  # Let's Encrypt. Only works for names that resolve on the public internet.
  - name: letsencrypt
    type: acme
    acme_server: staging        # start here; production rate-limits failures
    acme_email: hostmaster@example.com
    solver: http01

  # Self-signed, for testing cert-manager itself.
  - name: selfsigned
    type: selfsigned
```

DNS-01 needs a provider-specific solver, which is passed through verbatim
rather than modelled:

```yaml
k3s_cert_manager_issuers:
  - name: letsencrypt-dns
    type: acme
    acme_server: production
    acme_email: hostmaster@example.com
    solver: dns01
    dns01:
      cloudflare:
        apiTokenSecretRef:
          name: cloudflare-api-token
          key: api-token
```

Applications request a certificate by naming the issuer on their Ingress —
see [`k3s_app`](../k3s_app).

**Let's Encrypt cannot issue for `.local`, `.lan` or any split-horizon
name.** Use the `ca` type there and distribute the root certificate to the clients —
it is in the `<issuer name>-ca` Secret in the cert-manager namespace, so
`internal-ca-ca` for the issuer above.

13. Applications
----------------

Deliberately out of scope. [`roles/k3s_app`](../k3s_app) deploys
applications — namespace, workload, Service, Ingress, ConfigMaps, Secrets, PVCs
and NetworkPolicies — from a declarative definition, plus raw manifests and
Helm releases. It knows nothing about how the cluster was built, which is what
lets applications be added, changed and removed without ever touching this
role.

14. Helm
--------

Helm is installed on the control-plane nodes from the official release server
and verified against the checksum published next to the tarball. The versions of Helm
and of the charts are fixed, so a run does not change them unasked. The
`get-helm-3` convenience script is not used — it would mean piping a downloaded
script into a shell.

```yaml
k3s_helm_enabled: true
k3s_helm_version: "v4.3.3"     # empty installs the newest, on every run
```

This role uses Helm for MetalLB, Traefik and cert-manager only. Application
charts belong in `k3s_app_helm_releases`.

15. Firewall
------------

The firewall stays on. `firewalld` is never disabled and no rule is relaxed to
make Kubernetes work.

Two mechanisms, both needed:

1. **Pod and service traffic** is permitted by trusting the CIDRs it comes from
   (`firewalld`: the `trusted` zone; `ufw`: `allow from` plus `route allow`).
   This is the approach upstream K3s documents. On Debian it is not optional:
   `ufw`'s default forward policy is `DROP`, which silently breaks the pod
   network — and the rules written here are scoped to the pod and service CIDRs
   rather than a blanket `default allow routed`.
2. **Node-to-node control traffic** gets explicit per-port rules, restricted to
   the cluster node addresses, which the role derives from the inventory.
   Trusting a peer node does not mean trusting every port on it.

| Port | Protocol | Why | Where |
| --- | --- | --- | --- |
| 22 | TCP | SSH | `k3s_firewall_ssh_sources` |
| 6443 (`k3s_api_port`) | TCP | Kubernetes API / K3s supervisor | control plane; cluster nodes + `k3s_firewall_api_sources` |
| 2379 | TCP | etcd client | control plane, cluster nodes only |
| 2380 | TCP | etcd peer | control plane, cluster nodes only |
| 2381 | TCP | etcd metrics (health checks) | control plane, cluster nodes only |
| 10250 | TCP | kubelet API — metrics, `logs`, `exec` | every node, cluster nodes only |
| 10256 | TCP | kube-proxy health endpoint | every node, cluster nodes only |
| 7946 | TCP+UDP | MetalLB speaker memberlist | every node, cluster nodes only; MetalLB only |
| 8472 | UDP | Flannel VXLAN overlay | every node, cluster nodes only; `flannel-backend: vxlan` |
| 51820/51821 | UDP | Flannel WireGuard overlay | every node, cluster nodes only; `flannel-backend: wireguard-native` |
| 80, 443 | TCP | Traefik ingress | every node (MetalLB announces from any of them) |
| 30000-32767 | TCP | NodePorts | off by default — with MetalLB and Traefik there is no reason to expose them |

The UDP overlay ports follow `k3s_flannel_backend` automatically;
switching to WireGuard changes the rules with it.

```yaml
k3s_firewall_enabled: true
k3s_firewall_backend: ""              # "" picks the native backend
k3s_firewall_ssh_sources: [10.10.0.0/16]
k3s_firewall_api_sources: [10.10.0.0/16]
k3s_firewall_ingress_sources: []      # [] means anywhere
k3s_firewall_extra_tcp_ports: [9100]  # e.g. a node exporter
k3s_firewall_nodeport_enabled: false
```

Empty source lists mean "any source". The SSH rule is always written *before*
the firewall is enabled, so enabling it cannot drop the session the play is
running over. Preflight stops when Ansible connects to another port than
`k3s_firewall_ssh_port`, or from outside `k3s_firewall_ssh_sources`.

Traffic to a load-balancer address is forwarded to a pod and does not pass the
host firewall's port rules. The role therefore also sets
`k3s_firewall_ingress_sources`, plus the cluster's own nodes and pods, as the
source ranges of Traefik's Service. For an application with its own address,
use `service.source_ranges` in `k3s_app`.

The role adds rules for the networks in these lists, but does not remove the
rule of a network you take *out* of a list. Delete that one by hand on every
node:

```bash
# RHEL
firewall-cmd --permanent --remove-rich-rule='rule family=ipv4 source address=10.10.0.0/16 port port=6443 protocol=tcp accept'
firewall-cmd --reload

# Debian
ufw delete allow proto tcp from 10.10.0.0/16 to any port 6443
```

On RHEL, `nm-cloud-setup` is masked and NetworkManager is told to leave `cni0`
and `flannel.1` alone — both documented K3s requirements, and both things that
tear down the routes the CNI installed if left as they are.

16. Hardening
-------------

On by default and individually switchable. Full reasoning, including what is
deliberately *not* done: [docs/security.md](docs/security.md).

| Variable | Default | What it does |
| --- | --- | --- |
| `k3s_hardening_enabled` | `true` | Master switch |
| `k3s_disable_swap` | `true` | `swapoff` plus the `/etc/fstab` entries |
| `k3s_disable_unused_services` | `true` | Masks services that break the CNI (`nm-cloud-setup`) |
| `k3s_sysctl_hardening_enabled` | `true` | No redirects, no source routing, SYN cookies, martian logging |
| `k3s_file_permissions_hardening` | `true` | Root-only credentials, keys and datastore |
| `k3s_secrets_encryption_enabled` | `true` | Secret encryption at rest in etcd |
| `k3s_protect_kernel_defaults` | `true` | The kubelet refuses to start rather than rewrite kernel parameters |
| `k3s_api_audit_enabled` | `true` | API server audit log with a policy that never logs Secret bodies |
| `k3s_pod_security_enabled` | `true` | Pod Security Admission, cluster-wide defaults |

Two deliberate choices worth stating up front:

- **The cluster-wide Pod Security default enforces `baseline`, not
  `restricted`.** `restricted` cluster-wide stops MetalLB's speaker from
  starting — it genuinely needs `hostNetwork` and `NET_RAW` to answer ARP.
  `restricted` is enforced *per namespace* instead, and `k3s_app` labels
  every application namespace for it. Cluster-wide `audit` and `warn` are still
  `restricted`, so a violation anywhere is visible.
- **`rp_filter` is left alone.** Strict reverse-path filtering interacts badly
  with overlay networking, and the gain over a firewall that is already on is
  small. This is the "do not break the thing you are securing" line.

`protect-kernel-defaults` deserves a note: it makes the kubelet *refuse to
start* unless `vm.panic_on_oom`, `vm.overcommit_memory`, `kernel.panic` and
`kernel.panic_on_oops` already have the expected values. The role sets them in
the same step that enables the flag — never enable one without the other.

17. Storage
-----------

K3s' local-path provisioner is the default StorageClass and is all a single
node needs:

```yaml
k3s_storage_enabled: true
k3s_storage_local_path_enabled: true
k3s_storage_local_path: /var/lib/rancher/k3s/storage
```

**It is node-local storage, and it is not HA storage** no matter how many nodes
the cluster has: a volume lives on one node's disk, and a pod rescheduled
elsewhere does not find its data. For anything that has to survive
rescheduling, add a real CSI driver and declare its class:

```yaml
k3s_storage_local_path_enabled: false   # only one default class allowed
k3s_storage_extra_classes:
  - name: nfs
    provisioner: nfs.csi.k8s.io
    is_default: true
    reclaim_policy: Delete
    volume_binding_mode: Immediate
    allow_volume_expansion: true
    parameters:
      server: 10.10.0.5
      share: /export/k8s
```

Preflight refuses two default classes, because which one an unqualified PVC
gets would then be unpredictable. A class you take out of the list is removed from
the cluster. Volumes made with it keep working, but can no longer be expanded.

18. Backup
----------

K3s takes etcd snapshots itself; the role configures them and owns the
directory:

```yaml
k3s_etcd_backup_enabled: true
k3s_etcd_backup_schedule: "0 */12 * * *"
k3s_etcd_backup_retention: 10
k3s_etcd_backup_dir: /var/lib/rancher/k3s/server/db/snapshots
```

The directory is root-only: **an etcd snapshot contains every Secret in the
cluster.** Snapshots are local to the node that took them — copy them off the
cluster, or configure K3s' S3 upload through
`k3s_extra_config`.

**Keep both tokens with them.** A snapshot cannot be restored without the tokens of
the cluster it was taken from. Without `k3s_token` and `k3s_agent_token`, the role
generated them, and they are only on the control-plane nodes: the part after the last
colon in `token` and `agent-token` in `/var/lib/rancher/k3s/server`. Restore procedure:
[§21](#21-disaster-recovery).

Snapshots require embedded etcd. With `k3s_cluster_init: false` the
cluster uses sqlite, which has none, and preflight says so rather than letting
you believe you have backups.

19. Upgrade
-----------

Upgrades never happen as a side effect. A normal run leaves the release of a
running cluster alone, also when `k3s_version` or the channel has moved on, and
a node added later gets the release the cluster runs. Upgrades need the release, the
flag, and the dedicated playbook. Go one minor release at a time; a larger step, or
one back, is refused:

```bash
ansible-playbook -i <inventory> examples/k3s/upgrade.yml \
  -e k3s_version=v1.37.4+k3s1 \
  -e k3s_upgrade_enabled=true
```

What that does, per node and one node at a time:

1. Checks that every other node is `Ready`
2. Takes an etcd snapshot (control-plane nodes)
3. Drains the node — skipped on a single-node cluster, where draining only
   means a longer outage than the restart
4. Installs the verified binary for the target release
5. Restarts K3s and waits for the node to be `Ready` on that release
6. Uncordons it
7. **Waits for the whole cluster to be `Ready` before the next node is
   touched** — this health gate is what makes it a rolling upgrade

`examples/k3s/upgrade.yml` runs the control plane and the workers as two plays with
`serial: 1`, so the control plane is always finished first. The role asserts
that the batch really is one host: upgrading several control-plane nodes at once
loses the etcd quorum, and that is not something to leave to whether someone
remembered the flag.

A re-run after a failure resumes. A node is skipped only when it runs the target
release, is `Ready`, and is not cordoned; a node on which an earlier attempt stopped
halfway is finished first. A node you cordoned yourself is therefore restarted, and
takes workloads again afterwards.

Chart versions upgrade independently, by setting them and re-running the normal
playbook: `k3s_traefik_chart_version`,
`k3s_metallb_chart_version`, `k3s_cert_manager_chart_version`.

20. Troubleshooting
-------------------

```bash
# Everything, in one place
sudo k3s kubectl get nodes,pods -A -o wide
sudo journalctl -u k3s -f              # k3s-agent on a worker
sudo cat /etc/rancher/k3s/config.yaml  # the running configuration

# The role's own verbose report
ansible-playbook ... -e k3s_debug=true --tags report
```

| Symptom | Likely cause |
| --- | --- |
| The Traefik Service has no external address | The MetalLB pool is exhausted, or not on the nodes' own layer-2 segment. Check `kubectl -n metallb-system logs deploy/metallb-controller` |
| Pods cannot resolve anything | A default-deny NetworkPolicy without the allow-DNS rule. The templates here always write both |
| The kubelet will not start, complaining about kernel parameters | `protect-kernel-defaults` without the four sysctls. Re-run with `--tags os` |
| Nodes `NotReady`, pods stuck `ContainerCreating` | Overlay traffic blocked. Check 8472/UDP between nodes and that `cni0`/`flannel.1` are in the trusted zone |
| Routes disappear a minute after boot (RHEL) | `nm-cloud-setup`. Re-run with `--tags hardening` |
| A node joins and then goes `NotReady` | Clock skew, or 6443 unreachable from it |
| `x509: certificate is valid for …` | The address you are connecting on is not in `tls-san`. Add it to `k3s_api_extra_tls_san` |
| The run stops at `Restart K3s on the bootstrap node` | K3s refuses a setting. The other nodes still run with the old one, but have the new file: correct the setting and re-run before you reboot them |
| A pod is rejected with `violates PodSecurity` | Working as intended. Either fix the workload or lower that namespace's level deliberately |

21. Disaster recovery
---------------------

**One control-plane node lost, quorum intact (2 of 3 alive).** Remove it from
the cluster on a node that is left, rebuild the host, and re-run the playbook:

```bash
sudo k3s kubectl delete node k8s-02
# rebuild the host, then:
ansible-playbook -i <inventory> examples/k3s/k3s.yml
```

If the lost node is the bootstrap node, the first control-plane host in the
inventory, first point the role at a node that is left. The playbook refuses to run
without it, because the empty host would start a cluster of its own:

```yaml
# group_vars/all.yml
k3s_init_host: k8s-02
```

**Quorum lost (2 of 3 control-plane nodes gone).** etcd cannot elect a leader
and the API server stops. Restore a snapshot on the server that is left, here
`k8s-02`:

```bash
sudo systemctl stop k3s
# K3s refuses a reset while it is told to join another server:
sudo sed -i '/^server:/d' /etc/rancher/k3s/config.yaml
sudo k3s server --cluster-reset \
  --cluster-reset-restore-path=/var/lib/rancher/k3s/server/db/snapshots/<snapshot>
# it stops by itself after "Managed etcd cluster membership has been reset"
sudo systemctl start k3s
```

That leaves a cluster of one server. Set `k3s_init_host: k8s-02`, delete the Node
objects of the lost servers, rebuild their hosts, and re-run the playbook to grow
back to three. Do not start K3s on a lost server that still has its old data.

**Whole cluster lost.** You need a snapshot, and both tokens of the old cluster.

1. Set `k3s_token` and `k3s_agent_token` to those tokens, and `k3s_version` to the
   release of the old cluster. Without an agent token (a cluster that was built before
   release 5.0.0), set `k3s_agent_token` to the value of `k3s_token`.
2. Run the playbook with only the bootstrap node in the inventory.
3. Copy the snapshot to that node and restore it with the commands above.
4. Delete the Node objects of the other nodes, add them to the inventory again, and
   re-run the playbook.

This is the reason the snapshots have to be copied off the cluster: a snapshot that
only exists on the node you lost is not a backup.

**What is not in an etcd snapshot:** PersistentVolume *data*. The snapshot has
the PVC and PV objects, not the bytes on disk. With the local-path provisioner
that data lives in `/var/lib/rancher/k3s/storage` on one node and needs backing
up separately.

Testing
-------

Four Molecule scenarios, all driving the same role and the same tasks — only the
inventory differs, which is the claim being tested:

| Scenario | Topology | OS | Firewall |
| --- | --- | --- | --- |
| `default` | single node | Ubuntu 24.04 | `ufw` |
| `rockylinux` | single node, API on port 7443 | Rocky Linux 9 | `firewalld`, SELinux enforcing |
| `cluster-ha` | 3 control plane + 1 worker | Rocky Linux 9 and Ubuntu 24.04 | both |
| `upgrade` | 1 control plane + 1 worker | Ubuntu 24.04 and Rocky Linux 9 | both |

The two single-node scenarios are separate rather than one scenario with two
platforms: both hosts would land in `k8s_control_plane` and be read as a single
cluster with two control-plane nodes, which the role rejects outright — an etcd
quorum of two means either failure stops the cluster.

Each one installs the cluster, runs again to prove idempotency, deploys an
application through `k3s_app`, and then verifies: every node `Ready`,
CoreDNS / metrics-server / Traefik / MetalLB available, the MetalLB speaker on
every node, the ingress answering on the expected address, the application
served by hostname, an unknown hostname getting a 404, the NetworkPolicies in
place, Secret encryption active, an audit log being written, swap off, the
firewall still running, credentials at `0600`, workers without the token of the
control plane, and the required kernel modules and sysctls in effect.

They also check what the role *refuses*: a privileged pod in an application
namespace, another `k3s_token` or `k3s_agent_token` than the cluster has, and the
wrong SSH port.

`upgrade` starts one minor release back. It checks that a larger step is refused and
that nothing is touched while another node is down, leaves both nodes halfway an
upgrade, and then lets the role finish it.

```bash
pip install molecule "molecule-plugins[vagrant]" python-vagrant
ansible-galaxy collection install -r requirements.yml

cd roles/k3s
molecule test                    # the default scenario: Ubuntu, single node
molecule test -s rockylinux
molecule test -s cluster-ha      # needs ~11 GB free memory on the host
molecule test -s upgrade
```

The scenarios run in VirtualBox through Vagrant, which both have to be
installed. The VMs use addresses in `192.168.56.0/21`, the only range VirtualBox
allows for a private network without changing `/etc/vbox/networks.conf`.

License
-------

GPL-2.0-or-later
