FROM maven:3.9-eclipse-temurin-8

# 1. Install system dependencies (as ROOT) - Se agregó gosu
RUN apt-get update && apt-get install -y \
    git \
    pandoc \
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
RUN pip install --break-system-packages matplotlib python-docx
RUN npm install -g @mermaid-js/mermaid-cli yauzl remark-cli remark-gfm bun

# 2. Create/configure unprivileged user (devuser)
ARG USER_ID=1000
ARG GROUP_ID=1000
RUN if [ "$USER_ID" = "1000" ] && [ "$GROUP_ID" = "1000" ] && getent passwd ubuntu >/dev/null 2>&1; then \
        usermod -l devuser ubuntu && \
        usermod -d /home/devuser -m devuser && \
        groupmod -n devgroup ubuntu; \
    else \
        groupadd -g $GROUP_ID devgroup 2>/dev/null || true && \
        useradd -m -s /bin/bash -u $USER_ID -g $GROUP_ID devuser; \
    fi

# 3. Prepare directories
RUN mkdir -p /opt/puppeteer/cache /workspace /workspace/output && \
    chown -R devuser:devgroup /opt/puppeteer /workspace

# 4. INSTALAR HERRAMIENTAS COMO devuser
USER devuser
WORKDIR /workspace

# Install OpenCode CLI
RUN curl -fsSL https://opencode.ai/v2/install | bash
ENV PATH="/home/devuser/.opencode/bin:${PATH}"

# Install Puppeteer
ENV PUPPETEER_CACHE_DIR=/opt/puppeteer/cache
RUN npx puppeteer browsers install chrome-headless-shell --path=/opt/puppeteer/cache
ENV PUPPETEER_EXECUTABLE_PATH=/opt/puppeteer/cache/chrome-headless-shell/linux-148.0.7778.97/chrome-headless-shell-linux64/chrome-headless-shell

COPY --chown=devuser:devgroup doc/ /workspace/doc/
COPY --chown=devuser:devgroup pom.xml /workspace/
COPY --chown=devuser:devgroup src/ /workspace/src/
COPY --chown=devuser:devgroup scripts/ /workspace/scripts/

# Returns to root to execute the entrypoint.sh
USER root
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]