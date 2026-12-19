FROM maven:3.9-eclipse-temurin-8

# 1. Install system dependencies (as ROOT) - Se agregó gosu
RUN apt-get update && apt-get install -y \
    git \
    pandoc \
    fonts-liberation \
    python3 python3-pip \
    curl \
    unzip \
    libglib2.0-0 \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2t64 \
    gosu \
    && rm -rf /var/lib/apt/lists/*

# Install Node.js 20+
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

# Global Python and Node dependencies
COPY requirements.txt /opt/harness/requirements.txt
RUN python3 -m pip install --break-system-packages --no-cache-dir -r /opt/harness/requirements.txt && \
    python3 -m pip check
RUN npm install -g @mermaid-js/mermaid-cli@11.17.1 yauzl@3.4.0 remark-cli@12.0.1 remark-gfm@4.0.1 bun@1.4.5

# 2. Create/configure unprivileged user (devuser)
ARG USER_ID=1000
ARG GROUP_ID=1000
# Reuse an existing GID; never rename an unrelated group or take over a
# system account. The Ubuntu base image can already contain UID 1000.
RUN set -eu; \
    case "$USER_ID:$GROUP_ID" in *[!0-9:]*|:*|*:) exit 1;; esac; \
    test "$USER_ID" -gt 0; test "$GROUP_ID" -gt 0; \
    if ! getent group "$GROUP_ID" >/dev/null; then \
        groupadd -g "$GROUP_ID" devgroup; \
    fi; \
    existing_user="$(getent passwd "$USER_ID" | cut -d: -f1)"; \
    if [ "$existing_user" = ubuntu ]; then \
        usermod -l devuser -d /home/devuser -m -g "$GROUP_ID" -s /bin/bash ubuntu; \
    elif [ "$existing_user" = devuser ]; then \
        usermod -g "$GROUP_ID" devuser; \
    elif [ -n "$existing_user" ]; then \
        echo "Requested UID is already assigned to $existing_user" >&2; exit 1; \
    else \
        useradd -m -s /bin/bash -u "$USER_ID" -g "$GROUP_ID" devuser; \
    fi; \
    test "$(id -u devuser)" = "$USER_ID"; \
    test "$(id -g devuser)" = "$GROUP_ID"

# 3. Prepare directories using the real numeric primary group.
RUN mkdir -p /opt/puppeteer/cache /workspace /workspace/output && \
    chown -R "$USER_ID:$GROUP_ID" /opt/puppeteer /workspace

# 4. Install user tools as devuser.
USER devuser
ENV HOME=/home/devuser
WORKDIR /workspace

# Keep the observed OpenCode 2 release reproducible. Upgrade deliberately
# after checking the headless JSONL/session contract and the provider hooks.
ARG OPENCODE_VERSION=2.5.0
ENV PATH="/home/devuser/.opencode/bin:${PATH}"
RUN set -eu; \
    installer="$(mktemp)"; \
    trap 'rm -f "$installer"' EXIT; \
    curl -fsSL --connect-timeout 10 --max-time 120 https://opencode.ai/v2/install -o "$installer"; \
    timeout -k 10s 300s bash "$installer" --version "$OPENCODE_VERSION" --no-modify-path; \
    installed="$(timeout -k 5s 30s opencode --version)"; \
    installed="${installed##* }"; \
    test "${installed#v}" = "$OPENCODE_VERSION"

# Install Puppeteer
ENV PUPPETEER_CACHE_DIR=/opt/puppeteer/cache
RUN puppeteer_cli="$(node -e 'const path=require("node:path"); const {createRequire}=require("node:module"); const req=createRequire(path.join(process.argv[1], "@mermaid-js/mermaid-cli/package.json")); const pkg=req.resolve("puppeteer/package.json"); const bin=require(pkg).bin; console.log(path.resolve(path.dirname(pkg), typeof bin==="string" ? bin : bin.puppeteer));' "$(npm root -g)")" && \
    node "$puppeteer_cli" browsers install chrome-headless-shell --path=/opt/puppeteer/cache && \
    browser="$(find /opt/puppeteer/cache/chrome-headless-shell -type f -name chrome-headless-shell -print -quit)" && \
    test -n "$browser" && test -x "$browser" && \
    ln -s "$browser" /opt/puppeteer/chrome-headless-shell && \
    /opt/puppeteer/chrome-headless-shell --version
ENV PUPPETEER_EXECUTABLE_PATH=/opt/puppeteer/chrome-headless-shell

COPY --chown=${USER_ID}:${GROUP_ID} doc/ /workspace/doc/
COPY --chown=${USER_ID}:${GROUP_ID} pom.xml /workspace/
COPY --chown=${USER_ID}:${GROUP_ID} src/ /workspace/src/
COPY --chown=${USER_ID}:${GROUP_ID} scripts/ /workspace/scripts/

# Returns to root to execute the entrypoint.sh
USER root
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
