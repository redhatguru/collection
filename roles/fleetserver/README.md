Fleetserver
===========

Installs a Fleet Server: Elastic Agent from Elastic's own package repository
at a pinned release, held there, enrolled as a Fleet Server. The role does
Fleet's own setup in Kibana through its API — the Fleet Server URLs agents
are given, the Elasticsearch output they send data to with the CA to trust,
and the Fleet Server policy — so there is nothing to click in Kibana first.
It authenticates with a service account token that never appears in any
output, and ends by checking that Fleet sees the Fleet Server online.

Ordinary agents are the [`elastic_agent`](../elastic_agent) role: they enroll
*into* this Fleet Server with an enrollment token, where a Fleet Server enrolls
itself with a service token.

| Playbook | Does |
| --- | --- |
| [`playbooks/fleetserver.yml`](../../playbooks/fleetserver.yml) | Sets up Fleet and the Fleet Servers in the `fleet_server` group |
| [`playbooks/elastic-stack.yml`](../../playbooks/elastic-stack.yml) | The whole Elastic Stack |
| [`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) | Upgrades the Fleet Servers after Elasticsearch and Kibana |

Requirements
------------

- Ubuntu 24.04 or 26.04, or RHEL, Rocky Linux or AlmaLinux 9 or 10.
- A running Elasticsearch and Kibana, neither older than the Fleet Server.
  Kibana needs `kibana_encrypted_saved_objects_key`, which the `kibana` role
  always sets: Fleet keeps its secrets in encrypted saved objects.
- An account with Fleet's `all` privilege in Kibana and the
  `manage_service_account` cluster privilege: `fleetserver_admin_username` and
  `_password`, by default `elastic` and the stack-wide `elastic_superuser_password`.
  It is used for the API calls only and never written to the host.
- The collections in [`requirements.yml`](requirements.yml).

What the role does, in order
----------------------------

1. **Preflight.** Logs in to Elasticsearch and Kibana with the admin account,
   trusting only the cluster's CA, and refuses a Fleet Server newer than
   either of them.
2. **Package.** `elastic-agent` at the pinned release, held.
3. **TLS.** The CA, and the certificate the `elasticsearch` role issued for
   this host into the CA host's store — that role is the stack's certificate
   authority, this one issues nothing. It names the host's inventory name,
   `fleetserver_publish_host` and `fleetserver_tls_extra_sans` (a load
   balancer's name, say), read from the inventory. With
   `fleetserver_tls_certificate_source: file`, your own certificate instead.
4. **Fleet in Kibana**, once per run, each object only written when it differs:
   - **Fleet Server hosts** `fleetserver_fleet_server_host_id`: the URL of
     every host in the `fleet_server` group (or `fleetserver_urls`, e.g. a load
     balancer), as the default. This is how agents find every Fleet Server.
   - **The output** `fleet-default-output`: every Elasticsearch URL that is not
     a dedicated master, and the CA certificate, so every agent trusts the
     cluster.
   - **The policy** `fleetserver_policy_id`, with the Fleet Server integration
     and the agent's own monitoring, created when it does not exist.
5. **Service token.** A token for the `elastic/fleet-server` service account,
   one per host (`fleet-server-<host>`), kept in a root-only file. Every run
   checks that Elasticsearch still accepts it; a new one is only created when
   it does not.
6. **Enrollment.** `elastic-agent enroll` with the `--fleet-server-*` options,
   the way Elastic documents it for an agent installed from a package. The
   token is passed as a file (`--fleet-server-service-token-path`), so it never
   appears on a command line or in Ansible's output. Skipped when the agent is
   enrolled already, unless `fleetserver_force_enroll` is set or the token had
   to be replaced.
7. **Checks.** Fleet Server's own `/api/status` is `HEALTHY` on the URL agents
   are given; the agent reports itself and its Fleet connection healthy; and
   Fleet lists the host as an online agent on the pinned release.

### Manual steps

None for a standard installation. What Elastic's guide has you do under
*Fleet → Settings* and *Fleet → Agents → Add Fleet Server* is what step 4 does.
Two things the role leaves to you, in Kibana:

- **Other outputs**, such as Logstash or a remote Elasticsearch, and making
  one of them the default.
- **Integrations** on the Fleet Server policy beyond Fleet Server itself.

Changes you make there are kept: the role only rewrites the Fleet Server hosts
entry, the default output's hosts and CA, and the policy's existence.

Pinning and upgrades
--------------------

```yaml
elastic_version: "9.5.7"        # the whole stack, or:
fleetserver_version: "9.5.7"    # the Fleet Servers alone
```

One exact release, held with `dpkg` hold or `dnf versionlock`. An agent
installed from a package is upgraded through the package, not through Fleet.
[`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) does so
after Elasticsearch and Kibana and before the agents, one Fleet Server at a
time, restarting the agent afterwards as Elastic requires for package
installations. With `--check`, it only prints what it would do.

