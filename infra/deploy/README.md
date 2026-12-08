# Deploy: staging + production (README §9, checklist C4)

Staging and production run the **same images** that passed CI, pulled from Docker Hub
(`<DOCKERHUB_USER>/atb-<service>:<git-sha>`), with the root `docker-compose.yml` plus
`docker-compose.prod.yml` on top. Jenkins deploys them; nothing is built on a server.

| File | What it does |
|---|---|
| `docker-compose.prod.yml` | Override: Docker Hub images instead of `build:`, required passwords, public gateway port, observability only with `COMPOSE_PROFILES=observability` |
| `.env.example` | Template for the env file each server keeps (`/opt/atb/<env>/.env.<env>`, never in git) |
| `deploy.sh` | Runs **on the server**: pull → start → wait until healthy → smoke test → automatic rollback |
| `remote-deploy.sh` | Runs **in Jenkins**: copies the compose bundle to the server over SSH, then runs `deploy.sh` there |
| `provision.sh` | One-time server setup: Docker, `deploy` user (SSH key only), `/opt/atb/<env>`, firewall |

## Environments

| | Staging | Production |
|---|---|---|
| Server | VM 1 (with Jenkins) | VM 2 |
| Compose project | `atb-staging` | `atb-production` |
| Gateway port | 8081 (`APP_PORT`) | 80 |
| Observability | no (`COMPOSE_PROFILES=`) | yes (`COMPOSE_PROFILES=observability`, Grafana on 3000) |
| Deployed | automatically after each merge to `main` | after **Approve production** in Jenkins |

Single-VM fallback (§9): run `provision.sh all` on one 8 GB server and set both
`STAGING_SSH` and `PRODUCTION_SSH` to it. The projects, ports and volumes don't collide.

## Server setup (once per server)

```bash
# On your machine: the key pair Jenkins deploys with
ssh-keygen -t ed25519 -N '' -C jenkins-deploy -f deploy_key

# On the server (Ubuntu 24.04), with provision.sh copied over:
sudo ./provision.sh staging    "$(cat deploy_key.pub)"   # VM 1
sudo ./provision.sh production "$(cat deploy_key.pub)"   # VM 2

# As deploy: the env file (fill in every password: openssl rand -hex 24)
sudo -u deploy cp .env.example /opt/atb/production/.env.production
sudo -u deploy chmod 600 /opt/atb/production/.env.production
```

Then in `infra/jenkins/.env` on the Jenkins server: `DEPLOY_SSH_KEY_B64=$(base64 -w0 < deploy_key)`,
`STAGING_SSH=deploy@<vm1>`, `PRODUCTION_SSH=deploy@<vm2>`, `STAGING_URL=http://<vm1>:8081`,
and restart Jenkins. The deploy stages switch on by themselves once both targets are set.

## What a deploy does

`deploy.sh <env> deploy <tag>`:

1. Reads the tag that is running now (`.deploy-state/<env>/current`).
2. `docker compose pull` the new tag, then `up -d --wait`: every container must reach
   *healthy* within 5 minutes (`DEPLOY_WAIT_TIMEOUT`).
3. Smoke test: `infra/gateway/tests/routing-test.sh` against the stack's own gateway
   (dashboard, `/healthz`, every service's `/api/<svc>/health`, headers), 3 attempts.
4. Pass → the new tag becomes `current`, the old one `previous`. Exit 0.
5. Fail → prints `ps` and recent logs, redeploys the tag that was running, smoke-tests it.
   Exit 1 if the rollback worked (Jenkins marks the build failed; the old version is
   live), exit 2 if the rollback failed too (someone must look now).

## Rollback procedure

**Automatic:** a failed smoke test after a deploy rolls back by itself (above). In Jenkins
the *Deploy to production* stage fails and the log shows `ROLLED BACK: <tag> is live again`.

**Manual** (a problem the smoke test did not catch), on the server as `deploy`:

```bash
cd /opt/atb/production
infra/deploy/deploy.sh production status     # current + previous tag, containers
infra/deploy/deploy.sh production rollback   # previous tag back, smoke-tested
```

To go back further than one step, deploy any older tag that is on Docker Hub:
`infra/deploy/deploy.sh production deploy <git-sha>` (every `main` build pushes one).

**Database caveat:** services run their Alembic migrations on start. Rolling back the
images does not undo a migration, so a migration must stay compatible with the previous
release (add columns/tables; drop them one release later).

## Trying it locally (no server)

```bash
cp infra/deploy/.env.example /tmp/.env.localtest   # set DOCKERHUB_USER, passwords,
                                                   # APP_PORT=18080, APP_BIND=127.0.0.1
docker compose build                               # then tag atb-<svc> as <user>/atb-<svc>:<tag>
DEPLOY_PULL=0 DEPLOY_ENV_FILE=/tmp/.env.localtest infra/deploy/deploy.sh localtest deploy <tag>
docker compose -p atb-localtest down -v            # clean up
```
