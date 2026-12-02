#!/usr/bin/env bash
# Runs once when the Codespace / dev container is created: installs dev tooling and deps.
set -euo pipefail

UV_VERSION=0.10.10

# The .venv, web/node_modules and web/.next volumes (see devcontainer.json) are created
# root-owned; hand them to the container user.
sudo chown "$(id -u):$(id -g)" .venv web/node_modules web/.next

# A local Windows/macOS workspace mount shows up as owned by root, so git refuses it
# ("dubious ownership") until it is marked safe.
git config --global --add safe.directory "$PWD"

curl -LsSf "https://astral.sh/uv/${UV_VERSION}/install.sh" | sh
export PATH="$HOME/.local/bin:$PATH"

# pnpm version comes from web/package.json "packageManager".
# No sudo: Node lives under nvm, which sudo's PATH doesn't include; its bin dir is writable by the user.
corepack enable

uv sync
(cd web && corepack pnpm install --frozen-lockfile)
