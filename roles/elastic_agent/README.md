Elastic Agent
=============

Installs Elastic Agent from Elastic's own package repository at a pinned
release, holds it there, and enrolls it into Fleet through the Fleet Server
the [`fleetserver`](../fleetserver) role set up. Fleet then manages what the
agent collects, through its agent policy, which the role creates when it does
not exist yet — with the System integration, so a new agent sends its host's
logs and metrics straight away. Ends by checking that Fleet sees the agent
online.

| Playbook | Does |
| --- | --- |
| [`playbooks/elastic-agent.yml`](../../playbooks/elastic-agent.yml) | Installs and enrolls the agents in the `elastic_agent` group |
| [`playbooks/elastic-stack.yml`](../../playbooks/elastic-stack.yml) | The whole Elastic Stack, the agents last |
| [`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) | Upgrades the agents last, in batches |

Requirements
------------

- Ubuntu 24.04 or 26.04, or RHEL, Rocky Linux or AlmaLinux 9 or 10.
- An online Fleet Server not older than the agent, and Kibana.
- An account with Fleet's `all` privilege in Kibana:
  `elastic_agent_kibana_username` and `_password`, by default `elastic` and the
  stack-wide `elastic_superuser_password`. Used for the Fleet API only, never
  written to the host.
- The collections in [`requirements.yml`](requirements.yml).

Enrollment
----------

With nothing set, the agent enrolls with the first host of the `fleet_server`
group, through the Kibana in the `kibana` group, trusting the CA on the first
master-eligible node of `elasticsearch_cluster`. Once enrolled, it learns every
Fleet Server URL from Fleet.

```yaml
elastic_agent_policy_id: web-servers
elastic_agent_policy_name: Web servers
elastic_agent_tags: [web, production]
```

- **The policy** is created through the Fleet API when it does not exist, with
  the agent's own monitoring and the System integration
  (`elastic_agent_policy_system_integration`). An existing policy is left
  alone: integrations are added to it in Fleet. Set
  `elastic_agent_policy_create: false` to only ever enroll with an existing one.
- **The enrollment token** is the policy's active token, read from Fleet — or
  `elastic_agent_enrollment_token` from Ansible Vault, when the role should not
  read tokens. `elastic-agent enroll` only takes it on its command line, so the
  task hides its output; an enrollment token only allows enrolling, and Fleet
  can revoke it.
- **Enrolled already**: nothing happens, unless `elastic_agent_force_enroll` is
  set — for one run, to move the agent to another policy. Enrolling twice leaves
  a stale agent in Fleet.

Fleet Server installation versus enrollment
-------------------------------------------

| | `fleetserver` | `elastic_agent` |
| --- | --- | --- |
| Runs | the Fleet Server integration | what its policy says |
| Enrolls with | a service account token, through Elasticsearch | an enrollment token, through a Fleet Server |
| Sets up in Kibana | Fleet Server hosts, output, Fleet Server policy | its own agent policy, when missing |
| Listens on | 8220 | nothing |

Pinning and upgrades
--------------------

```yaml
elastic_version: "9.5.7"          # the whole stack, or:
elastic_agent_version: "9.5.7"    # the agents alone
```

One exact release, held with `dpkg` hold or `dnf versionlock`. Before it
installs anything, the role asks Fleet for the online Fleet Servers and refuses
an agent newer than the oldest of them, or than Kibana.
[`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) upgrades
the agents last, through the package (Fleet cannot upgrade a package
installation), in batches of `elastic_upgrade_agent_batch` (default 25 %).

Role variables
--------------

All of them, with their defaults, are in [`defaults/main.yml`](defaults/main.yml).

| Variable | Default | |
| --- | --- | --- |
| `elastic_agent_version` | `elastic_version`, else `9.5.7` | The exact release |
| `elastic_agent_package_hold` | `true` | |
| `elastic_agent_upgrade_enabled` | `elastic_upgrade_enabled`, else `false` | |
| `elastic_agent_fleet_server_group` / `elastic_agent_fleet_url` | `fleet_server` / from the inventory | |
| `elastic_agent_fleet_server_policy_id` | `fleet-server-policy` | Never enrolled with |
| `elastic_agent_policy_id` / `_name` / `_namespace` | `ansible-agent-policy` | |
| `elastic_agent_policy_create` / `_system_integration` | `true` / `true` | |
| `elastic_agent_enrollment_token` | `""`: read from Fleet | |
| `elastic_agent_tags` | `[]` | |
| `elastic_agent_force_enroll` | `false` | |
| `elastic_agent_kibana_group` / `elastic_agent_kibana_url` | `kibana` / from the inventory | |
| `elastic_agent_kibana_username` / `_password` | `elastic` / `elastic_superuser_password` | **Required**, from Vault |
| `elastic_agent_ca_host`, `elastic_agent_elasticsearch_ca_certificate_file` | first master-eligible node / `""` | |
| `elastic_agent_validate_retries` / `_delay` | `60` / `5` | |
| `elastic_agent_no_log` | `true` | |

Example playbook
----------------

```yaml
- name: Install and enroll Elastic Agent
  hosts: elastic_agent
  gather_facts: true
  roles:
    - role: redhatguru.general.elastic_agent
```

The report
----------

```text
====================================================
ELASTIC AGENT DEPLOYMENT REPORT
====================================================
Installation
  Status            : INSTALLED
  Validation        : PASSED
  Host              : web-01
  Version           : 9.5.7
  Package           : elastic-agent, held
Fleet
  Fleet Server URL  : https://10.10.80.41:8220
  Policy            : web-servers
  Enrollment        : online
  Kibana            : https://10.10.80.21:5601
  Enrollment token  : read from Fleet (not shown)
====================================================
```

Testing
-------

| Scenario | What | Platforms |
| --- | --- | --- |
| `unit` | What the role derives from an inventory and 5 configurations it has to refuse. No VM: runs in CI. | the control node |
| `default` | Containers with systemd: Elasticsearch, Kibana and a Fleet Server built by their roles, and two agents — install 9.5.6, idempotence, the compatibility check, an agent upgrade ahead of its Fleet Server that has to be refused, the upgrade of everything in order, then a restart, the agents in Fleet, and their system metrics in Elasticsearch. | Rocky Linux 9, Ubuntu 26.04 |

```bash
cd roles/elastic_agent
molecule test -s unit
molecule test           # containers, ~25 minutes; needs Docker
```

Troubleshooting
---------------

- **"none is online"** in the preflight: no Fleet Server is online in Fleet.
  Run the `fleetserver` role first.
- **The agent enrolls but stays unhealthy.** `sudo elastic-agent status --output full`.
  An output error usually means the output in *Fleet → Settings* does not
  trust the cluster's CA; the `fleetserver` role sets it.
- **No data.** The policy needs an integration: the System integration is only
  added to a policy the role created.

License
-------

GPL-2.0-or-later
