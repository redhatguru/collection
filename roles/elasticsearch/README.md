Elasticsearch
=============

Installs Elasticsearch from Elastic's own package repository at a pinned
release and holds it there, and forms the cluster the inventory describes —
a standalone node, or any number of nodes, each with the node roles you give
it. TLS on HTTP and on the transport layer, from an internal CA the role runs
or from your own certificates. Native security with roles and users from
variables. Every run ends by checking the node and the cluster from the
outside, and printing a report.

| Playbook | Does |
| --- | --- |
| [`playbooks/elasticsearch.yml`](../../playbooks/elasticsearch.yml) | Installs and configures the cluster in the `elasticsearch_cluster` group |
| [`playbooks/elastic-stack.yml`](../../playbooks/elastic-stack.yml) | The whole Elastic Stack, this role first |
| [`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) | Rolling upgrade of the cluster, then the rest of the stack |

[`inventories/lab-elastic`](../../inventories/lab-elastic) is a worked
example, and [`docs/elastic-stack.md`](../../docs/elastic-stack.md) describes
how this role works together with `kibana`, `logstash`, `fleetserver` and
`elastic_agent`.

Requirements
------------

- Ubuntu 24.04 or 26.04, or RHEL, Rocky Linux or AlmaLinux 9 or 10, reachable
  over SSH by an account that can use `become`. The role escalates per task.
- The collections in [`requirements.yml`](requirements.yml) on the control
  node: `community.crypto` (the CA and the certificates), `community.general`
  (`dnf_versionlock`, `ufw`) and `ansible.posix` (`firewalld`, `sysctl`).
- Internet access to `artifacts.elastic.co`, or a mirror of it set in
  `elasticsearch_apt_repository_url` / `elasticsearch_yum_repository_url`.
- No dependency on any other role. Kibana, Logstash, Fleet Server and Elastic
  Agent each have their own role, which finds this cluster in the inventory.

The cluster from the inventory
------------------------------

Every host of the `elasticsearch_cluster` group is a node of one cluster, and
its `elasticsearch_node_roles` say what it does. A node can have several
roles; an empty list makes it coordinating only.

```yaml
all:
  children:
    elasticsearch_cluster:
      vars:
        elasticsearch_cluster_name: production-es
      hosts:
        es01:
          ansible_host: 10.0.0.11
          elasticsearch_node_roles: [master, data, ingest]
        es02:
          ansible_host: 10.0.0.12
          elasticsearch_node_roles: [master, data, ingest]
        es03:
          ansible_host: 10.0.0.13
          elasticsearch_node_roles: [data, ingest]
        es04:
          ansible_host: 10.0.0.14
          elasticsearch_node_roles: [master]       # dedicated master
        es05:
          ansible_host: 10.0.0.15
          elasticsearch_node_roles: []             # coordinating only
```

From this the role renders, per node:

| Setting | Comes from |
| --- | --- |
| `cluster.name` | `elasticsearch_cluster_name` |
| `node.name` | `elasticsearch_node_name` (the inventory name) |
| `node.roles` | `elasticsearch_node_roles` |
| `network.host`, `network.publish_host` | loopback and `elasticsearch_publish_host` (`ansible_host`, else the inventory name) |
| `http.port`, `transport.port` | `elasticsearch_http_port`, `elasticsearch_transport_port` |
| `discovery.seed_hosts` | every master-eligible node's publish address and transport port |
| `cluster.initial_master_nodes` | every master-eligible node's name — on the cluster's very first start only |
| `discovery.type: single-node` | a group with one host, or a host in no group: a **standalone** node |

Valid node roles are `master`, `voting_only`, `data`, `data_content`,
`data_hot`, `data_warm`, `data_cold`, `data_frozen`, `ingest`, `ml`,
`remote_cluster_client` and `transform`. The role refuses a cluster without a
master-eligible node or a data node, `voting_only` without `master`, and
exactly two master-eligible nodes (losing either would stop the cluster —
use one or three).

**Set `elasticsearch_node_roles` and `elasticsearch_publish_host` in
inventory**, not in a play's `vars`: every node reads the other nodes' values
from the inventory.

### Bootstrapping, and adding nodes

`cluster.initial_master_nodes` is only rendered when none of the
master-eligible nodes has a cluster state yet, so for the very first start of
a new cluster. As soon as the cluster has formed, the role takes the setting
out again — without a restart, because it is only read on that first start.
Elastic asks for this, so that a node restarted with an empty data directory
can never bootstrap a second cluster under the same name.

A node added to the inventory later joins the running cluster through the seed
hosts and never sees `cluster.initial_master_nodes`. Add it to the group and
run the playbook, for the whole group or with `--limit` on the new node.

### Restarts

A change that needs a restart — a package, the configuration, a certificate,
the keystore — never restarts every node at once. The handler only records
which nodes need it; then they are restarted one at a time, Elastic's way:
replica allocation off, restart, wait for the node to rejoin, allocation back
on, wait for the cluster to recover, next node. A node that was not running
yet is simply started; a new cluster's nodes start together, because they
have to find each other.

TLS
---

TLS is always on, for HTTP and for the transport layer (with `full`
verification). **This role is the stack's certificate authority**: it creates
the CA and issues every certificate of the stack; the `kibana`, `fleetserver`
and `logstash` roles only consume what it issued.

**`internal-ca`** (the default):

1. The CA is created on `elasticsearch_ca_host` — by default the first
   master-eligible node, or `elastic_ca_host` for the whole stack — in
   `/etc/elastic-ca`, readable by root only. Its key never leaves that host.
2. On the CA host, the role issues a key and certificate for every node of the
   cluster (server and client use, for HTTP and transport), and for every host
   of the groups in `elasticsearch_certificate_consumers` — by default
   `kibana`, `fleet_server` and `logstash` (server use). They go into the CA
   host's store, `/etc/elastic-ca/issued/<host>/<component>.{key,crt}`, one set
   per component, so a host that runs several components has one for each.
3. Each node copies its own key and certificate from the store; Kibana, Fleet
   Server and Logstash do the same through their roles.

Each certificate names the host's inventory name, its publish address, its
FQDN (when facts were gathered), `localhost` and `127.0.0.1`, plus the
component's `*_tls_extra_sans` — read from the inventory, so set those there.
A certificate is issued again when its names change, and renewed when less
than 30 days are left. Keys are PKCS#8, which every Elastic component reads.

Private keys of the other components travel once from the CA host to their
host, through Ansible's connection: never written on the control node, hidden
from the output, and `0600`/`0640` where they land. If that is not acceptable
for a component, give it its own certificates with
`<role>_tls_certificate_source: file`.

A host added to the `kibana`, `fleet_server` or `logstash` group later gets its
certificate the next time this role runs; `--tags tls` is enough.

**`file`** uses your own certificates for the nodes, from the control node —
external certificates, from your own CA:

```yaml
elasticsearch_tls_certificate_source: file
elasticsearch_tls_ca_certificate_file: files/ca.crt
elasticsearch_tls_certificate_file: "files/{{ inventory_hostname }}.crt"
elasticsearch_tls_key_file: "files/{{ inventory_hostname }}.key"
```

The certificate needs both the `serverAuth` and the `clientAuth` extended key
usage, and the node's publish address among its names. The other roles take
their own external certificates the same way, each with its
`*_tls_certificate_source: file`, so the stack can mix an internal CA with
external certificates per component.

Security
--------

Elasticsearch's native security, always on.

- **`elastic`** gets `elasticsearch_elastic_password` (or the stack-wide
  `elastic_superuser_password`) when the cluster is first bootstrapped. The
  role uses it for the API calls only an administrator can make. Set it from
  Ansible Vault; placeholders and anything shorter than 12 characters are
  refused. On a cluster that already has another password, the role stops and
  says so — change it with `elasticsearch-reset-password -u elastic -i`.
- **Roles** in `elasticsearch_roles` are created or updated with the
  [create role API](https://www.elastic.co/docs/api/doc/elasticsearch/operation/operation-security-put-role),
  in its own shape, and only written when they differ from what the cluster
  has.
- **Users** in `elasticsearch_users` are created or updated the same way. A
  password that no longer logs in is reset to the one given. Built-in users
  cannot be defined here.
- **`logstash_writer`** is created by default, with exactly the privileges
  Elastic documents for Logstash — for both `logstash-*` indices and data
  streams — for the user the `logstash` role writes as.
- A role or user that is not in the variables is never changed or removed.

Least privilege is the intent throughout: no component logs in as `elastic`.
Kibana and Fleet Server use service account tokens, which their own roles
create, and Logstash its own user.

```yaml
elasticsearch_roles:
  - name: logs_reader
    cluster: [monitor]
    indices:
      - names: ["logs-*"]
        privileges: [read, view_index_metadata]

elasticsearch_users:
  - username: logstash_internal
    password: "{{ vault_logstash_internal_password }}"
    roles: [logstash_writer]
  - username: jdoe
    password: "{{ vault_jdoe_password }}"
    roles: [logs_reader, kibana_admin]
    full_name: Jane Doe
```

API keys are not managed: none of the stack's own components needs one, and
an API key's secret is only shown once, which makes it a poor fit for
idempotent configuration. Create them through the API where an application
needs one.

Every task that handles a password hides its output. Set
`elasticsearch_no_log: false` for a run where you need to see why one failed —
it prints the passwords.

Pinning, and upgrades
---------------------

```yaml
elastic_version: "9.5.7"          # the whole stack, or:
elasticsearch_version: "9.5.7"    # Elasticsearch alone
```

Always one exact release. Elastic's packages carry the stack's release as
their version — `elasticsearch=9.5.7` on Ubuntu, `elasticsearch-9.5.7` on EL —
and the repository is the one for that major release
(`artifacts.elastic.co/packages/9.x`). The package is held (`dpkg` hold,
`dnf versionlock`), so a package update on the host, the `patching` role
included, leaves it alone.

**A normal run never upgrades.** It refuses a node whose installed release
differs from `elasticsearch_version`, and it refuses a downgrade outright —
a node that has run a newer release cannot go back. Upgrades go through
[`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml), which
needs `elastic_upgrade_enabled=true`:

