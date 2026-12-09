# The computer a Clewbert coding agent gets for a job (box/service.py starts one per job).
# A plain Ubuntu with the usual tools to build things; the agent installs whatever else a job needs.
# iptables is here for the helper that seals the box's network, which runs from this same image.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PIP_BREAK_SYSTEM_PACKAGES=1 PIP_ROOT_USER_ACTION=ignore TERM=dumb CI=1 LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl wget git build-essential pkg-config python3 python3-pip python3-venv python3-dev \
      nodejs npm jq unzip zip xz-utils file less procps psmisc iproute2 iptables ripgrep openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system user.name "Clewbert team" && git config --system user.email "team@clewbert.local" \
    && git config --system init.defaultBranch main && git config --system --add safe.directory '*' \
    && mkdir -p /work
WORKDIR /work
