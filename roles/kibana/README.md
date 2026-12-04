Kibana
======

Installs Kibana from Elastic's own package repository at a pinned release and
holds it there, for the Elasticsearch cluster in the inventory or for one
given by URL. Before it installs anything, it asks the cluster whether Kibana
can reach it, with which CA, and which release it runs. Kibana serves HTTPS,
authenticates to Elasticsearch with a service account token instead of a
password, and keeps its secrets in its keystore. Every run ends by checking
Kibana from the outside, and printing a report.

| Playbook | Does |
| --- | --- |
| [`playbooks/kibana.yml`](../../playbooks/kibana.yml) | Installs and configures Kibana on the `kibana` group |
| [`playbooks/elastic-stack.yml`](../../playbooks/elastic-stack.yml) | The whole Elastic Stack, Kibana after Elasticsearch |
| [`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml) | Upgrades Kibana after Elasticsearch |

See [`docs/elastic-stack.md`](../../docs/elastic-stack.md) for how the roles
fit together, and [`inventories/lab-elastic`](../../inventories/lab-elastic)
for a worked example.

Requirements
------------

- Ubuntu 24.04 or 26.04, or RHEL, Rocky Linux or AlmaLinux 9 or 10, reachable
  over SSH by an account that can use `become`.
- A running Elasticsearch of the same major and minor release, not older than
  Kibana — built by the `elasticsearch` role or not.
- The collections in [`requirements.yml`](requirements.yml): `community.crypto`,
  `community.general` and `ansible.posix`.
- No dependency on another role: the `elasticsearch` role's output is found
  through the inventory, not through a role dependency.

Elasticsearch: from the inventory, or given
-------------------------------------------

With nothing set, the role reads the `elasticsearch_cluster` group:

- **URLs**: `https://<elasticsearch_publish_host>:<elasticsearch_http_port>`
  for every node that is not a dedicated master (Elastic advises against
  sending client traffic to those). Coordinating-only nodes are included.
- **CA**: the CA certificate from `kibana_ca_host`, which defaults to the
  first master-eligible node — where the `elasticsearch` role keeps the
  internal CA.

For an Elasticsearch outside the inventory, or to pick the nodes yourself:

```yaml
kibana_elasticsearch_hosts:
  - "https://es01.example.com:9200"
  - "https://es02.example.com:9200"
kibana_elasticsearch_ca_certificate_file: files/elastic-ca.crt   # on the control node
kibana_tls_certificate_source: file
kibana_tls_certificate_file: files/kibana.crt
kibana_tls_key_file: files/kibana.key
kibana_tls_ca_certificate_file: files/elastic-ca.crt
```

Leave `kibana_elasticsearch_ca_certificate_file` empty and have no CA host to
trust the operating system's CAs instead — for a publicly signed cluster.
Plain `http://` URLs are refused.

The stack-wide `elastic_elasticsearch_hosts`, `elastic_ca_host` and
`elastic_ca_certificate_file` set the same for every Elastic role at once.

Authentication
--------------

Kibana never logs in as a user. The role creates a token for the
`elastic/kibana` [service account](https://www.elastic.co/docs/deploy-manage/users-roles/cluster-or-deployment-auth/service-accounts),
one per Kibana host (`kibana-<host>`), and puts it in Kibana's keystore as
`elasticsearch.serviceAccountToken`. A token's value is only ever shown when it
is created, so the role keeps it in a file only root can read, checks every
run that Elasticsearch still accepts it, and creates a new one only when it
does not.

Creating the token takes an account with the `manage_service_account`
privilege: `kibana_elasticsearch_admin_username` and `_password`, which
default to `elastic` and the stack-wide `elastic_superuser_password`. That
account is used for the API calls and is never written to the Kibana host.

People sign in to Kibana with their own Elasticsearch users — create them with
`elasticsearch_users` in the `elasticsearch` role, with the roles they need
(`kibana_admin`, `viewer`, your own).

Secrets
-------

```yaml
kibana_encrypted_saved_objects_key: "{{ vault_kibana_saved_objects_key }}"
kibana_security_encryption_key: "{{ vault_kibana_security_key }}"
kibana_reporting_encryption_key: "{{ vault_kibana_reporting_key }}"
```

At least 32 characters each, from Ansible Vault, the same on every Kibana host,
and never changed: what is encrypted with a key is unreadable without it.
Fleet keeps its secrets in encrypted saved objects, so this one matters even
when nothing else uses it. Placeholders are refused.

They go into the keystore, never into `kibana.yml`. The keystore cannot be
read back, so the role keeps a SHA-256 of each value it wrote in a root-only
file, and rewrites a setting only when its value changed.

TLS
---

Kibana serves HTTPS, always. The `elasticsearch` role is the stack's
certificate authority and issues the certificate: with `internal-ca` (the
default), it has issued a key and certificate for every host of the `kibana`
group into the CA host's store, and this role only copies this host's — it
issues nothing itself. The certificate names the inventory name,
`kibana_publish_host`, `localhost` and `127.0.0.1`, plus
`kibana_tls_extra_sans`; the `elasticsearch` role reads those from the
inventory, so set them there. A Kibana host the store has no certificate for
stops the run and says to run `playbooks/elasticsearch.yml` (`--tags tls`).

With `file`, the certificate, key and CA are your own, from the control node:
external certificates for Kibana alone, while the rest of the stack keeps the
internal CA.

`kibana_public_base_url` (default `https://<kibana_publish_host>:5601`) is
where users reach Kibana; set it to a proxy's URL when there is one.

Pinning and upgrades
--------------------

```yaml
elastic_version: "9.5.7"   # the whole stack, or:
kibana_version: "9.5.7"    # Kibana alone
```

One exact release, from `artifacts.elastic.co/packages/<major>.x`, held with
`dpkg` hold or `dnf versionlock`. A normal run refuses a host whose installed
release differs, and a downgrade always.

Kibana has to run the same major and minor release as Elasticsearch, and may
not be newer: the role asks the running cluster, so Kibana can only be upgraded
once Elasticsearch has been. [`playbooks/elastic-upgrade.yml`](../../playbooks/elastic-upgrade.yml)
does it in that order, with `-e elastic_upgrade_enabled=true`. Elastic requires
every Kibana instance to be stopped before any runs the new release (the new
release migrates the saved objects all of them share), so the role stops all
of them first, then upgrades each and proves it came back. With `--check`, it
only prints what it would do.

Role variables
--------------

All of them, with their defaults, are in [`defaults/main.yml`](defaults/main.yml).

| Variable | Default | |
| --- | --- | --- |
| `kibana_version` | `elastic_version`, else `9.5.7` | The exact release |
| `kibana_package_hold` | `true` | |
| `kibana_upgrade_enabled` | `elastic_upgrade_enabled`, else `false` | Guard on the upgrade |
| `kibana_server_host` / `kibana_port` | `0.0.0.0` / `5601` | |
| `kibana_server_name` | the inventory name | |
| `kibana_publish_host` | `ansible_host`, else the inventory name | |
| `kibana_public_base_url` | `https://<publish host>:5601` | |
| `kibana_settings` | `{}` | Anything else for `kibana.yml` |
| `kibana_elasticsearch_group` | `elastic_elasticsearch_group`, else `elasticsearch_cluster` | |
| `kibana_elasticsearch_hosts` | `elastic_elasticsearch_hosts`, else from the inventory | |
| `kibana_elasticsearch_admin_username` / `_password` | `elastic` / `elastic_superuser_password` | Creates the service token |
| `kibana_service_token_name` | `kibana-<host>` | |
| `kibana_tls_certificate_source` | `internal-ca` | Issued by the `elasticsearch` role; or `file` |
| `kibana_tls_extra_sans` | `[]` | More names for the certificate, set in inventory |
| `kibana_ca_host` / `kibana_ca_dir` | first master-eligible node / `/etc/elastic-ca` | |
| `kibana_tls_*_file`, `kibana_elasticsearch_ca_certificate_file` | `""` | Files on the control node |
| `kibana_encrypted_saved_objects_key`, `kibana_security_encryption_key`, `kibana_reporting_encryption_key` | placeholder | **Required**, from Vault |
| `kibana_firewall_enabled` / `_sources` | `true` / `["0.0.0.0/0"]` | |
| `kibana_validate_retries` / `_delay` | `60` / `10` | |
| `kibana_no_log` | `true` | |

Example playbook
----------------

```yaml
- name: Install and configure Kibana
  hosts: kibana
  gather_facts: true
  roles:
    - role: redhatguru.general.kibana
```

The report
----------

```text
====================================================
KIBANA DEPLOYMENT REPORT
====================================================
Installation
  Status            : INSTALLED
  Validation        : PASSED
  Host              : kibana-01
  Version           : 9.5.7
  Package           : kibana, held
  Service           : available
Connectivity
  Kibana URL        : https://10.10.80.21:5601
  Elasticsearch     : https://10.10.80.11:9200, https://10.10.80.12:9200, https://10.10.80.13:9200
  TLS               : enabled (internal CA on es-01)
  Elasticsearch CA  : from es-01
Security
  Kibana server     : service account elastic/kibana, token kibana-kibana-01
  Secrets           : in the Kibana keystore
  Sign in as        : a user with Kibana privileges (e.g. one from elasticsearch_users)
  Firewall          : managed
====================================================
```

`PASSED` means: Kibana's status API reports itself available, on the pinned
release, with Elasticsearch and saved objects available; it answers on its
public URL with a certificate the CA vouches for, and refuses a request without
credentials; and its token authenticates as `elastic/kibana`, not a superuser.

Testing
-------

| Scenario | What | Platforms |
| --- | --- | --- |
| `unit` | Inventory derivation, an external Elasticsearch, the rendered `kibana.yml` holding no secret, and 8 configurations the role has to refuse. No VM: runs in CI. | the control node |
| `default` | Containers with systemd: one Elasticsearch built by its role and two Kibanas — install 9.5.6, idempotence, the compatibility check, an upgrade ahead of Elasticsearch that has to be refused, the upgrade in order, then a restart and checks from outside. | Rocky Linux 9, Ubuntu 26.04 |

```bash
cd roles/kibana
molecule test -s unit
molecule test           # containers, ~20 minutes; needs Docker
```

The `stack` scenario of the `elasticsearch` role tests Kibana end to end with
the rest of the stack.

Troubleshooting
---------------

- **"could not be reached over TLS"** in the preflight: Kibana's host could not
  open the first Elasticsearch URL trusting only the CA. Check the cluster runs,
  that the URL's host is in the node's certificate, and the firewall.
- **"Kibana has to be on the same major and minor release"**: upgrade
  Elasticsearch first, or set `kibana_version` to the cluster's release.
- **Kibana stays `degraded` or `unavailable`.** `journalctl -u kibana` and
  `/var/log/kibana/kibana.log`. After an upgrade, saved object migration can
  take minutes on a large deployment: raise `kibana_validate_retries`.
- **A new token on every run.** The token file in
  `/etc/kibana/.elasticsearch-service-token` is gone or Elasticsearch rejects
  it: was the cluster rebuilt? The role deletes the stale token by name and
  creates a new one, which is the fix.
- **Lost encryption key.** Saved objects encrypted with it cannot be decrypted.
  Restore the key; there is no way around it.

License
-------

GPL-2.0-or-later