```bash
# Dry run: what would happen, per host, and nothing changes
ansible-playbook -i inventories/lab-elastic/hosts.yml playbooks/elastic-upgrade.yml --check

# The upgrade
ansible-playbook -i inventories/lab-elastic/hosts.yml playbooks/elastic-upgrade.yml \
  -e elastic_upgrade_enabled=true
```

**First, the compatibility check** — [`tasks/upgrade-compatibility.yml`](tasks/upgrade-compatibility.yml),
which the playbook runs before anything is touched, and without which
`tasks/upgrade.yml` refuses to start:

- **The stack's target releases fit each other**: Kibana on Elasticsearch's
  major and minor release, Logstash and Fleet Server on its major release,
  none newer than Elasticsearch, Fleet Server not newer than Kibana, agents not
  newer than Fleet Server. Read from the inventory (`elastic_version` and each
  component's own `*_version`), before a single package moves.
- **Every node may move**: no downgrade, one major release at a time, and
  across a major release only from the minimum Elastic supports (to 9.0 from
  8.18, to later 9.x from 8.19).
- **The cluster is green**, or yellow only because an earlier, interrupted
  upgrade left it on mixed releases.
- **For a new major release**, what Kibana's Upgrade Assistant checks: no
  `critical` deprecation in `GET _migration/deprecations`, no system index
  left to migrate (`GET _migration/system_features`), and Kibana's
  `/api/upgrade_assistant/status` ready.

It prints a compatibility report — where each component is and where it is
going, the cluster's health, the number of deprecations — also in check mode.
Then the upgrade follows [Elastic's rolling upgrade](https://www.elastic.co/docs/deploy-manage/upgrade/deployment-or-cluster/elasticsearch),
one node at a time:

1. **Order**: data nodes by tier (frozen, cold, warm, hot, then other data
   nodes), then the other nodes that are not master-eligible, and the
   master-eligible nodes last.
2. **Before each node**: the cluster has to be green (or yellow only because
   its nodes run mixed releases mid-upgrade), complete, with no shard moving;
   the node needs `elasticsearch_upgrade_min_free_disk_percent` free disk; and
   taking a master-eligible node down must leave a quorum.
3. **The node**: replica allocation set to `primaries`, a flush, stop,
   repository and package for the new release, plugins reinstalled for it,
   start, wait for the node to rejoin on the new release.
4. **After each node**: allocation back on, and the next node only once the
   cluster has recovered.

The first error stops the whole run.

Firewall
--------

With `elasticsearch_firewall_enabled` (the default), the HTTP port is opened
to `elasticsearch_firewall_http_sources` and the transport port to the
cluster's own nodes only (`elasticsearch_firewall_transport_sources`, by
default every node's publish address). On EL, rules are only added while
firewalld runs; on Ubuntu, when ufw is installed, whether it is on or not.
The role never switches a firewall on.

Role variables
--------------

Every variable, with its default and what it does, is in
[`defaults/main.yml`](defaults/main.yml). The ones you are most likely to set:

| Variable | Default | |
| --- | --- | --- |
| `elasticsearch_version` | `elastic_version`, else `9.5.7` | The exact release |
| `elasticsearch_package_hold` | `true` | Hold the package at that release |
| `elasticsearch_upgrade_enabled` | `elastic_upgrade_enabled`, else `false` | Guard on the upgrade |
| `elasticsearch_group` | `elastic_elasticsearch_group`, else `elasticsearch_cluster` | The inventory group of the cluster |
| `elasticsearch_cluster_name` | `elasticsearch` | `cluster.name` |
| `elasticsearch_node_name` | the inventory name | `node.name` |
| `elasticsearch_node_roles` | `[master, data, ingest]` | `node.roles`, per host |
| `elasticsearch_publish_host` | `ansible_host`, else the inventory name | The address others reach the node on |
| `elasticsearch_network_host` | `[_local_, <publish host>]` | `network.host` |
| `elasticsearch_http_port` / `_transport_port` | `9200` / `9300` | |
| `elasticsearch_data_dir` / `_log_dir` | `/var/lib/elasticsearch` / `/var/log/elasticsearch` | |
| `elasticsearch_heap_size` | `""` (automatic) | e.g. `"8g"` |
| `elasticsearch_jvm_options` | `[]` | Extra lines for `jvm.options.d` |
| `elasticsearch_settings` | `{}` | Anything else for `elasticsearch.yml` |
| `elasticsearch_plugins` | `[]` | Plugins to install |
| `elasticsearch_vm_max_map_count` | `262144` | Elastic's minimum for production; in a container only checked, since it is the host's |
| `elasticsearch_tls_certificate_source` | `internal-ca` | or `file` |
| `elasticsearch_ca_host` | `elastic_ca_host`, else the first master-eligible node | Where the CA lives |
| `elasticsearch_ca_dir` | `/etc/elastic-ca` | |
| `elasticsearch_ca_days` / `_tls_days` | `3650` / `825` | Validity of the CA and of node certificates |
| `elasticsearch_tls_extra_sans` | `[]` | More names for the node's certificate |
| `elasticsearch_certificate_consumers` | `kibana`, `fleet_server`, `logstash` | The groups the role issues certificates for |
| `elasticsearch_tls_*_file` | `""` | The `file` source's files |
| `elasticsearch_elastic_password` | `elastic_superuser_password` | **Required**, from Vault |
| `elasticsearch_roles` / `_users` | `[]` | See Security |
| `elasticsearch_logstash_writer_role_enabled` | `true` | |
| `elasticsearch_no_log` | `true` | |
| `elasticsearch_firewall_enabled` | `true` | |
| `elasticsearch_firewall_http_sources` | `["0.0.0.0/0"]` | Narrow it where you can |
| `elasticsearch_firewall_transport_sources` | the nodes' publish addresses | |
| `elasticsearch_validate_health_status` | `green` | The health a run has to end on |
| `elasticsearch_upgrade_min_free_disk_percent` | `20` | |
| `elasticsearch_upgrade_health_retries` / `_delay` | `360` / `10` | Up to an hour per node to recover |

Tags: `preflight`, `repository`, `install`, `tls`, `config`, `firewall`,
`service`, `security`, `validate`, `report`, all under `elasticsearch`.

Example playbook
----------------

```yaml
- name: Install and configure the Elasticsearch cluster
  hosts: elasticsearch_cluster
  gather_facts: true
  roles:
    - role: redhatguru.general.elasticsearch
```

A standalone node is the same play against a group of one host.

The report
----------

Every run ends with a report per node, with the same layout as the other
Elastic roles, and `playbooks/elastic-stack.yml` adds one line per component
at the very end. It never shows a password, token or key. A failed check is
reported as `FAILED` with its reason before the run stops.

```text
====================================================
ELASTICSEARCH DEPLOYMENT REPORT
====================================================
Installation
  Status            : INSTALLED
  Validation        : PASSED
  Host              : es01
  Version           : 9.5.7
  Package           : elasticsearch, held
Cluster
  Name              : production-es
  Node              : es01
  Node roles        : master, data, ingest
  Cluster health    : GREEN
  Nodes             : 4
Connectivity
  API URL           : https://10.0.0.11:9200
  Transport         : 10.0.0.11:9300
  TLS               : enabled, HTTP and transport
  Authentication    : enabled
Security
  Certificates      : internal CA on es01
  CA certificate    : /etc/elasticsearch/certs/ca.crt
  Roles managed     : logstash_writer, logs_reader
  Users managed     : logstash_internal, jdoe
  Firewall          : managed
====================================================
```

The status is `INSTALLED`, `UPGRADED` or `UNCHANGED`. The checks behind
`PASSED`: the node runs the pinned release with exactly its node roles; the
API answers on the publish address with a certificate the CA vouches for,
and refuses a request without credentials; the certificate is the CA's, for
server and client use; the cluster has the required health, every node of the
play, one elected master, every node on the same release, and no shard
allocation left switched off.

Testing
-------

| Scenario | Runs in | What |
| --- | --- | --- |
| `unit` | the control node | What the role derives from an inventory, the configuration it renders, the bootstrap clean-up, the upgrade order, and 18 configurations it has to refuse. Runs in CI. |
| `default` | containers: Rocky Linux 9, Ubuntu 26.04 | Fast role test with systemd in the containers: two standalone nodes, install 9.5.6, idempotence, an upgrade dry run, the compatibility check and the upgrade to 9.5.7, a changed password and role, checks from outside after a restart, and what the role refuses on a running node. |
| `cluster` | VMs: Rocky Linux 9, Ubuntu 26.04 | Real cluster behaviour: five nodes with every kind of node role and a working firewall, a node joining the running cluster later, data with replicas, the compatibility check and a rolling upgrade in Elastic's order. |
| `stack` | VMs: Rocky Linux 9, Ubuntu 26.04 | End to end: `playbooks/elastic-stack.yml` and `playbooks/elastic-upgrade.yml` (dry run and real) on a three-node cluster with Kibana, Logstash, Fleet Server and an agent. |

Containers share the host's kernel: they cannot reboot, have no firewall, and
`vm.max_map_count` is the host's (the role checks it is high enough). Those
are the VM scenarios' part, together with everything that only a real cluster
of several machines shows: discovery, master election, shard allocation over
nodes, and a rolling upgrade under load.

```bash
pip install molecule "molecule-plugins[docker,vagrant]" docker python-vagrant
ansible-galaxy collection install -r requirements.yml

cd roles/elasticsearch
molecule test -s unit       # seconds, no VM, no container
molecule test               # containers, ~15 minutes; needs Docker

# The VM scenarios need Vagrant and VirtualBox
export ANSIBLE_LIBRARY="$(python3 -c 'import molecule_plugins, os; print(os.path.join(os.path.dirname(molecule_plugins.__file__), "vagrant", "modules"))')"
molecule test -s cluster    # ~45 minutes, ~11 GB
molecule test -s stack      # ~90 minutes, ~16 GB: run it on its own
```

CI runs lint, the playbooks' syntax and the `unit` scenario.

Troubleshooting
---------------

- **The node does not start.** `journalctl -u elasticsearch` and
  `/var/log/elasticsearch/<cluster name>.log`. A bootstrap check failing names
  the setting.
- **"refuses the password in elasticsearch_elastic_password".** The cluster
  already has another password for `elastic`. Set that one, or reset it with
  `/usr/share/elasticsearch/bin/elasticsearch-reset-password -u elastic -i`.
- **The cluster does not form.** Every master-eligible node has to reach the
  others' transport port (9300) on their publish address. Check
  `elasticsearch_publish_host` per node and the firewall; on a new cluster,
  every master-eligible node has to be in the play.
- **A node joined a cluster of its own.** It started with
  `cluster.initial_master_nodes` while the real cluster already existed, or
  was built standalone. Stop it, empty its data directory, and run the role for
  it again: the role only bootstraps when no master-eligible node has state.
- **The run waits for green and times out.** `GET _cluster/allocation/explain`
  names the shard and the reason. A single data node cannot hold replicas: set
  `number_of_replicas: 0` on those indices, or `elasticsearch_validate_health_status: yellow`
  for a deliberately under-replicated cluster.
- **An upgrade stopped half-way.** Nothing is left half-done on purpose: the
  node that failed is either on the old or the new release, and replica
  allocation may still be `primaries`. Fix the cause and run the upgrade again
  — nodes already on the new release are skipped. To re-enable allocation by
  hand: `PUT _cluster/settings {"persistent":{"cluster.routing.allocation.enable":null}}`.
- **A certificate error from a client.** The client has to trust the CA in
  `/etc/elasticsearch/certs/ca.crt` (or `/etc/elastic-ca/ca.crt` on the CA host)
  and reach the node by one of the names in its certificate:
  `openssl x509 -in /etc/elasticsearch/certs/node.crt -noout -ext subjectAltName`.

License
-------

GPL-2.0-or-later
