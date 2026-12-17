#!/bin/sh
# Creates (or moves) the chapter tags listed in chapter-tags.txt, then pushes them.
# Each line: <tag> <commit>. Run from the repository root: sh tag_chapters.sh
set -e
while read -r tag commit; do
  case "$tag" in ''|'#'*) continue ;; esac
  git tag -f "$tag" "$commit"
done < chapter-tags.txt
git push -f origin --tags
