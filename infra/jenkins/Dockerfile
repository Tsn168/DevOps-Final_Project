# Jenkins controller for the CD pipeline (README §8.3, C3).
# Builds images through the host's Docker socket, so it ships the Docker CLI
# (with compose + buildx plugins), Trivy and Syft. Plugins come from plugins.txt;
# all configuration comes from casc.yaml (JCasC), none is clicked in the UI.
FROM docker:29.10.1-cli AS docker-cli
FROM aquasec/trivy:0.77.0 AS trivy
FROM anchore/syft:v1.57.2 AS syft

FROM jenkins/jenkins:2.580.3-lts-jdk21

USER root
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/ /usr/local/libexec/docker/cli-plugins/
COPY --from=trivy /usr/local/bin/trivy /usr/local/bin/trivy
COPY --from=syft /syft /usr/local/bin/syft

USER jenkins
COPY --chown=jenkins:jenkins plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt

# Skip the setup wizard: the admin user and everything else come from JCasC.
ENV JAVA_OPTS="-Djenkins.install.runSetupWizard=false" \
    CASC_JENKINS_CONFIG=/var/jenkins_conf/casc.yaml
