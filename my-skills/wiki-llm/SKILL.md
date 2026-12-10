---
name: wiki-llm
description: Interroger et alimenter le wiki personnel de l'utilisateur (vault Obsidian), et y créer des tickets kanban. Query quand l'utilisateur demande explicitement une recherche ("cherche dans le wiki", "as-tu une note sur le sujet ?", "que dit notre wiki ?"). Ingest quand il demande explicitement d'y persister une idée, une réflexion, un apprentissage ou un document ("ajoute ça au wiki", "note ça dans le wiki", "verse ça à notre base de connaissance", "ingère ce document"). Ticket quand il demande explicitement un ticket ("crée un ticket", "mets ça dans le kanban", "ajoute une carte au GTD"). Ne jamais déclencher sans demande explicite.
---

# LLM Wiki

Le wiki est le vault Obsidian de l'utilisateur : un graphe de notes markdown reliées par des liens `[[...]]`, dans l'esprit Zettelkasten (notes atomiques qui se référencent). Il sert à persister ses idées, ses réflexions et ce qu'il apprend, notamment en discutant avec toi, pour ne pas avoir à les redériver.

Trois opérations. Lis le fichier de l'opération avant d'agir :
- **Query** (rechercher) : [query.md](query.md).
- **Ingest** (persister une note mère et ses notes filles) : [ingest.md](ingest.md). Un ingest commence toujours par un query.
- **Ticket** (carte de kanban) : [ticket.md](ticket.md).

## Racine et périmètre

Racine : `$WIKI_ROOT`, par défaut `~/Obsidian-claude`. Résous-la en premier :

```bash
W=~/.claude/skills/wiki-llm/scripts/wiki.py
$W root
```

Utilise le chemin absolu obtenu avec les outils de lecture et d'écriture, qui n'acceptent pas `$VAR`. Toutes les sous-commandes de `wiki.py` prennent et renvoient des chemins **relatifs au vault, sans `.md`** (par exemple `ML/SIGIR 2025/SIGIR - mes notes`). La liste des sous-commandes est dans `$W --help`.

Le vault entier fait partie du wiki : les notes écrites à la main par l'utilisateur comme celles créées par ce skill. Les éléments suivants sont exclus :
- **interdits en écriture et ignorés** : `.obsidian/`, `.trash/`, les fichiers `.sync_*` et `config/` (scripts et templates Templater) ;
- **réservé au skill** : `_wiki/`, qui contient les fichiers techniques.

## Contexte du vault : entreprise, projets, concepts

Le vault documente surtout des **projets menés en entreprise**. Le contexte est décrit dans `_wiki/context.md`, que l'utilisateur maintient. Lis-le au début de chaque opération avec `$W context`, qui liste aussi les projets existants. Ne code jamais en dur le nom de l'entreprise : il change quand l'utilisateur change d'employeur.

| Clé | Sens |
|---|---|
| `entreprise_actuelle` | l'employeur actuel. **Sans mention contraire, tout projet évoqué est un projet de cette entreprise.** |
| `dossier_entreprise` | son dossier dans le vault. Les projets sont dans `<dossier_entreprise>/4 Projets/<projet>/` |
| `entreprises_passees` | le dossier des anciens employeurs, un sous-dossier par entreprise, avec la même structure |
| `dossier_concepts` | les notes de concepts génériques, indépendantes de toute entreprise |
| `kanban_par_defaut` | le kanban de l'entreprise actuelle, qui sert aussi de todo du jour |

Organisation qui en découle :
- **Une entreprise** = un dossier, un kanban `0 GTD`, un dossier de tickets `0 Capture/` et un trigramme dans `trigrams.md`.
- **Un projet** = un dossier `<dossier_entreprise>/4 Projets/<Projet>/`, qui contient sa **note d'accueil** `<Projet>.md`. Ce nom est une exception à la règle de nommage ci-dessous : il ne porte pas de date. La note d'accueil donne en quelques lignes le but du projet et ses liens clés. Les notes du projet la référencent.
- **Un concept générique** (algorithme, méthode, notion technique ou métier transposable ailleurs) va dans `<dossier_concepts>/`, jamais dans le dossier d'une entreprise : il reste ainsi réutilisable d'un employeur à l'autre. Un autre agent peut alimenter ce dossier en parallèle. Relance donc `$W build` avant chaque inventaire.
- Les notes des **anciennes entreprises** sont une source légitime de retours d'expérience. Quand tu en cites une, signale toujours qu'elle vient d'un ancien employeur, pour ne pas mélanger les contextes. N'y écris rien, sauf demande explicite.

