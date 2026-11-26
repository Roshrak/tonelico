#!/usr/bin/env bash
set -euo pipefail

export PATH="/run/wrappers/bin:/run/current-system/sw/bin:/etc/profiles/per-user/aesc/bin:/home/aesc/.nix-profile/bin:/home/aesc/.local/bin:${PATH:-}"
export DOCKER_HOST="${DOCKER_HOST:-unix:///run/user/1000/docker.sock}"

log() {
  printf '[%s] [update-llm-proxies] %s\n' "$(date -Is)" "$*"
}

TMP_DIR=""
cleanup() {
  if [[ -n "${TMP_DIR:-}" && -d "$TMP_DIR" ]]; then
    rm -rf -- "$TMP_DIR"
  fi
}
trap cleanup EXIT

update_antigravity_manager() {
  local compose_file="/home/aesc/agm-docker/compose.yml"
  local repo_compose="/home/aesc/tonelico/agents/antigravity-manager/compose.yml"
  if [[ ! -f "$compose_file" ]]; then
    log "Antigravity Manager compose.yml not found at $compose_file; skipping."
    return 0
  fi

  # Fetch the newest v* multi-arch tag from Docker Hub (excluding -amd64 / -arm64 arch-specific tags)
  local latest_tag
  latest_tag="$(curl -fsSL --max-time 20 "https://hub.docker.com/v2/repositories/lbjlaq/antigravity-manager/tags?page_size=30" \
    | jq -r '.results[].name | select(test("^v[0-9]+\\.[0-9]+\\.[0-9]+(-beta\\.[0-9]+)?$"))' \
    | head -n 1 || true)"

  if [[ -z "$latest_tag" ]]; then
    log "WARN: Could not query latest lbjlaq/antigravity-manager tag from Docker Hub."
    return 0
  fi

  local target_image="lbjlaq/antigravity-manager:${latest_tag}"
  local current_image
  current_image="$(docker inspect -f '{{.Config.Image}}' antigravity-manager 2>/dev/null || true)"

  log "Antigravity Manager: current=${current_image:-none}, latest=${target_image}"

  # Pull image to check if digest or tag changed
  local before_id after_id
  before_id="$(docker image inspect -f '{{.Id}}' "$target_image" 2>/dev/null || true)"
  docker pull -q "$target_image" >/dev/null
  after_id="$(docker image inspect -f '{{.Id}}' "$target_image" 2>/dev/null || true)"

  if [[ "$current_image" != "$target_image" ]] || [[ "$before_id" != "$after_id" ]]; then
    log "Updating Antigravity Manager container to ${target_image}..."
    sed -i -E "s|^([[:space:]]*image:[[:space:]]*)lbjlaq/antigravity-manager:[^[:space:]#]+|\1${target_image}|" "$compose_file"
    if [[ -f "$repo_compose" ]]; then
      sed -i -E "s|^([[:space:]]*image:[[:space:]]*)lbjlaq/antigravity-manager:[^[:space:]#]+|\1${target_image}|" "$repo_compose"
    fi
    docker rm -f antigravity-manager >/dev/null 2>&1 || true
    docker compose -f "$compose_file" create >/dev/null
    docker start antigravity-manager >/dev/null
    log "Antigravity Manager updated and restarted on ${target_image}."
  else
    log "Antigravity Manager is already up to date (${target_image})."
  fi
}

update_aistudio2api() {
  local app_dir="/home/aesc/aistudio2api"
  local bin_path="${app_dir}/aistudio2api-core"
  if [[ ! -d "$app_dir" ]]; then
    log "AIStudio2API directory not found at $app_dir; skipping."
    return 0
  fi

  local latest_tag
  latest_tag="$(curl -fsSL --max-time 20 "https://api.github.com/repos/Mag1cFall/AIStudio2API/releases?per_page=5" \
    | jq -r '.[0].tag_name // empty' || true)"

  if [[ -z "$latest_tag" ]]; then
    log "WARN: Could not query latest Mag1cFall/AIStudio2API release from GitHub."
    return 0
  fi

  local current_ver=""
  if [[ -f "$bin_path" ]]; then
    current_ver="$(strings "$bin_path" | grep -oE '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -n 1 || true)"
  fi

  log "AIStudio2API: current=${current_ver:-unknown}, latest=${latest_tag}"

  if [[ "$current_ver" == "$latest_tag" ]]; then
    log "AIStudio2API is already up to date (${latest_tag})."
    return 0
  fi

  local asset_url="https://github.com/Mag1cFall/AIStudio2API/releases/download/${latest_tag}/aistudio2api-${latest_tag}-linux-amd64.tar.gz"
  TMP_DIR="$(mktemp -d)"
  local tmp_dir="$TMP_DIR"

  log "Downloading ${asset_url}..."
  if curl -fsSL --max-time 120 "$asset_url" -o "${tmp_dir}/aistudio2api.tar.gz"; then
    tar -xzf "${tmp_dir}/aistudio2api.tar.gz" -C "$tmp_dir"
    local new_bin
    new_bin="$(find "$tmp_dir" -type f -name 'aistudio2api*' ! -name '*.tar.gz' | head -n 1 || true)"
    if [[ -n "$new_bin" ]]; then
      chmod +x "$new_bin"
      local glibc_interp
      glibc_interp="$(find /nix/store -maxdepth 2 -name 'ld-linux-x86-64.so.2' 2>/dev/null | head -n 1 || true)"
      if [[ -n "$glibc_interp" ]] && command -v patchelf >/dev/null 2>&1; then
        patchelf --set-interpreter "$glibc_interp" "$new_bin" 2>/dev/null || true
      fi
      mv -f "$new_bin" "$bin_path"
      systemctl --user restart aistudio2api.service
      log "AIStudio2API updated to ${latest_tag} and service restarted."
    fi
  else
    log "WARN: Failed to download ${asset_url}"
  fi
}

# Local antigravity-manager is disabled (machine uses centralized https://agy.hh18.dpdns.org gateway).
# update_antigravity_manager
update_aistudio2api
