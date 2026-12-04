Logstash
========

Installs Logstash from Elastic's own package repository at a pinned release and
holds it there, writing to the Elasticsearch cluster in the inventory or to one
given by URL, as a dedicated user — never a superuser. Manages plugins and any
number of pipelines. Every pipeline is checked by Logstash itself before it is
used, so a broken pipeline never reaches the running Logstash, and Logstash is
only restarted when something actually changed.

| Playbook | Does |
| --- | --- |
| [`playbooks/logstash.yml`](../../playbooks/logstash.yml) | Installs and configures Logstash on the `logstash` group |
| [`playbooks/elastic-stack.yml`](../../playbooks/elastic-stack.yml) | The whole Elastic Stack |
| [`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) | Upgrades Logstash after Elasticsearch, Kibana and Fleet Server |

Note that this role installs Logstash only. Kibana is the `kibana` role.

Requirements
------------

- Ubuntu 24.04 or 26.04, or RHEL, Rocky Linux or AlmaLinux 9 or 10.
- A running Elasticsearch of the same major release, not older than Logstash.
- A user for Logstash with the `logstash_writer` role. The `elasticsearch` role
  creates the role, and the user when you add it to `elasticsearch_users`:

  ```yaml
  elasticsearch_users:
    - username: logstash_internal
      password: "{{ vault_logstash_internal_password }}"
      roles: [logstash_writer]
  ```

- The collections in [`requirements.yml`](requirements.yml): `community.general`
  and `ansible.posix`.

Elasticsearch
-------------

With nothing set, the role reads the `elasticsearch_cluster` group, exactly as
the `kibana` role does: every node that is not a dedicated master, and the CA
from the first master-eligible node. For an Elasticsearch elsewhere:

```yaml
logstash_elasticsearch_hosts:
  - "https://es01.example.com:9200"
  - "https://es02.example.com:9200"
logstash_elasticsearch_ca_certificate_file: files/elastic-ca.crt
logstash_elasticsearch_username: logstash_internal
logstash_elasticsearch_password: "{{ vault_logstash_internal_password }}"
```

The password goes into Logstash's keystore as `LOGSTASH_ELASTICSEARCH_PASSWORD`,
and pipelines refer to it as `${LOGSTASH_ELASTICSEARCH_PASSWORD}`: it is never
in a pipeline file. Logstash encrypts the keystore even without a keystore
password, and a password would only move the secret into
`/etc/sysconfig/logstash`, so there is none; the file is readable by the
`logstash` user alone (`logstash:root`, `0600`), as Elastic advises.

Before installing, the role logs in to the cluster as that user, which proves
the user exists and the password is right, and checks the cluster's release.

Inputs: switched on and off
---------------------------

Two ready-made inputs, each a pipeline of its own that writes to the cluster
through the role's ready-made output:

```yaml
logstash_beats_enabled: true     # Elastic Agent and Beats, on logstash_beats_port (5044)
logstash_syslog_enabled: false   # syslog over TCP and UDP, on logstash_syslog_port (5514)
```

| Switch | Pipeline | Port | TLS |
| --- | --- | --- | --- |
| `logstash_beats_enabled` (default `true`) | `elastic-agent`: the `elastic_agent` input, which takes both Elastic Agent (Fleet's Logstash output) and Beats | `logstash_beats_port`, TCP | on by default (`logstash_beats_ssl_enabled`) |
| `logstash_syslog_enabled` (default `false`) | `syslog`: the `syslog` input | `logstash_syslog_port`, TCP and UDP | — |

Switching one on adds its pipeline and opens its port; switching it off
removes the pipeline and closes the port again. Logstash runs as an
unprivileged user, so both ports are above 1023: point devices at 5514, or
forward 514 to it.

**TLS on the Elastic Agent and Beats input** uses the certificate the
`elasticsearch` role issued for this host — that role is the stack's
certificate authority and issues one for every host of the `logstash` group;
this role only copies it from the CA host's store. Its names are the inventory
name, `logstash_publish_host` and `logstash_tls_extra_sans`, read from the
inventory. Senders need the CA (`/etc/elastic-ca/ca.crt` on the CA host). With
`logstash_beats_ssl_client_authentication: required`, they also need a client
certificate from it. `logstash_tls_certificate_source: file` takes your own
certificate instead.

In Fleet, an agent sends to Logstash through a Logstash output (*Fleet →
Settings → Outputs*), with this host's address and port, and the CA under
*Server SSL certificate authorities*. Creating that output is left to you:
Fleet asks for it per agent policy.

Your own pipelines
------------------

```yaml
logstash_pipelines:
  - id: nginx
    workers: 2
    config: |
      input { file { path => "/var/log/nginx/access.log" } }
      output {
        {{ logstash_elasticsearch_output | indent(2) }}
      }
  - id: old-pipeline
    state: absent
```

Next to the ready-made ones, any number of your own. Each pipeline is one file
in `/etc/logstash/conf.d/<id>.conf` and one entry in `pipelines.yml`. `config`
is rendered with Jinja, and `{{ logstash_elasticsearch_output }}` is the role's
ready-made output: every Elasticsearch URL, Logstash's user, the keystore
reference for its password, and TLS with full verification against the
cluster's CA. Without an `index`, it writes to the `logs-generic-default` data
stream. `workers`, `batch_size`, `batch_delay` and `queue_type` set the
`pipeline.*` settings of the same name, and `settings` any other
`pipelines.yml` setting. The ids `elastic-agent` and `syslog` belong to the
ready-made pipelines.

**Adding or changing** a pipeline — yours or a ready-made one — renders it into
a staging directory first, where `logstash --config.test_and_exit` checks it as
the `logstash` user. Only a pipeline that passes is copied into `conf.d`, and
only then is Logstash restarted. A pipeline that fails stops the run with
Logstash's own error, and the running Logstash keeps the previous version.

**Removing** one of your pipelines takes `state: absent`. A pipeline merely left
out of the list is left alone, so a list that is wrong by accident cannot take a
pipeline down.

Open your own inputs' ports with `logstash_firewall_ports`; nothing else is
opened.

Plugins
-------

```yaml
logstash_plugins:
  - logstash-filter-translate
  - name: logstash-input-jdbc
    state: absent
```

Installed with `logstash-plugin` when missing, removed when asked, and
installed again for a new release during an upgrade.

Pinning and upgrades
--------------------

```yaml
elastic_version: "9.5.7"     # the whole stack, or:
logstash_version: "9.5.7"    # Logstash alone
```

One exact release, held with `dpkg` hold or `dnf versionlock`. The Debian
package's version carries an epoch (`1:9.5.7-1`); the role pins it as
`logstash=1:9.5.7-*`, so you only ever write `9.5.7`. A normal run refuses a
host whose installed release differs, and a downgrade always.

Logstash has to be on the same major release as Elasticsearch and not newer.
[`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) upgrades
it after Elasticsearch, Kibana and Fleet Server, one host at a time so the
others keep taking events: stop (which drains the pipelines), package, plugins,
start, and the same checks as a normal run. With `--check`, it only prints what
it would do.