## Fichiers techniques : `_wiki/`

Ces fichiers servent à la recherche. Ils sont dérivés, sauf `raw/`, qui est immuable :

| Fichier | Contenu | Mise à jour |
|---|---|---|
| `_wiki/context.md` | contexte du vault (voir plus haut), **maintenu par l'utilisateur** | à la main |
| `_wiki/catalog.tsv` | une ligne par note : chemin, titre, type, tags, alias, première ligne | `$W build` |
| `_wiki/graph.tsv` | arêtes `source<TAB>cible` entre notes | `$W build` |
| `_wiki/log.md` | journal des écritures du skill, en chemins bruts | `$W log` |
| `_wiki/raw/` | sources immuables (PDF, URL, résumés de discussion) | `$W add-raw` ou création directe |

Ne modifie jamais `catalog.tsv` ni `graph.tsv` à la main, ni `context.md` sans demande explicite. Aucun fichier de `_wiki/` ne contient de `[[lien]]`, pour ne pas fausser la vue graphe ni le panneau des backlinks d'Obsidian. Si `catalog.tsv` est absent ou date d'avant des modifications du vault, lance `$W build` avant une recherche.

## Sens des liens

`A → B` (A contient `[[B]]`) signifie que **A s'appuie sur B** : B explique un concept que A utilise.
- **Descendants** de A : les notes que A référence (`$W out A`).
- **Ascendants** de A : les notes qui référencent A (`$W in A`). C'est ce qu'Obsidian affiche dans le panneau des backlinks.
- `$W neighbors A -d 2` donne les deux, sur deux niveaux, en précisant par quelle note chaque voisin a été atteint.

Une note fille extraite d'une note mère est un descendant de la mère. La fille ne contient **pas** de lien vers sa mère : le panneau des backlinks montre déjà le lien, et un lien retour inverserait la relation.

## Nommage des notes créées par le skill

Format : `<idée principale> - <YYYY-MM-DD>.md`, avec la date de création. Caractères autorisés : `A-Z a-z 0-9`, espace et tiret. Pas d'accents ni d'autre ponctuation : la date garantit l'unicité du nom, et le jeu de caractères restreint évite de casser les liens. Vérifie chaque nom avec `$W check-name "<nom>"`. Une note n'est jamais renommée.

Les notes existantes de l'utilisateur gardent leur nom, quel qu'il soit. Les tickets suivent leur propre convention, décrite dans [ticket.md](ticket.md).

## Format des notes créées par le skill

```markdown
---
type: idee | reflexion | apprentissage | concept
tags: [vespa, hnsw, quantization]
sources: ["_wiki/raw/discussion 2026-12-10 - tuning HNSW.md"]
created: 2026-12-10
updated: 2026-12-10
---
Texte concis, un seul sujet, en prose. Les concepts sont liés là où ils apparaissent :
la [[Quantization binaire - 2026-11-13|quantization binaire]] réduit la mémoire de HNSW…
```

- `type` :
  - `idee` : une piste, une intuition ;
  - `reflexion` : un raisonnement ou un arbitrage ;
  - `apprentissage` : ce que l'utilisateur a compris, souvent au fil d'une discussion ;
  - `concept` : une notion expliquée de façon autonome. C'est le type typique d'une note fille.
- `tags` : mots-clés en minuscules sans espaces (`kebab-case`). Ils sont natifs dans Obsidian et indexés par `catalog.tsv`. Réutilise d'abord les tags déjà présents dans le vault (colonne `tags` de `catalog.tsv`).
- `sources` est facultatif. `updated` est modifié à chaque modification de la note.
- Un seul sujet, **500 mots au plus** (les équations LaTeX ne comptent pas). Au-delà, extrais un concept dans une note fille.
- Les liens se placent **dans le texte**, là où le concept apparaît, avec un alias `[[Titre|texte]]` si besoin. Une section `## Voir aussi` en fin de note n'accueille que les liens qui n'ont pas trouvé leur place dans le texte.
- Pour lier une note dont le nom existe en double dans le vault (ce qu'indique `$W resolve`), utilise son chemin complet : `[[ML/SPLADE]]`.
