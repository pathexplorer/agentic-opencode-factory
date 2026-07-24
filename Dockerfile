FROM python:3.12-bookworm

RUN useradd -m -s /bin/bash -u 1000 vscode

# Node.js v20 for opencode
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    gnupg \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key | gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg \
    && echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_20.x nodistro main" | tee /etc/apt/sources.list.d/nodesource.list \
    && apt-get update && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

# opencode CLI
ARG OPENCODE_VERSION=latest
RUN if [ "$OPENCODE_VERSION" = "latest" ]; then \
        OPENCODE_VERSION=$(curl -s https://api.github.com/repos/anomalyco/opencode/releases/latest | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p'); \
        echo "Resolved latest: $OPENCODE_VERSION"; \
    fi \
    && ARCH=$(uname -m) \
    && case "$ARCH" in \
         x86_64)  ASSET="opencode-linux-x64.tar.gz" ;; \
         aarch64) ASSET="opencode-linux-arm64.tar.gz" ;; \
         *)       echo "Unsupported architecture: $ARCH" >&2; exit 1 ;; \
       esac \
    && curl -fsSL "https://github.com/anomalyco/opencode/releases/download/${OPENCODE_VERSION}/${ASSET}" -o /tmp/opencode.tar.gz \
    && tar -xzf /tmp/opencode.tar.gz -C /usr/local/bin \
    && rm /tmp/opencode.tar.gz \
    && chmod +x /usr/local/bin/opencode

# uv package manager
RUN curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="/usr/local/bin" sh

# factory utility scripts
COPY scripts/ /opt/oc-scripts/
RUN chmod +x /opt/oc-scripts/*

RUN mkdir -p /home/vscode/.local/share/opencode /home/vscode/.local/state \
    && chown -R vscode:vscode /home/vscode/.local

USER vscode
ENV PATH="/opt/oc-scripts:/usr/local/bin:/usr/bin:/bin:${PATH}"
