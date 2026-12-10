#!/usr/bin/env python3
"""Outillage du wiki Obsidian (stdlib uniquement).

Racine du vault : $WIKI_ROOT, sinon ~/Obsidian-claude.
Les liens sont résolus comme Obsidian : [[chemin/ou/nom#ancre|alias]], ![[embed]], [txt](Note%20x.md).
Une arête A -> B signifie « A référence B » : B est un descendant de A, A un ascendant de B.

Sous-commandes (voir --help de chacune) :
  root                    affiche la racine résolue
  context [CLE]           contexte du vault (_wiki/context.md) : entreprise actuelle, dossiers, kanban
  build                   régénère _wiki/catalog.tsv et _wiki/graph.tsv
  search TERME...         notes candidates (titre, alias, tags, corps), insensible aux accents
  resolve REF             chemin(s) de la note désignée par un titre ou un chemin
  in REF / out REF        ascendants directs / descendants directs
  neighbors REF [-d N]    ascendants et descendants jusqu'à N niveaux (défaut 1, max 3)
  broken [FICHIER...]     liens cassés (tout le vault, ou les fichiers donnés)
  check-name NOM          vérifie un nom de note créée par le skill
  add-raw SRC NOM         copie une source immuable dans _wiki/raw/
  log TYPE CHEMIN...      ajoute une ligne à _wiki/log.md
  boards                  kanbans du vault, colonnes, dossier de capture, trigramme
  ticket ...              crée une note ticket et sa carte en tête de colonne
"""
import argparse
import datetime as dt
import os
import re
import shutil
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote

EXCLUDED_DIRS = {".obsidian", ".trash", ".git", "config", "_wiki"}
TECH_DIR = "_wiki"
TRIGRAMS_FILE = "trigrams.md"
FORBIDDEN = set('/\\:*?"<>|#^[]')
SOURCE_TYPES = ("discussion", "PDF", "URL", "note", "image")

WIKILINK = re.compile(r"\[\[([^\[\]]+?)\]\]")
MDLINK = re.compile(r"\]\(([^()\s]+?\.md)(?:#[^()]*)?\)")
INLINE_TAG = re.compile(r"(?:^|\s)#([A-Za-zÀ-ÿ0-9_/-]*[A-Za-zÀ-ÿ_/-][A-Za-zÀ-ÿ0-9_/-]*)")
FENCE = re.compile(r"^\s*(```|~~~)")

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def root():
    r = Path(os.environ.get("WIKI_ROOT") or Path.home() / "Obsidian-claude").expanduser()
    if not r.is_dir():
        die(f"vault introuvable : {r} (définir WIKI_ROOT)")
    return r


def fold(s):
    """Minuscules sans accents, pour les comparaisons."""
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def read_context(r):
    """Lit _wiki/context.md : lignes 'clé: valeur'."""
    p = r / TECH_DIR / "context.md"
    ctx = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").split("\n"):
            m = re.match(r"^([a-z_]+):\s*(.+?)\s*$", line)
            if m:
                ctx[m.group(1)] = m.group(2).strip("/")
    return ctx


# ---------------------------------------------------------------- lecture du vault

def iter_files(r):
    for dirpath, dirnames, filenames in os.walk(r):
        rel = Path(dirpath).relative_to(r)
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and not (rel == Path(".") and d in EXCLUDED_DIRS)]
        for f in filenames:
            if f.startswith(".sync_") or f.startswith("."):
                continue
            yield (rel / f).as_posix()


def split_frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, text
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return parse_yaml(lines[1:i]), "\n".join(lines[i + 1:])
    return {}, text


