# Security (DevSecOps)

Owner: **Taingchhay** (README §11, checklist C5). This page says which security checks exist, where their config lives, how to run them locally, and the Jenkins stages to add once the `Jenkinsfile` (Reach) exists.

**GitHub Actions: active.** All PR-time checks run in [`.github/workflows/security.yml`](../../.github/workflows/security.yml), separate from Inike's `pr-ci.yml`, on every PR to `main`, on `main`, and weekly.

## Gate policy

| Finding | Pipeline result |
|---|---|
| Any leaked secret (Gitleaks) | ❌ **Block** |
| High-severity SAST finding (Bandit high, Semgrep `ERROR`) | ❌ **Block** |
| Critical/high dependency CVE **with a fix available** (pip-audit, npm audit) | ❌ **Block** |
| hadolint error-level rule (root user, `:latest`, untagged image) | ❌ **Block** |
| CRITICAL image CVE with a fix (Trivy `--ignore-unfixed`) | ❌ **Block** |
| ZAP high-risk alert on staging | ❌ **Block** promotion to production |
| Anything else (medium/low, no fix yet) | ⚠️ Report only. Open a GitHub issue labelled `security` |

**Accepting a risk:** add the ID to `.trivyignore` (images) or pass `--ignore-vuln <ID>` (pip-audit), with a comment giving the reason, the approver, and an expiry date. **Leaked secret:** revoke it first, then clean the git history.

## Config files in this repo

| File | Used by | What it does |
|---|---|---|
| `.gitleaks.toml` | Gitleaks (pre-commit + PR CI) | Default rules, plus Docker Hub tokens and our `.env` secret names |
| `.semgrep.yml` | Semgrep (PR CI) | Project rules: HTTP call without timeout, SQL string formatting, FastAPI `debug=True`, `dangerouslySetInnerHTML`, hard-coded backend URLs in the frontend |
| `backend/services/*/pyproject.toml` `[tool.bandit]` | Bandit (PR CI) | Python SAST settings (tests excluded) |
| `.hadolint.yaml` | hadolint (PR CI) | Fails on root user, `:latest`, untagged base images |
| `scripts/security/check-nonroot.sh` | PR CI | Fails if any Dockerfile's final stage has no non-root `USER` |
| `.trivyignore` | Trivy (Jenkins) | Accepted-risk CVEs (empty by default) |
| `frontend/security-headers.conf` | Frontend Nginx | CSP, `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy` (checked by ZAP) |

## Run the checks locally

```bash
# Secrets (whole repo + history)
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:v8.21.2 detect --source /repo --config /repo/.gitleaks.toml --redact

# Python SAST + dependencies, per service
cd backend/services/trading
bandit -c pyproject.toml -r app --severity-level high
pip install pip-audit && pip-audit -r requirements.txt
cd -

# Semgrep (project rules + public rulesets)
pip install semgrep
semgrep scan --config .semgrep.yml --config p/python --config p/typescript --config p/react --error backend frontend/src

# Frontend dependencies
cd frontend && npm audit --audit-level=high && cd -

# Dockerfiles
docker run --rm -v "$PWD:/w" -w /w hadolint/hadolint:v2.12.0 hadolint --config .hadolint.yaml frontend/Dockerfile
bash scripts/security/check-nonroot.sh
```

## GitHub Actions: `.github/workflows/security.yml`

| Job | Tool (pinned) | Scope | Blocks on |
|---|---|---|---|
| Secret scan | Gitleaks v8.21.2 | Whole repo + full git history | Any secret |
| Python SAST + dependencies | Bandit 1.9.4, pip-audit 2.10.1 | One job per folder in `backend/services/` with a `requirements.txt` (new services are picked up automatically) | Bandit high severity; any known CVE with a fix |
| SAST | Semgrep 1.186.0 | `.semgrep.yml` + `p/python`, `p/typescript`, `p/react` on `backend/` + `frontend/src` | `ERROR` severity findings |
| Frontend dependencies | npm audit | `frontend/package-lock.json` | High / critical |
| Dockerfiles | hadolint v2.12.0, `check-nonroot.sh` | Every tracked `Dockerfile` | Error-level rules; missing non-root `USER` |

