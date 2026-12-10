# Query : rechercher dans le wiki

## Déclencheurs

- Demande explicite : "cherche dans le wiki", "as-tu une note sur le sujet ?", "que dit notre wiki ?", et leurs variantes.
- Appel interne par un ingest ([ingest.md](ingest.md)), pour faire l'inventaire de l'existant concept par concept.

## Procédure

`W=~/.claude/skills/wiki-llm/scripts/wiki.py`. Lance `$W build` d'abord si `_wiki/catalog.tsv` est absent ou si le vault a changé depuis sa dernière génération : c'est rapide.

1. **Termes.** Pour chaque sujet ou concept, liste les termes à chercher : le terme lui-même, ses synonymes, sa traduction FR/EN, son acronyme et sa forme développée. Le vault mélange le français et l'anglais.
2. **Recherche.** `$W search <terme> [<terme>...]` classe les notes par nombre de termes trouvés, puis par score : le titre pèse plus que les tags et les alias, qui pèsent plus que le corps. La recherche ignore les accents. Complète si besoin avec `grep -ril` sur le vault ou avec `grep` sur `_wiki/catalog.tsv`.
3. **Lecture.** Ouvre les meilleures candidates et ne garde que celles qui traitent vraiment du sujet. Une simple mention ne suffit pas.
4. **Élargissement par le graphe.** Pour chaque note retenue :
   ```bash
   $W neighbors "<chemin ou titre>" -d 1    # -d 2 si la branche s'avère riche
   ```
   - Les **ascendants** montrent où le concept est utilisé : applications, projets, tickets.
   - Les **descendants** montrent ce sur quoi il repose : notions plus fondamentales.

   Trie d'abord sur le titre et la colonne `via`, puis ouvre seulement les voisins prometteurs. Les kanbans, les fiches de personnes (`Bible/`) et les comptes rendus de réunion sont rarement des concepts : ignore-les, sauf si le sujet les concerne. Budget : environ 15 notes ouvertes par élargissement, et 3 niveaux au plus.

## Priorités

Lis le contexte avec `$W context`. Pour un concept, une note de `<dossier_concepts>/` fait référence. Pour un sujet de projet, cherche d'abord dans le dossier de l'entreprise actuelle. Les notes de `<entreprises_passees>/` servent de retours d'expérience : signale-les toujours comme telles, par exemple « chez un ancien employeur, [[...]] ».

## Réponse à l'utilisateur

- Cite les notes utilisées avec `[[chemin ou titre]]`.
- Distingue ce qui vient du wiki de ce que tu ajoutes par d'autres moyens.
- Si rien de pertinent n'est trouvé, dis-le, puis réponds par les moyens habituels.

## Résultat pour un ingest

Produis, **concept par concept**, un inventaire :
- les notes qui couvrent déjà le concept : référence directe, ou mise à jour possible si la note a été créée par le skill ;
- les notes trouvées par le graphe, avec leur chemin d'accès (« ascendant de X », « descendant de Y ») ;
- les doublons potentiels de la note à créer ;
- les contradictions entre le wiki et le nouveau contenu.

Les query ne sont pas journalisés.
