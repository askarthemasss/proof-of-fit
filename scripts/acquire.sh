#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .cache/bin .cache/docs
for v in 1.23.8 1.24.6; do
  case "$v" in
    1.23.8) expected=827037e7ca940866918abc62a7488736923396c467fcb4acd0dd9829bb6a6f4c ;;
    1.24.6) expected=bb09d565d7e22ed07a9525d22e6f7c468ec00b58484a9691d61ff70940452676 ;;
  esac
  file=".cache/bin/gitea-$v-linux-amd64"
  if [ ! -f "$file" ]; then
    curl --fail --location --max-time 240 --max-filesize 140000000 "https://dl.gitea.com/gitea/$v/gitea-$v-linux-amd64" -o "$file.tmp"
    printf '%s  %s\n' "$expected" "$file.tmp" | sha256sum -c -
    mv "$file.tmp" "$file"
  fi
  printf '%s  %s\n' "$expected" "$file" | sha256sum -c -
  chmod 700 "$file"
  for spec in 'tag-auth|routers/api/v1/api.go' 'tag-issue|routers/api/v1/repo/issue.go'; do
    IFS='|' read -r name path <<< "$spec"
    curl --fail --location --max-time 30 --max-filesize 1000000 "https://raw.githubusercontent.com/go-gitea/gitea/v$v/$path" -o ".cache/docs/gitea-$v-$name.go"
  done
done
for family in 1.23 1.24; do
  curl --fail --location --max-time 40 --max-filesize 2000000 "https://docs.gitea.com/$family/development/api-usage/" -o ".cache/docs/gitea-$family-api-usage.html"
  curl --fail --location --max-time 40 --max-filesize 2000000 "https://docs.gitea.com/$family/usage/webhooks/" -o ".cache/docs/gitea-$family-webhooks.html"
done