Role variables
--------------

All of them, with their defaults, are in [`defaults/main.yml`](defaults/main.yml).

| Variable | Default | |
| --- | --- | --- |
| `logstash_version` | `elastic_version`, else `9.5.7` | The exact release |
| `logstash_package_hold` | `true` | |
| `logstash_upgrade_enabled` | `elastic_upgrade_enabled`, else `false` | |
| `logstash_node_name` | the inventory name | |
| `logstash_heap_size` | `1g` | Elastic recommends 4–8 GB in production |
| `logstash_api_host` / `_port` | `127.0.0.1` / `9600` | The monitoring API; loopback only |
| `logstash_settings` | `{}` | Anything else for `logstash.yml` |
| `logstash_plugins` | `[]` | |
| `logstash_beats_enabled` / `_port` | `true` / `5044` | The Elastic Agent and Beats input |
| `logstash_beats_ssl_enabled` / `_ssl_client_authentication` | `true` / `none` | TLS on that input |
| `logstash_syslog_enabled` / `_port` | `false` / `5514` | The syslog input, TCP and UDP |
| `logstash_pipelines` | `[]` | Your own pipelines |
| `logstash_tls_certificate_source` | `internal-ca` | Issued by the `elasticsearch` role; or `file` |
| `logstash_publish_host` / `logstash_tls_extra_sans` | `ansible_host` / `[]` | Names in the certificate, set in inventory |
| `logstash_elasticsearch_group` | `elastic_elasticsearch_group`, else `elasticsearch_cluster` | |
| `logstash_elasticsearch_hosts` | `elastic_elasticsearch_hosts`, else from the inventory | |
| `logstash_elasticsearch_username` / `_password` | `logstash_internal` / placeholder | **Password required**, from Vault |
| `logstash_ca_host`, `logstash_elasticsearch_ca_certificate_file` | first master-eligible node / `""` | |
| `logstash_firewall_enabled` / `_ports` / `_sources` | `true` / `[]` / `["0.0.0.0/0"]` | `_ports` for your own inputs |
| `logstash_validate_retries` / `_delay` | `36` / `5` | |
| `logstash_no_log` | `true` | |

