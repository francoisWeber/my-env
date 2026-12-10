#!/usr/bin/env bash
# Met à jour les skills Claude actifs (skills.list des profils actifs) dans ~/.claude/skills.
#
# 1. Skills PUBLICS (lignes "<url git> <chemin> <commit>"): pour chaque skill dont le dossier a
#    changé en amont, affiche les commits et le diff, demande confirmation, réécrit le SHA.
# 2. Réconciliation (toujours): relance l'étape "skills" d'install.sh, qui recopie les skills
#    publics et RE-LIE mes skills perso (my-skills/) absents de ~/.claude/skills.
# Ne commite rien.
#
#   my-env skill-update              interactif (o = appliquer, n = ignorer, d = voir le diff)
#   my-env skill-update --check      montre ce qui serait mis à jour, ne modifie rien (alias: -n, --dry-run)
#   my-env skill-update --yes        applique tout sans demander (le diff reste affiché en résumé)
set -euo pipefail
# shellcheck source=lib.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

ASSUME_YES=0

usage() { sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [ $# -gt 0 ]; do
  case "$1" in
    -n|--check|--dry-run) DRY_RUN=1 ;;
    -y|--yes)             ASSUME_YES=1 ;;
    -h|--help)            usage; exit 0 ;;
    *)                    usage >&2; die "option inconnue: $1" ;;
  esac
  shift
done

command -v git >/dev/null 2>&1 || die "git introuvable"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

HAS_TTY=0
( : </dev/tty ) 2>/dev/null && HAS_TTY=1

# Clone nu (sans blobs) du dépôt amont, une seule fois par URL. Affiche le chemin du clone.
upstream() {
  local url="$1" dir
  dir="$TMP/$(printf '%s' "$url" | cksum | cut -d' ' -f1).git"
  if [ ! -d "$dir" ]; then
    git clone -q --bare --filter=blob:none "$url" "$dir" 2>/dev/null || return 1
  fi
  printf '%s\n' "$dir"
}

# Remplace l'ancien SHA par le nouveau sur la ligne (url + chemin) du fichier.
rewrite_line() {
  local file="$1" url="$2" path="$3" old="$4" new="$5" out
  out="$(mktemp)"
  awk -v u="$url" -v p="$path" -v o="$old" -v n="$new" '
    index($0, u) && index($0, p) && (i = index($0, o)) { $0 = substr($0, 1, i - 1) n substr($0, i + length(o)) }
    { print }' "$file" > "$out"
  cat "$out" > "$file"   # cat > : conserve les droits et le lien éventuel du fichier
  rm -f "$out"
}

# Demande une confirmation. Renvoie 0 pour appliquer. $1 = dépôt, $2 = ancien, $3 = nouveau, $4 = chemin.
confirm() {
  local dir="$1" old="$2" new="$3" path="$4" ans
  [ "$ASSUME_YES" = 1 ] && return 0
  if [ "$HAS_TTY" != 1 ]; then warn "pas de terminal pour confirmer: ignoré (relance en interactif ou avec --yes)"; return 1; fi
  while :; do
    printf '    Appliquer ? [o]ui / [n]on / [d]iff : ' >/dev/tty
    read -r ans </dev/tty || return 1
    case "$ans" in
      o|O|y|Y) return 0 ;;
      d|D)     git -C "$dir" --no-pager diff --color=always "$old" "$new" -- "$path" ;;
      *)       return 1 ;;
    esac
  done
}

APPLIED=0
CHECKED=0
PENDING=0

for layer in $(layers); do
  list="$MY_ENV_DIR/$layer/skills.list"
  [ -f "$list" ] || continue
  # fd 3: git lit stdin et avalerait le reste du fichier
  while IFS= read -r -u 3 line || [ -n "$line" ]; do
    line="${line%%#*}"
    read -r url path rev rest <<< "$line" || true
    case "${url:-}" in *://*|git@*) ;; *) continue ;; esac
    [ -n "${rev:-}" ] || { warn "$layer/skills.list: ligne incomplète: $url"; continue; }
    name="$(basename "$path")"
    CHECKED=$((CHECKED + 1))

    if ! printf '%s' "$rev" | grep -Eq '^[0-9a-f]{40}$'; then
      warn "$name: figé sur '$rev' (tag): à monter à la main dans $layer/skills.list"; continue
    fi
    if ! dir="$(upstream "$url")"; then warn "$name: dépôt amont inaccessible ($url)"; continue; fi
    new="$(git -C "$dir" rev-parse HEAD)"

    if [ "$new" = "$rev" ]; then ok "$name à jour (${rev:0:12})"; continue; fi
    if ! git -C "$dir" cat-file -e "$rev^{commit}" 2>/dev/null; then
      warn "$name: le commit figé ${rev:0:12} n'existe plus en amont (historique réécrit ?): vérifier à la main"; continue
    fi
    if ! git -C "$dir" cat-file -e "$new:$path/SKILL.md" 2>/dev/null; then
      warn "$name: $path/SKILL.md absent en amont à ${new:0:12} (déplacé ou supprimé ?): vérifier à la main"; continue
    fi
    if git -C "$dir" diff --quiet "$rev" "$new" -- "$path"; then
      ok "$name inchangé en amont (dépôt avancé, pas ce skill): SHA conservé"; continue
    fi

    log "$name: ${rev:0:12} -> ${new:0:12}"
    git -C "$dir" --no-pager log --format='    %h %ad %s' --date=short "$rev..$new" -- "$path" | head -20
    git -C "$dir" --no-pager diff --stat "$rev" "$new" -- "$path" | sed 's/^/    /'

    if [ "$DRY_RUN" = 1 ]; then PENDING=$((PENDING + 1)); continue; fi
    if confirm "$dir" "$rev" "$new" "$path"; then
      rewrite_line "$list" "$url" "$path" "$rev" "$new"
      ok "$name: $layer/skills.list mis à jour"
      APPLIED=$((APPLIED + 1))
    else
      warn "$name: ignoré"
    fi
  done 3< "$list"
done

echo
if [ "$CHECKED" = 0 ]; then ok "Aucun skill public dans les skills.list actifs."
elif [ "$DRY_RUN" = 1 ]; then
  if [ "$PENDING" = 0 ]; then ok "Skills publics: rien à mettre à jour."
  else warn "$PENDING skill(s) public(s) à mettre à jour (relance sans --check)."; fi
elif [ "$APPLIED" -gt 0 ]; then
  ok "$APPLIED skill(s) public(s) mis à jour dans les skills.list. Relis puis commite (git diff)."
fi

# Réconciliation de ~/.claude/skills avec les skills.list, TOUJOURS (pas seulement après une montée de SHA):
# re-lie les skills perso (my-skills/) supprimés ou remplacés, recopie les skills publics manquants.
# C'est l'étape "skills" d'install.sh, idempotente; avec --check elle ne fait qu'afficher (--dry-run).
log "Réconciliation de ~/.claude/skills"
bash "$MY_ENV_DIR/install.sh" --skip xcode,brew,shell,git,ssh,apps $([ "$DRY_RUN" = 1 ] && echo --dry-run)
