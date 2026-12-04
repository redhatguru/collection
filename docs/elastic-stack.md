# The Elastic Stack in redhatguru.general

Five roles install and run a complete Elastic Stack: an Elasticsearch cluster,
Kibana, Logstash, Fleet Server, and Elastic Agents enrolled into Fleet. Each
role stands on its own and can manage its component against an Elasticsearch
it did not build. Together, they find each other through the inventory, so an
address is written down once.

| Role | Installs | Inventory group |
| --- | --- | --- |
| [`elasticsearch`](../roles/elasticsearch) | Elasticsearch: a standalone node or a cluster, TLS, the internal CA, security | `elasticsearch_cluster` |
| [`kibana`](../roles/kibana) | Kibana | `kibana` |
| [`logstash`](../roles/logstash) | Logstash, its plugins and pipelines | `logstash` |
| [`fleetserver`](../roles/fleetserver) | Elastic Agent as a Fleet Server, and Fleet's setup in Kibana | `fleet_server` |
| [`elastic_agent`](../roles/elastic_agent) | Elastic Agent, enrolled into Fleet | `elastic_agent` |

| Playbook | Does |
| --- | --- |
| [`playbooks/elastic-stack.yml`](../playbooks/elastic-stack.yml) | All five, in order, ending with one report for the whole stack |
| [`playbooks/elasticsearch.yml`](../playbooks/elasticsearch.yml), [`kibana.yml`](../playbooks/kibana.yml), [`logstash.yml`](../playbooks/logstash.yml), [`fleetserver.yml`](../playbooks/fleetserver.yml), [`elastic-agent.yml`](../playbooks/elastic-agent.yml) | One component each |
| [`playbooks/elastic-upgrade.yml`](../playbooks/elastic-upgrade.yml) | Upgrades the whole stack in Elastic's order; `--check` for a dry run |

Supported: Ubuntu 24.04 and 26.04, and RHEL, Rocky Linux and AlmaLinux 9 and
10, from Elastic's own APT and RPM repositories, for Elastic Stack 9.

## A complete example

[`inventories/lab-elastic`](../inventories/lab-elastic) is this example, ready
to copy.

```yaml
# inventories/lab-elastic/hosts.yml
all:
  children:
    elasticsearch_cluster:
      hosts:
        es-01: {ansible_host: 10.10.80.11, elasticsearch_node_roles: [master, data, ingest]}
        es-02: {ansible_host: 10.10.80.12, elasticsearch_node_roles: [master, data, ingest]}
        es-03: {ansible_host: 10.10.80.13, elasticsearch_node_roles: [data, ingest]}
        es-04: {ansible_host: 10.10.80.14, elasticsearch_node_roles: [master]}
    kibana:
      hosts:
        kibana-01: {ansible_host: 10.10.80.21}
    logstash:
      hosts:
        logstash-01: {ansible_host: 10.10.80.31}
    fleet_server:
      hosts:
        fleet-01: {ansible_host: 10.10.80.41}
    elastic_agent:
      hosts:
        web-01: {ansible_host: 10.10.80.51}
        web-02: {ansible_host: 10.10.80.52}
```

```yaml
# group_vars/all.yml — the stack's central settings
elastic_version: "9.5.7"
elastic_superuser_password: "{{ vault_elastic_password }}"
```

```yaml
# group_vars/elasticsearch_cluster.yml
elasticsearch_cluster_name: lab-elastic
elasticsearch_users:
  - username: logstash_internal
    password: "{{ vault_logstash_internal_password }}"
    roles: [logstash_writer]
  - username: jdoe
    password: "{{ vault_jdoe_password }}"
    roles: [kibana_admin, viewer]
```

```yaml
# group_vars/kibana.yml
kibana_encrypted_saved_objects_key: "{{ vault_kibana_encrypted_saved_objects_key }}"
kibana_security_encryption_key: "{{ vault_kibana_security_encryption_key }}"
kibana_reporting_encryption_key: "{{ vault_kibana_reporting_encryption_key }}"
```

```yaml
# group_vars/logstash.yml
logstash_elasticsearch_password: "{{ vault_logstash_internal_password }}"
logstash_beats_enabled: true     # Elastic Agent and Beats, TLS on 5044
logstash_syslog_enabled: true    # syslog, TCP and UDP on 5514
```

```bash
ansible-playbook -i inventories/lab-elastic/hosts.yml playbooks/elastic-stack.yml --ask-vault-pass
```