Example playbook
----------------

```yaml
- name: Install and configure Logstash
  hosts: logstash
  gather_facts: true
  roles:
    - role: redhatguru.general.logstash
```

The report
----------

```text
====================================================
LOGSTASH DEPLOYMENT REPORT
====================================================
Installation
  Status            : INSTALLED
  Validation        : PASSED
  Host              : logstash-01
  Version           : 9.5.7
  Package           : logstash, held
  Service status    : green
Inputs
  Agent and Beats   : on, port 5044, TLS
  Syslog            : on, port 5514 tcp/udp
Pipelines
  - elastic-agent
  - syslog
  - nginx
  - old-pipeline (removed)
Connectivity
  Elasticsearch     : https://10.10.80.11:9200, https://10.10.80.12:9200, https://10.10.80.13:9200
  User              : logstash_internal (password in the Logstash keystore)
  TLS               : enabled, CA from es-01
  Ports opened      : 5044, 5514
====================================================
```

`PASSED` means: Logstash's API reports the pinned release, a green or yellow
health, and exactly the pipelines in the variables; and every Elasticsearch URL
accepts Logstash's user, which is not a superuser.

Testing
-------

| Scenario | What | Platforms |
| --- | --- | --- |
| `unit` | Inventory derivation, the input switches and their ports, the ready-made output, the rendered `pipelines.yml`, and 12 configurations the role has to refuse. Runs in CI. | the control node |
| `default` | Containers with systemd: one Elasticsearch built by its role and two Logstashes — install 9.5.6 with the Elastic Agent input (its TLS handshake checked against the issued certificate) and a pipeline that writes events, idempotence, syslog switched on and the agent input off, a broken pipeline that has to be refused without touching the running Logstash, the compatibility check and the upgrade in order, then the inputs, pipelines and written documents checked. | Rocky Linux 9, Ubuntu 26.04 |

```bash
cd roles/logstash
molecule test -s unit
molecule test           # containers, ~20 minutes; needs Docker
```

Troubleshooting
---------------

- **"Logstash rejected pipeline …"**: the message carries Logstash's own
  error. Check it by hand on the host with
  `sudo -u logstash /usr/share/logstash/bin/logstash --path.settings /etc/logstash --path.data /var/lib/logstash-config-test/data -t -f /path/to/pipeline.conf`.
- **"has no logstash certificate for …"**: the `elasticsearch` role issues it
  for every host of the `logstash` group. Run `playbooks/elasticsearch.yml`
  (`--tags tls`) after adding the host to the inventory.
- **"Elasticsearch answered 401"** in the preflight: Logstash's user does not
  exist yet or its password differs. Add it to `elasticsearch_users` and run
  the `elasticsearch` role.
- **Events do not arrive.** `journalctl -u logstash`, and
  `curl -s localhost:9600/_node/stats/pipelines?pretty` for each pipeline's
  in/out counts. A 403 from Elasticsearch means the index is not one
  `logstash_writer` may write to: add the privilege in `elasticsearch_roles`.
- **Logstash will not start after a heap change.** The heap has to fit the
  host's memory, with room left for the operating system.

License
-------

GPL-2.0-or-later