def parse_yaml(lines):
    """Parseur minimal : scalaires, listes inline [a, b] et listes en bloc."""
    data, key = {}, None
    for line in lines:
        m = re.match(r"^([A-Za-zÀ-ÿ_][\wÀ-ÿ -]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1).strip(), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                data[key] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
            elif val:
                data[key] = val.strip("'\"")
            else:
                data[key] = []
        elif key and re.match(r"^\s*-\s+", line):
            item = re.sub(r"^\s*-\s+", "", line).strip().strip("'\"")
            if not isinstance(data.get(key), list):
                data[key] = [data[key]] if data.get(key) else []
            data[key].append(item)
    return data


def as_list(v, split_commas=False):
    if v is None:
        return []
    items = v if isinstance(v, list) else [v]
    out = []
    for it in items:
        parts = re.split(r"[,\s]+", it) if split_commas else [it]
        out += [p.lstrip("#").strip() for p in parts if p.strip()]
    return out


class Vault:
    def __init__(self, r):
        self.root = r
        self.files = list(iter_files(r))
        self.notes = sorted(f[:-3] for f in self.files if f.endswith(".md"))
        self.others = {f for f in self.files if not f.endswith(".md")}
        self.by_path = {fold(n): n for n in self.notes}
        self.by_name = defaultdict(list)
        for n in self.notes:
            self.by_name[fold(n.rsplit("/", 1)[-1])].append(n)
        self.meta, self.edges, self.broken, self.ambiguous = {}, set(), [], []
        self._parsed = False

    def text(self, note):
        return (self.root / f"{note}.md").read_text(encoding="utf-8", errors="replace")

    def resolve(self, target, source=None):
        """Renvoie (chemin de note | None, existe_comme_piece_jointe, candidats)."""
        t = unquote(target).strip().replace("\\", "/")
        if t.lower().endswith(".md"):
            t = t[:-3]
        if not t:
            return None, False, []
        if source and (t.startswith("./") or t.startswith("../")):
            t = os.path.normpath(os.path.join(os.path.dirname(source), t)).replace("\\", "/")
        if t in self.others or any(o.endswith("/" + t) for o in self.others):
            return None, True, []
        ft = fold(t)
        if ft in self.by_path:
            return self.by_path[ft], False, []
        if "/" in t:
            cands = [n for n in self.notes if fold(n).endswith("/" + ft)]
        else:
            cands = self.by_name.get(ft, [])
        if len(cands) == 1:
            return cands[0], False, cands
        if len(cands) > 1:
            src_dir = os.path.dirname(source) if source else None
            same = [c for c in cands if os.path.dirname(c) == src_dir]
            pick = same[0] if same else min(cands, key=lambda c: (c.count("/"), c))
            return pick, False, cands
        return None, False, []

    def links_of(self, note, body=None):
        if body is None:
            _, body = split_frontmatter(self.text(note))
        out, in_fence = [], False
        for line in body.split("\n"):
            if FENCE.match(line):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            line = re.sub(r"`[^`]*`", "", line)
            for m in WIKILINK.finditer(line):
                out.append(re.split(r"[|#]", m.group(1), maxsplit=1)[0])
            for m in MDLINK.finditer(line):
                if "://" not in m.group(1):
                    out.append(m.group(1))
        return out

    def parse(self):
        if self._parsed:
            return self
        for n in self.notes:
            fm, body = split_frontmatter(self.text(n))
            tags = as_list(fm.get("tags"), split_commas=True)
            tags += [t for t in INLINE_TAG.findall(body) if t not in tags]
            first = next((l.strip().lstrip("#").strip() for l in body.split("\n")
                          if l.strip() and not l.strip().startswith(("---", "![", "%%"))), "")
            self.meta[n] = {
                "type": fm.get("type", "") if isinstance(fm.get("type"), str) else "",
                "tags": tags,
                "aliases": as_list(fm.get("aliases")),
                "summary": first[:120].replace("\t", " "),
            }
            for raw in self.links_of(n, body):
                if not raw.strip():
                    continue  # [[#titre]] : lien interne à la note
                dst, is_file, cands = self.resolve(raw, n)
                if dst:
                    if dst != n:
                        self.edges.add((n, dst))
                    if len(cands) > 1:
                        self.ambiguous.append((n, raw, cands))
                elif not is_file:
                    self.broken.append((n, raw))
        self._parsed = True
        return self

    def ref(self, ref):
        dst, _, cands = self.resolve(ref)
        if not dst:
            die(f"note introuvable : {ref}")
        if len(cands) > 1:
            print("ambigu, retenu : " + dst + " | candidats : " + " ; ".join(cands), file=sys.stderr)
        return dst


# ---------------------------------------------------------------- commandes graphe/recherche

def cmd_root(a):
    print(root())


def cmd_context(a):
    r = root()
    ctx = read_context(r)
    if not ctx:
        die(f"contexte absent : {TECH_DIR}/context.md")
    if a.key:
        if a.key not in ctx:
            die(f"clé absente de {TECH_DIR}/context.md : {a.key}")
        print(ctx[a.key])
        return
    for k, val in ctx.items():
        print(f"{k}\t{val}")
    projets = r / ctx.get("dossier_entreprise", "") / "4 Projets"
    if ctx.get("dossier_entreprise") and projets.is_dir():
        names = sorted(d.name for d in projets.iterdir() if d.is_dir() and not d.name.startswith("."))
        print("projets\t" + (" | ".join(names) if names else "(aucun)"))


def cmd_build(a):
    v = Vault(root()).parse()
    tech = v.root / TECH_DIR
    tech.mkdir(exist_ok=True)
    with open(tech / "catalog.tsv", "w", encoding="utf-8") as f:
        f.write("path\ttitle\ttype\ttags\taliases\tsummary\n")
        for n in v.notes:
            m = v.meta[n]
            f.write("\t".join([n, n.rsplit("/", 1)[-1], m["type"], ",".join(m["tags"]),
                               ",".join(m["aliases"]), m["summary"]]) + "\n")
    with open(tech / "graph.tsv", "w", encoding="utf-8") as f:
        f.write("source\ttarget\n")
        for s, t in sorted(v.edges):
            f.write(f"{s}\t{t}\n")
    print(f"{len(v.notes)} notes, {len(v.edges)} liens, {len(v.broken)} liens cassés, "
          f"{len(v.ambiguous)} liens ambigus -> {TECH_DIR}/catalog.tsv, {TECH_DIR}/graph.tsv",
          file=sys.stderr)


def cmd_search(a):
    v = Vault(root()).parse()
    terms = [fold(t) for t in a.terms]
    scored = []
    for n in v.notes:
        m = v.meta[n]
        title = fold(n.rsplit("/", 1)[-1])
        meta = fold(" ".join(m["tags"] + m["aliases"]))
        body = fold(v.text(n)) if not a.no_body else ""
        score, hits = 0, []
        for t in terms:
            s = 5 * (t in title) + 3 * (t in meta) + min(body.count(t), 5)
            if s:
                hits.append(t)
            score += s
        if score:
            scored.append((len(hits), score, n))
    scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
    for hits, score, n in scored[: a.limit]:
        print(f"{hits}/{len(terms)}\t{score}\t{n}")


def cmd_resolve(a):
    v = Vault(root())
    dst, is_file, cands = v.resolve(a.ref)
    if is_file:
        print("(pièce jointe)")
    elif not dst:
        die(f"note introuvable : {a.ref}")
    else:
        for c in (cands if len(cands) > 1 else [dst]):
            print(c)


def cmd_in(a):
    v = Vault(root()).parse()
    n = v.ref(a.ref)
    for s, t in sorted(v.edges):
        if t == n:
            print(s)


def cmd_out(a):
    v = Vault(root()).parse()
    n = v.ref(a.ref)
    for s, t in sorted(v.edges):
        if s == n:
            print(t)


def cmd_neighbors(a):
    v = Vault(root()).parse()
    start = v.ref(a.ref)
    up, down = defaultdict(set), defaultdict(set)
    for s, t in v.edges:
        down[s].add(t)
        up[t].add(s)
    print("niveau\tsens\tvia\tnote")
    for direction, adj in (("ascendant", up), ("descendant", down)):
        seen, frontier = {start}, [start]
        for depth in range(1, min(a.depth, 3) + 1):
            nxt = []
            for cur in frontier:
                for nb in sorted(adj[cur]):
                    if nb not in seen:
                        seen.add(nb)
                        nxt.append(nb)
                        print(f"{depth}\t{direction}\t{cur}\t{nb}")
            frontier = nxt


def cmd_broken(a):
    v = Vault(root())
    if a.files:
        for f in a.files:
            p = Path(f).expanduser()
            p = p if p.is_absolute() else v.root / p
            note = p.resolve().relative_to(v.root.resolve()).as_posix()
            note = note[:-3] if note.endswith(".md") else note
            _, body = split_frontmatter(p.read_text(encoding="utf-8"))
            for raw in v.links_of(note, body):
                if raw.strip():
                    dst, is_file, cands = v.resolve(raw, note)
                    if not dst and not is_file:
                        print(f"{note}\t{raw}")
                    elif len(cands) > 1:
                        print(f"{note}\t{raw}\tAMBIGU : " + " ; ".join(cands))
    else:
        v.parse()
        for s, t in v.broken:
            print(f"{s}\t{t}")


# ---------------------------------------------------------------- écritures

def check_name(name):
    errs = []
    base = name[:-3] if name.endswith(".md") else name
    if FORBIDDEN & set(base):
        errs.append("caractère interdit parmi " + "".join(sorted(FORBIDDEN)))
    if not re.fullmatch(r"[A-Za-z0-9 -]+ - \d{4}-\d{2}-\d{2}", base):
        errs.append("format attendu : '<idée principale> - YYYY-MM-DD', caractères [A-Za-z0-9 espace -]")
    return errs


def cmd_check_name(a):
    v = Vault(root())
    base = (a.name[:-3] if a.name.endswith(".md") else a.name).rsplit("/", 1)[-1]
    errs = check_name(base)
    if fold(base) in v.by_name:
        errs.append("une note porte déjà ce nom : " + " ; ".join(v.by_name[fold(base)]))
    if errs:
        die("nom refusé : " + base + "\n- " + "\n- ".join(errs))
    print("ok")


def cmd_add_raw(a):
    r = root()
    src = Path(a.src).expanduser()
    if not src.is_file():
        die(f"source introuvable : {src}")
    types = "|".join(SOURCE_TYPES)
    if not re.fullmatch(rf"({types}) \d{{4}}-\d{{2}}-\d{{2}} - [A-Za-z0-9 -]+\.[A-Za-z0-9]+", a.name):
        die(f"nom non conforme : {a.name} (attendu '<type> YYYY-MM-DD - <nom rapide>.<ext>', type parmi {types})")
    dest = r / TECH_DIR / "raw" / a.name
    if dest.exists():
        die(f"existe déjà, raw/ est immuable : {TECH_DIR}/raw/{a.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    print(f"{TECH_DIR}/raw/{a.name}")


def cmd_log(a):
    r = root()
    p = r / TECH_DIR / "log.md"
    p.parent.mkdir(exist_ok=True)
    if not p.exists():
        p.write_text("# Journal des écritures du skill wiki-llm\n\n"
                     "Chemins en clair (pas de [[liens]]) pour ne pas polluer le graphe Obsidian.\n\n",
                     encoding="utf-8")
    line = f"- {dt.date.today().isoformat()} {a.kind} — " + " ; ".join(a.paths) + "\n"
    with open(p, "a", encoding="utf-8") as f:
        f.write(line)
    print(line.strip())


# ---------------------------------------------------------------- kanban

def read_trigrams(r):
    p = r / TRIGRAMS_FILE
    rows = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").split("\n"):
            if not line.strip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and re.fullmatch(r"[A-Za-z]{3}", cells[0]) and cells[0].lower() != "tri":
                rows[cells[1].strip("/")] = cells[0].upper()
    return rows


def find_boards(r):
    boards = []
    v = Vault(r)
    trig = read_trigrams(r)
    for n in v.notes:
        text = v.text(n)
        fm, body = split_frontmatter(text)
        if fm.get("kanban-plugin") != "board":
            continue
        lanes = re.findall(r"^## (.+?)\s*$", body.split("%% kanban:settings")[0], re.M)
        folder = os.path.dirname(n)
        captures = [c for c in trig if os.path.dirname(c) == folder]
        boards.append({"board": n, "lanes": lanes, "folder": folder,
                       "capture": captures[0] if captures else "",
                       "trigram": trig.get(captures[0], "") if captures else ""})
    return boards


def cmd_boards(a):
    r = root()
    default = read_context(r).get("kanban_par_defaut", "")
    print("board\tcolonnes\tdossier de capture\ttrigramme\tdéfaut")
    for b in find_boards(r):
        mark = "oui" if b["board"] == default else ""
        print(f"{b['board']}\t{' | '.join(b['lanes'])}\t{b['capture'] or '-'}\t{b['trigram'] or '-'}\t{mark}")


def next_id(v, folder, prefix, width=3):
    rx = re.compile(rf"^{re.escape(prefix)}-(\d+) - ")
    mx = 0
    for n in v.notes:
        if folder and not n.startswith(folder + "/"):
            continue
        m = rx.match(n.rsplit("/", 1)[-1])
        if m:
            mx = max(mx, int(m.group(1)))
    return f"{prefix}-{str(mx + 1).zfill(width)}"


def french_now():
    d = dt.datetime.now()
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year} {d:%H:%M:%S}"


def cmd_ticket(a):
    r = root()
    v = Vault(r)
    board_ref = a.board or read_context(r).get("kanban_par_defaut")
    if not board_ref:
        die(f"pas de --board et pas de kanban_par_defaut dans {TECH_DIR}/context.md")
    board = v.ref(board_ref)
    b = next((x for x in find_boards(r) if x["board"] == board), None)
    if not b:
        die(f"pas un kanban (frontmatter 'kanban-plugin: board' absent) : {board}")
    if a.lane not in b["lanes"]:
        die(f"colonne '{a.lane}' absente de {board} ; colonnes : {' | '.join(b['lanes'])}")
    capture = (a.capture or b["capture"]).strip("/")
    if not capture:
        die("aucun dossier de capture connu pour ce kanban dans trigrams.md : passer --capture et --trigram")
    if not (r / capture).is_dir():
        die(f"dossier de capture introuvable : {capture}")
    trigram = read_trigrams(r).get(capture) or (a.trigram or "").upper()
    if not re.fullmatch(r"[A-Z]{3}", trigram):
        die(f"trigramme inconnu pour '{capture}' : passer --trigram XYZ (3 lettres), il sera ajouté à {TRIGRAMS_FILE}")
    title = a.title.strip()
    safe = re.sub(r"[#^\[\]]", "", re.sub(r'[\\/:*?"<>|]', "-", title)).strip()
    if not safe:
        die("titre vide")
    # ID calculé sur tout le dossier du kanban (un ticket déplacé hors capture garde son numéro)
    tid = next_id(v, b["folder"], trigram)
    name = f"{tid} - {safe}"
    note = f"{capture}/{name}"
    dest = r / f"{note}.md"
    body = Path(a.body_file).read_text(encoding="utf-8") if a.body_file else ""
    now = french_now()
    content = f"---\nCréée le: {now}\nModifiée le: {now}\nTicket: {tid}\n---\n{body.rstrip()}\n"
    card = f"- [ ] [[{note}]]"
    if a.dry_run:
        print(f"note : {note}.md\ncarte ({board} / {a.lane}) : {card}\n---\n{content}")
        return
    if dest.exists():
        die(f"existe déjà : {note}.md")
    board_path = r / f"{board}.md"
    data = board_path.read_text(encoding="utf-8")
    lane_rx = re.compile(rf"^## {re.escape(a.lane)}[ \t]*\r?\n(?:[ \t]*\r?\n)?", re.M)
    if not lane_rx.search(data):
        die(f"colonne '## {a.lane}' introuvable dans {board}")
    if capture not in read_trigrams(r):
        tp = r / TRIGRAMS_FILE
        with open(tp, "a", encoding="utf-8") as f:
            f.write(f"| {trigram} | {capture} | [[{b['folder']}]] |\n")
    dest.write_text(content, encoding="utf-8")
    board_path.write_text(lane_rx.sub(lambda m: m.group(0) + card + "\n", data, count=1), encoding="utf-8")
    print(f"{note}.md\n{card}  -> {board} / {a.lane}")


# ---------------------------------------------------------------- CLI

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("root").set_defaults(f=cmd_root)
    s = sp.add_parser("context"); s.add_argument("key", nargs="?"); s.set_defaults(f=cmd_context)
    sp.add_parser("build").set_defaults(f=cmd_build)
    s = sp.add_parser("search"); s.add_argument("terms", nargs="+")
    s.add_argument("-n", "--limit", type=int, default=25)
    s.add_argument("--no-body", action="store_true"); s.set_defaults(f=cmd_search)
    for name, fn in (("resolve", cmd_resolve), ("in", cmd_in), ("out", cmd_out)):
        s = sp.add_parser(name); s.add_argument("ref"); s.set_defaults(f=fn)
    s = sp.add_parser("neighbors"); s.add_argument("ref")
    s.add_argument("-d", "--depth", type=int, default=1); s.set_defaults(f=cmd_neighbors)
    s = sp.add_parser("broken"); s.add_argument("files", nargs="*"); s.set_defaults(f=cmd_broken)
    s = sp.add_parser("check-name"); s.add_argument("name"); s.set_defaults(f=cmd_check_name)
    s = sp.add_parser("add-raw"); s.add_argument("src"); s.add_argument("name"); s.set_defaults(f=cmd_add_raw)
    s = sp.add_parser("log"); s.add_argument("kind", choices=["ingest", "update", "ticket"])
    s.add_argument("paths", nargs="+"); s.set_defaults(f=cmd_log)
    sp.add_parser("boards").set_defaults(f=cmd_boards)
    s = sp.add_parser("ticket")
    s.add_argument("--board", help="titre ou chemin du kanban (défaut : kanban_par_defaut du contexte)")
    s.add_argument("--title", required=True)
    s.add_argument("--lane", default="Capture")
    s.add_argument("--body-file", help="fichier contenant le corps du ticket (markdown)")
    s.add_argument("--capture", help="dossier de capture, si absent de trigrams.md")
    s.add_argument("--trigram", help="trigramme à enregistrer si le dossier est inconnu")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(f=cmd_ticket)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