Results of the first local run (2026-12-07): Gitleaks, Bandit, Semgrep (115 files), hadolint, non-root and npm audit all pass. **pip-audit fails for `marketdata`**: its version ranges resolve to `starlette 0.52.1` with 5 known CVEs (fixes in 1.0.1 to 1.3.1). Fix: pin exact versions in `backend/services/marketdata/requirements.txt` (Inike).

To make these checks **required** before merging, add them to branch protection on `main` (with Reach, D1).

## Stages to add to the `Jenkinsfile` (with Reach)

These are drafts and **not active yet**. They go after "Build images" and after "Deploy to staging" (README §8.3, stages 5 and 8).

```groovy
stage('Security: Trivy + SBOM') {
  steps {
    script {
      sh 'mkdir -p reports'
      for (svc in env.CHANGED_IMAGES.split(',')) {   // e.g. trading,frontend
        def image = "${env.DOCKERHUB_USER}/atb-${svc}:${env.GIT_COMMIT}"
        // Fail on CRITICAL vulnerabilities that have a fix
        sh """
          docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
            -v \$PWD/.trivyignore:/.trivyignore -v \$PWD/reports:/reports \
            aquasec/trivy:0.57.1 image --exit-code 1 --severity CRITICAL --ignore-unfixed \
            --ignorefile /.trivyignore --format table --output /reports/trivy-${svc}.txt ${image}
        """
        // SBOM: report only, never fails
        sh """
          docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v \$PWD/reports:/reports \
            anchore/syft:v1.18.1 ${image} -o spdx-json=/reports/sbom-${svc}.spdx.json
        """
      }
    }
  }
  post { always { archiveArtifacts artifacts: 'reports/trivy-*.txt,reports/sbom-*.json', allowEmptyArchive: true } }
}

stage('DAST: OWASP ZAP baseline (staging)') {
  steps {
    // Scans the dashboard and the API through the staging gateway.
    sh '''
      mkdir -p reports && chmod 777 reports
      docker run --rm -v $PWD/reports:/zap/wrk:rw ghcr.io/zaproxy/zaproxy:2.15.0 \
        zap-baseline.py -t "$STAGING_URL" -r zap-report.html -J zap-report.json -I
    '''
  }
  post { always { publishHTML(target: [reportDir: 'reports', reportFiles: 'zap-report.html', reportName: 'OWASP ZAP']) } }
}
```

> **ZAP gate:** `-I` stops warnings from failing the build at first. After the first staging scan, we'll tune a rules file (`-c zap-rules.tsv`) so that high-risk alerts `FAIL` and the rest `WARN`.

**Stretch (cosign):** after the Docker Hub push, run `cosign sign --key env://COSIGN_KEY <image>@<digest>`, and before deploy `cosign verify`. This needs Reach's Jenkins credentials store.

## Status

| Item (README C5) | Status |
|---|---|
| Config files (Gitleaks, Semgrep, Bandit, hadolint, Trivy ignore) | ✅ In repo. Semgrep rules tested against good and bad samples |
| Non-root check script | ✅ All 6 Dockerfiles pass (frontend, gateway, marketdata, strategy, notification, trading) |
| Security headers / CSP on frontend Nginx | ✅ `frontend/security-headers.conf` |
| STRIDE threat model | ✅ [`threat-model.md`](threat-model.md) |
| GitHub Actions security checks | ✅ `.github/workflows/security.yml` · ⚠️ marketdata pip-audit fails until its versions are pinned · ⏳ required status checks (branch protection) |
| Jenkins Trivy / Syft / ZAP stages active | ⏳ Waiting for Jenkins + `Jenkinsfile` (Reach, C3) and staging (C4) |
| cosign (stretch) | ⏳ After Jenkins + Docker Hub |