That is all the configuration there is: the cluster forms from the node roles,
Kibana, Logstash and Fleet Server connect to `es-01`–`es-03` (never to the
dedicated master `es-04`) with the CA on `es-01`, Fleet is set up in Kibana,
and the agents enroll through `fleet-01`.

## How the roles find each other

There is no role dependency between them, and no shared role: each role reads
the others' inventory groups and host variables. What it reads, and how to
override it for a component that is not in the inventory:

| Needed by | What | Derived from | Override |
| --- | --- | --- | --- |
| kibana, logstash, fleetserver | Elasticsearch URLs | every host of `elasticsearch_cluster` that is not a dedicated master: `https://<elasticsearch_publish_host>:<elasticsearch_http_port>` | `elastic_elasticsearch_hosts`, or `<role>_elasticsearch_hosts` |
| all | The CA host, which holds the CA and every issued certificate | the first master-eligible host of `elasticsearch_cluster` | `elastic_ca_host`, or `<role>_ca_host` |
| kibana, fleetserver, logstash | Their own certificate | issued by the `elasticsearch` role for every host of their group | `<role>_tls_certificate_source: file` |
| kibana, logstash, fleetserver, elastic_agent | The CA certificate to trust | read from the CA host | `elastic_ca_certificate_file` (a file on the control node) |
| fleetserver, elastic_agent | Kibana's URL | the first host of `kibana`: `https://<kibana_publish_host>:<kibana_port>` | `elastic_kibana_url`, or `<role>_kibana_url` |
| fleetserver | Every Fleet Server URL | every host of `fleet_server` | `fleetserver_urls` (e.g. a load balancer) |
| elastic_agent | The Fleet Server to enroll with | the first host of `fleet_server` | `elastic_agent_fleet_url` |

Group names themselves can be changed with `elastic_elasticsearch_group`,
`elastic_kibana_group` and `elastic_fleet_server_group`; the playbooks use the
default names.

Each host's publish address — `elasticsearch_publish_host`,
`kibana_publish_host`, `fleetserver_publish_host` — defaults to `ansible_host`,
then to the inventory name. **Set these in inventory, never in a play's
`vars`**: the other roles read them from `hostvars`, which only holds what the
inventory says.

### The central variables

Every role's own variable defaults to the central one, so you set the central
one once and override per component only where you need to.

| Central variable | Read by | Default |
| --- | --- | --- |
| `elastic_version` | `elasticsearch_version`, `kibana_version`, `logstash_version`, `fleetserver_version`, `elastic_agent_version` | `9.5.7` |
| `elastic_upgrade_enabled` | every `<role>_upgrade_enabled` | `false` |
| `elastic_superuser_password` | `elasticsearch_elastic_password`, and the admin password of kibana, fleetserver and elastic_agent | none: required |
| `elastic_elasticsearch_group` | every role | `elasticsearch_cluster` |
| `elastic_elasticsearch_hosts` | kibana, logstash, fleetserver | from the inventory |
| `elastic_kibana_group` / `elastic_kibana_url` | fleetserver, elastic_agent | `kibana` / from the inventory |
| `elastic_fleet_server_group` | fleetserver, elastic_agent | `fleet_server` |
| `elastic_fleet_server_policy_id` | elastic_agent | `fleet-server-policy` |
| `elastic_tls_certificate_source` | elasticsearch, kibana, fleetserver | `internal-ca` |
| `elastic_ca_host` / `elastic_ca_dir` | every role | first master-eligible node / `/etc/elastic-ca` |
| `elastic_ca_certificate_file` | every role | `""` |
| `elastic_no_log` | every `<role>_no_log` | `true` |
| `elastic_upgrade_agent_batch` | `playbooks/elastic-upgrade.yml` | `25%` |

### Elasticsearch outside the inventory

Every role works against an Elasticsearch it did not build:

```yaml
elastic_elasticsearch_hosts:
  - "https://es01.example.com:9200"
  - "https://es02.example.com:9200"
elastic_ca_certificate_file: files/elastic-ca.crt
elastic_kibana_url: "https://kibana.example.com:5601"
elastic_tls_certificate_source: file   # Kibana and Fleet Server then need their own certificate files
```

## Security

Secure by default, with nothing to switch on:

- **TLS everywhere**: Elasticsearch HTTP and transport (full verification),
  Kibana, Fleet Server; Logstash and the agents verify what they connect to.
  Plain `http://` URLs are refused.
