// CD pipeline (README §8.3, C3), run by the `atb` multibranch job that
// infra/jenkins/casc.yaml creates. Stages that need the root docker-compose.yml
// or the staging/prod VMs are declared but skipped until those exist.

// Every image the pipeline builds. `dir` changes trigger a rebuild of that image.
def SERVICES = [
    [name: 'market-data',  dir: 'backend/services/marketdata',   kind: 'python'],
    [name: 'strategy',     dir: 'backend/services/strategy',     kind: 'python'],
    [name: 'trading',      dir: 'backend/services/trading',      kind: 'python'],
    [name: 'portfolio',    dir: 'backend/services/portfolio',    kind: 'python'],
    [name: 'notification', dir: 'backend/services/notification', kind: 'python'],
    [name: 'gateway',      dir: 'infra/gateway',                 kind: 'nginx'],
    [name: 'frontend',     dir: 'frontend',                      kind: 'node'],
]

// Test images match the service Dockerfiles' base images.
def TEST_COMMANDS = [
    python: [image: 'python:3.12-slim',
             cache: 'atb-ci-pip-cache:/root/.cache/pip',
             cmd: 'pip install -q --timeout 60 --retries 10 --root-user-action=ignore -r requirements-dev.txt' +
                  ' && pytest --junitxml=test-results/junit.xml --cov-report=xml:test-results/coverage.xml'],
    node:   [image: 'node:22.12.0-alpine3.20',
             cache: 'atb-ci-npm-cache:/root/.npm',
             cmd: 'npm ci --no-audit --no-fund && npm run lint && npm run typecheck' +
                  ' && npx vitest run --reporter=default --reporter=junit --outputFile.junit=test-results/junit.xml'],
]

// Flip to true as each dependency lands (see the stage comments).
def COMPOSE_READY = false  // root docker-compose.yml (Inike)
def DEPLOY_READY  = false  // VMs + infra/deploy/docker-compose.prod.yml (Reach)

def built = []  // services whose image this build produced

def imageRepo(svc) { "${env.DOCKERHUB_USER}/atb-${svc.name}" }

// Runs one closure per service in parallel, one branch per service name.
def parallelFor(services, body) {
    def branches = [:]
    for (s in services) {
        def svc = s
        branches[svc.name] = { body(svc) }
    }
    if (branches) { parallel branches }
}

pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '20'))
        timeout(time: 60, unit: 'MINUTES')
    }

    stages {
        stage('Detect changes') {
            steps {
                script {
                    env.IMAGE_TAG = sh(returnStdout: true, script: 'git rev-parse --short=12 HEAD').trim()
                    def base = env.GIT_PREVIOUS_SUCCESSFUL_COMMIT
                    def baseUsable = base && !env.TAG_NAME &&
                        sh(returnStatus: true, script: "git cat-file -e ${base}^{commit}") == 0
                    if (!baseUsable) {
                        built = SERVICES
                        echo 'No usable previous successful build (first run or a tag): building every image'
                    } else {
                        def files = sh(returnStdout: true, script: "git diff --name-only ${base} HEAD").trim().tokenize('\n')
                        if (files.contains('Jenkinsfile')) {
                            built = SERVICES
                        } else {
                            built = SERVICES.findAll { svc -> files.any { it.startsWith(svc.dir + '/') } }
                        }
                        echo "Changed since ${base.substring(0, 12)}: ${files.size()} files"
                    }
                    echo "Images to build (tag ${env.IMAGE_TAG}): ${built*.name.join(', ') ?: 'none'}"
                }
            }
        }

        stage('Build images') {
            when { expression { built } }
            steps {
                script {
                    parallelFor(built) { svc ->
                        sh "docker build --pull -t ${imageRepo(svc)}:${env.IMAGE_TAG} ${svc.dir}"
                    }
                }
            }
        }

        stage('Unit tests') {
            when { expression { built } }
            steps {
                script {
                    parallelFor(built) { svc ->
                        if (svc.kind == 'nginx') {
                            // No unit tests for the gateway: check the config parses in the built image.
                            sh "docker run --rm --entrypoint nginx ${imageRepo(svc)}:${env.IMAGE_TAG} -t"
                        } else {
                            def t = TEST_COMMANDS[svc.kind]
                            sh "infra/jenkins/scripts/test-in-container.sh '${t.image}' '${svc.dir}' 'reports/${svc.name}' '${t.cmd}' '${t.cache}'"
                        }
                    }
                }
            }
        }

        // Needs the root docker-compose.yml (Inike): docker compose -p ci-$BUILD_NUMBER up,
        // backend E2E (signal -> order -> portfolio -> notification), Playwright,
        // gateway routing test (infra/gateway/tests/routing-test.sh), then down -v.
        stage('Integration + E2E') {
            when { expression { COMPOSE_READY } }
            steps {
                error 'Integration stage enabled but not implemented yet'
            }
        }

        // Gate policy (README §11): fail only on fixable HIGH/CRITICAL CVEs;
        // accepted risks go in .trivyignore. SBOM is archived for every image.
        // Sequential on purpose: parallel Trivy runs fight over its cache lock.
        // Every image is scanned (so every report exists) before the gate fails.
        stage('Security: Trivy + SBOM') {
            when { expression { built } }
            steps {
                sh 'trivy image --download-db-only --no-progress'
                script {
                    def failing = []
                    for (svc in built) {
                        def img = "${imageRepo(svc)}:${env.IMAGE_TAG}"
                        def out = "reports/${svc.name}"
                        sh "mkdir -p ${out} && syft ${img} -q -o spdx-json=${out}/sbom.spdx.json"
                        def status = sh(returnStatus: true, script: """
                            trivy image --skip-db-update --no-progress --ignorefile .trivyignore \
                                --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 \
                                --output ${out}/trivy.txt ${img}
                        """)
                        sh "cat ${out}/trivy.txt"
                        if (status != 0) { failing << svc.name }
                    }
                    if (failing) {
                        error "Trivy gate: fixable HIGH/CRITICAL vulnerabilities in ${failing.join(', ')} (see reports/<service>/trivy.txt)"
                    }
                }
            }
        }

        // main -> :<sha> + :latest ; tag vX.Y.Z -> :<sha> + :vX.Y.Z. Images that were
        // not rebuilt on main get the new :<sha> tag pointed at their current :latest,
        // so every service always has an image for each deployed commit.
        stage('Push to Docker Hub') {
            when { anyOf { branch 'main'; buildingTag() } }
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub',
                                                  usernameVariable: 'DH_USER', passwordVariable: 'DH_TOKEN')]) {
                    sh 'echo "$DH_TOKEN" | docker login -u "$DH_USER" --password-stdin'
                    script {
                        try {
                            for (svc in built) {
                                def repo = imageRepo(svc)
                                sh "docker push ${repo}:${env.IMAGE_TAG}"
                                def extra = env.TAG_NAME ?: 'latest'
                                sh "docker tag ${repo}:${env.IMAGE_TAG} ${repo}:${extra} && docker push ${repo}:${extra}"
                            }
                            for (svc in SERVICES - built) {
                                def repo = imageRepo(svc)
                                sh "docker buildx imagetools create -t ${repo}:${env.IMAGE_TAG} ${repo}:latest"
                            }
                        } finally {
                            sh 'docker logout'
                        }
                    }
                }
            }
        }

        // Needs the VMs, the SSH deploy key credential and docker-compose.prod.yml.
        stage('Deploy to staging') {
            when { allOf { branch 'main'; expression { DEPLOY_READY } } }
            steps { error 'Deploy stage enabled but not implemented yet' }
        }
        stage('Smoke test + OWASP ZAP (staging)') {
            when { allOf { branch 'main'; expression { DEPLOY_READY } } }
            steps { error 'Staging checks enabled but not implemented yet' }
        }
        stage('Approve production') {
            when { allOf { branch 'main'; expression { DEPLOY_READY } } }
            steps {
                timeout(time: 1, unit: 'DAYS') {
                    input message: "Deploy ${env.IMAGE_TAG} to production?", ok: 'Deploy'
                }
            }
        }
        stage('Deploy to production') {
            when { allOf { branch 'main'; expression { DEPLOY_READY } } }
            steps { error 'Production deploy enabled but not implemented yet (incl. rollback on failed smoke test)' }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/**/junit.xml'
            archiveArtifacts allowEmptyArchive: true, artifacts: 'reports/**'
            // C7 (Somnang): send the result to the Notification Service here.
            // POST <notification-url>/notifications/pipeline with JSON body
            //   {"job": env.JOB_NAME, "build": env.BUILD_NUMBER,
            //    "status": currentBuild.currentResult, "url": env.BUILD_URL}
            // (PipelineResult in backend/services/notification/app/schemas.py).
            // Keep it non-fatal: a Telegram outage must not fail the build.
            script {
                  def notifyUrl = env.NOTIFICATION_URL ?: 'http://notification:8000'
                  def body = groovy.json.JsonOutput.toJson([
                      job   : env.JOB_NAME,
                      build : env.BUILD_NUMBER,
                      status: (currentBuild.currentResult ?: 'SUCCESS').toLowerCase(),
                      url   : env.BUILD_URL,
                  ])
                  writeFile file: 'notification-payload.json', text: body
                  sh """
                      curl -sS --max-time 5 -X POST \
                        -H 'Content-Type: application/json' \
                        --data-binary @notification-payload.json \
                        '${notifyUrl}/notifications/pipeline' \
                        || echo 'notification not delivered (ignored)'
                  """
              }
        }
        cleanup {
            cleanWs()
        }
    }
}