Role variables
--------------

All of them, with their defaults, are in [`defaults/main.yml`](defaults/main.yml).

| Variable | Default | |
| --- | --- | --- |
| `fleetserver_version` | `elastic_version`, else `9.5.7` | Elastic Agent's exact release |
| `fleetserver_package_hold` | `true` | |
| `fleetserver_upgrade_enabled` | `elastic_upgrade_enabled`, else `false` | |
| `fleetserver_group` | `elastic_fleet_server_group`, else `fleet_server` | |
| `fleetserver_port` | `8220` | |
| `fleetserver_publish_host` | `ansible_host`, else the inventory name | |
| `fleetserver_urls` | `[]`: one per host of the group | e.g. a load balancer |
| `fleetserver_fleet_server_host_id` / `_name` | `ansible-fleet-server-hosts` | |
| `fleetserver_policy_id` / `_name` / `_namespace` | `fleet-server-policy` | |
| `fleetserver_output_id` | `fleet-default-output` | |
| `fleetserver_force_enroll` | `false` | |
| `fleetserver_elasticsearch_group` / `_hosts` | from the inventory | |
| `fleetserver_kibana_group` / `fleetserver_kibana_url` | `kibana` / from the inventory | |
| `fleetserver_admin_username` / `_password` | `elastic` / `elastic_superuser_password` | **Required**, from Vault |
| `fleetserver_tls_certificate_source` | `internal-ca` | Issued by the `elasticsearch` role; or `file` |
| `fleetserver_tls_extra_sans` | `[]` | More names for the certificate, set in inventory |
| `fleetserver_tls_certificate_file`, `_key_file`, `_ca_certificate_file` | `""` | `file` source; the CA is what agents trust |
| `fleetserver_ca_host`, `fleetserver_elasticsearch_ca_certificate_file` | first master-eligible node / `""` | |
| `fleetserver_firewall_enabled` / `_sources` | `true` / `["0.0.0.0/0"]` | Every agent has to reach 8220 |
| `fleetserver_validate_retries` / `_delay` | `60` / `5` | |
| `fleetserver_no_log` | `true` | |

Kibana is assumed to present a certificate from the same CA as Elasticsearch
(as the `kibana` role does) or a publicly trusted one.

Example playbook
----------------

```yaml
- name: Install and configure Fleet Server
  hosts: fleet_server
  gather_facts: true
  roles:
    - role: redhatguru.general.fleetserver
```

The report
----------

```text
====================================================
FLEET SERVER DEPLOYMENT REPORT
====================================================
Installation
  Status            : INSTALLED
  Validation        : PASSED
  Host              : fleet-01
  Version           : 9.5.7 (Elastic Agent)
  Package           : elastic-agent, held
Fleet
  Fleet Server URL  : https://10.10.80.41:8220
  URLs for agents   : https://10.10.80.41:8220
  Fleet status      : HEALTHY
  Enrollment        : online, policy fleet-server-policy
  Kibana            : https://10.10.80.21:5601
Connectivity
  Elasticsearch     : https://10.10.80.11:9200, https://10.10.80.12:9200, https://10.10.80.13:9200
  TLS               : enabled, internal CA on es-01
  Authentication    : service account elastic/fleet-server, token fleet-server-fleet-01
  Firewall          : managed
====================================================
```

Testing
-------

| Scenario | What | Platforms |
| --- | --- | --- |
| `unit` | What the role derives from an inventory (every Fleet Server's URL, a load balancer instead) and 7 configurations it has to refuse. No VM: runs in CI. | the control node |
| `default` | Containers with systemd: Elasticsearch and Kibana built by their roles, and two Fleet Servers — install 9.5.6, idempotence (no second enrollment, no change in Fleet), the compatibility check and the upgrade in Elastic's order, then a restart and checks from each host and from Fleet. | Rocky Linux 9, Ubuntu 26.04 |

```bash
cd roles/fleetserver
molecule test -s unit
molecule test           # containers, ~25 minutes; needs Docker
```

Troubleshooting
---------------

- **The enrollment hangs or fails.** `journalctl -u elastic-agent` and
  `sudo elastic-agent status --output full`. Fleet Server has to reach the
  first Elasticsearch URL with the CA in `/etc/elastic-agent/certs`.
- **Fleet shows the Fleet Server offline.** Agents reach it on the URL in
  *Fleet → Settings → Fleet Server hosts*; that address has to be in its
  certificate (`fleetserver_tls_extra_sans` for a load balancer's name).
- **To enroll again** (for another policy, or after removing the agent from
  Fleet), set `fleetserver_force_enroll: true` for one run.
- **A second agent for the same host in Fleet** comes from enrolling twice.
  Unenroll the stale one in Kibana.

License
-------

GPL-2.0-or-later