- **One certificate authority: the `elasticsearch` role.** It creates the CA
  on the CA host — whose key never leaves it — and issues every certificate of
  the stack there: the Elasticsearch nodes', and one for every host of the
  `kibana`, `fleet_server` and `logstash` groups, into the store
  `/etc/elastic-ca/issued/<host>/<component>.{key,crt}`. The other roles only
  consume: they copy their host's files and issue nothing. Each role also
  takes external certificates instead, with `<role>_tls_certificate_source:
  file`, so the internal CA and your own CA can be mixed per component.
- **Least privilege**: no component logs in as `elastic`. Kibana and Fleet
  Server use per-host service account tokens; Logstash a user with only the
  `logstash_writer` role; agents a policy's enrollment token. `elastic` is
  only used by the roles, for the administrative API calls, and never stored on
  a host.
- **No default passwords**: placeholders (`ChangeMe`, `ChangeMe123!`) and
  short passwords are refused. Every secret comes from Ansible Vault.
- **No secrets in output**: every task that handles a password, token or key
  hides its output (`*_no_log`, default `true`), and no report shows one.
  Secrets live in keystores (Elasticsearch, Kibana, Logstash) or root-only
  files, never in a configuration file.
- **No unnecessary ports**: Elasticsearch's transport port is open to the
  cluster's own nodes only; Logstash opens only `logstash_firewall_ports`;
  Logstash's API listens on loopback. Narrow `*_firewall_sources` to your
  networks.
- **No uncontrolled upgrades**: every package is pinned and held; a normal run
  refuses to upgrade or downgrade.

## Versions and compatibility

Elastic's packages carry the stack release as their version, from one APT or
RPM repository per major release
(`https://artifacts.elastic.co/packages/9.x/{apt,yum}`):

| Component | Package | Pinned as (Ubuntu / EL) |
| --- | --- | --- |
| Elasticsearch | `elasticsearch` | `elasticsearch=9.5.7` / `elasticsearch-9.5.7` |
| Kibana | `kibana` | `kibana=9.5.7` / `kibana-9.5.7` |
| Logstash | `logstash` | `logstash=1:9.5.7-*` (the Debian package has an epoch) / `logstash-9.5.7` |
| Fleet Server, Elastic Agent | `elastic-agent` | `elastic-agent=9.5.7` / `elastic-agent-9.5.7` |

You only ever write `9.5.7`. Each package is held (`dpkg` hold,
`dnf versionlock`) so nothing else upgrades it, and every role checks the
release that is actually installed, and the one that actually runs.

What each role checks against the running stack, before it installs anything,
following [Elastic's compatibility rules](https://www.elastic.co/docs/deploy-manage/upgrade/prepare-to-upgrade):

| Component | Has to be |
| --- | --- |
| Kibana | the same major and minor release as Elasticsearch, and not newer |
| Logstash | the same major release as Elasticsearch, and not newer |
| Fleet Server | the same major release as Elasticsearch, and not newer than Elasticsearch or Kibana |
| Elastic Agent | not newer than the oldest online Fleet Server, or Kibana |
| Elasticsearch, across a major | from 8.18 to 9.0, from 8.19 to any later 9.x, one major at a time |

## Upgrades

```bash
# 1. Raise elastic_version in inventory. 2. See what would happen:
ansible-playbook -i inventories/lab-elastic/hosts.yml playbooks/elastic-upgrade.yml --check

# 3. Upgrade:
ansible-playbook -i inventories/lab-elastic/hosts.yml playbooks/elastic-upgrade.yml \
  -e elastic_upgrade_enabled=true
```

Before anything is touched, **the compatibility check** — on the running
cluster, also in check mode, and required by every component's upgrade:

- the target releases of the whole stack fit each other (the table above);
- every node may go from its release to the target: no downgrade, one major
  release at a time, from the minimum Elastic supports;
- the cluster is green (or yellow only mid-upgrade, on mixed releases);
- for a new major release, what Kibana's Upgrade Assistant checks: no critical
  deprecation (`GET _migration/deprecations`), no system index to migrate
  (`GET _migration/system_features`), and Kibana ready
  (`/api/upgrade_assistant/status`).

It prints a compatibility report, and a failure stops the upgrade before it
starts. Then the order, which is Elastic's:

1. **Elasticsearch**, one node at a time: data tiers first (frozen, cold, warm,
   hot, other data), then the remaining nodes that are not master-eligible,
   master-eligible nodes last. Before each node: green (or yellow only because
   of mixed releases mid-upgrade), complete, enough disk, a master quorum
   without it. Replica allocation is set to `primaries` while the node is down
   and reset afterwards, and the next node waits for the cluster to recover.
2. **Kibana**: every instance stopped, then each upgraded and checked.
3. **Fleet Server**, one at a time.
4. **Logstash**, one at a time.
5. **Elastic Agent**, in batches of `elastic_upgrade_agent_batch`.

Each component's preflight asks the running stack again, so nothing is ever
upgraded past what the components it depends on already run. The first error
stops the whole run; run it again after fixing the cause, and hosts already
upgraded are skipped. The run ends with a list of every host: `UPGRADED`,
`UNCHANGED`, or `PLANNED` in check mode.

A dry run (`--check`) prints, per host, the release it has and the release it
would get, and changes nothing.

## Reports

Every role ends with a report per host in the same layout — installation status
(`INSTALLED`, `UPGRADED`, `UNCHANGED`), whether its checks `PASSED` or `FAILED`
and why, version, URLs, TLS and authentication — and `playbooks/elastic-stack.yml`
ends with one line per host and component:

```text
====================================================
ELASTIC STACK REPORT
====================================================
Host | Component | Status | Checks | Version | URL
es-01 | Elasticsearch  | INSTALLED | PASSED | 9.5.7 | https://10.10.80.11:9200
kibana-01 | Kibana         | INSTALLED | PASSED | 9.5.7 | https://10.10.80.21:5601
logstash-01 | Logstash       | INSTALLED | PASSED | 9.5.7 | http://127.0.0.1:9600
fleet-01 | Fleet Server   | INSTALLED | PASSED | 9.5.7 | https://10.10.80.41:8220
web-01 | Elastic Agent  | INSTALLED | PASSED | 9.5.7 | https://10.10.80.41:8220
====================================================
```

No report ever contains a password, token, enrollment token or key.

## Testing

| Level | Where | Runs in | What |
| --- | --- | --- | --- |
| Unit | `roles/<role>/molecule/unit` | the control node | What each role derives from an inventory, what it renders, and the configurations it has to refuse. Runs in CI on every pull request. |
| Role | `roles/<role>/molecule/default` | containers with systemd: Rocky Linux 9, Ubuntu 26.04 | Fast, real role tests against the components each role needs, built by their own roles: install, idempotence (a second converge that changes nothing), the compatibility check and an upgrade, failure cases, and checks from outside after a restart. |
| Cluster | `roles/elasticsearch/molecule/cluster` | VMs: Rocky Linux 9, Ubuntu 26.04 | What only a real cluster shows: five nodes with every kind of node role and a working firewall, discovery and master election over the network, a node joining the running cluster later, shard allocation of real data over nodes, and a rolling upgrade. |
| End to end | `roles/elasticsearch/molecule/stack` | VMs: Rocky Linux 9, Ubuntu 26.04 | The playbooks themselves — `elastic-stack.yml`, then `elastic-upgrade.yml` as a dry run and for real — on a full stack. |

Containers are used where they are faithful — packages, certificates, systemd
services, the APIs — and VMs where they are not: a container shares its host's
kernel, so it cannot reboot, has no firewall, cannot set `vm.max_map_count`
(the role checks the host's instead), and several containers on one host do
not show what a cluster over real machines does.

CI ([`.github/workflows/elastic-stack.yml`](../.github/workflows/elastic-stack.yml))
runs lint, the playbooks' syntax and the unit scenarios, one job per role, and
fails the collection when any of them fails. The container and VM scenarios
run locally: they download several gigabytes of packages, and GitHub's runners
offer no VirtualBox.

```bash
pip install molecule "molecule-plugins[docker,vagrant]" docker python-vagrant
ansible-galaxy collection install -r requirements.yml

cd roles/<role>
molecule test -s unit
molecule test                 # containers; needs Docker

cd roles/elasticsearch        # VMs; need Vagrant and VirtualBox
export ANSIBLE_LIBRARY="$(python3 -c 'import molecule_plugins, os; print(os.path.join(os.path.dirname(molecule_plugins.__file__), "vagrant", "modules"))')"
molecule test -s cluster
molecule test -s stack
```

Known limits of the test environment:

- RHEL 9/10, AlmaLinux and Rocky Linux 10 and Ubuntu 24.04 are supported but
  not in the scenarios, which test Rocky Linux 9 and Ubuntu 26.04: the same
  packages, the same package managers.
- Machines are smaller than production (heaps of 512 MB–1 GB, two CPUs), so
  the scenarios wait longer than the defaults do.
- Every machine reaches `artifacts.elastic.co`; an air-gapped installation
  needs the repository URLs pointed at a mirror.
- Fleet's System integration is downloaded from Elastic's package registry by
  Kibana during the `elastic_agent` scenario.
