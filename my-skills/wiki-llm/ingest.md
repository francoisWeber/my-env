# Ingest : persister une note mère et ses notes filles

## Déclencheurs

Uniquement sur demande explicite : "ajoute ça au wiki", "note ça dans le wiki", "verse ça à notre base de connaissance", "ingère ce document", et leurs variantes. N'écris jamais de ta propre initiative, et ne propose pas non plus spontanément de persister.

Matière possible :
- **une idée ou une réflexion** dictée par l'utilisateur : garde sa voix et ses formulations, et contente-toi de clarifier ;
- **un apprentissage issu de la discussion** : extrais la substance réutilisable (ce qui a été compris, les conclusions, les décisions, les pièges rencontrés), pas le déroulé de l'échange ;
- **un document** (PDF, URL) sur lequel l'utilisateur a travaillé avec toi.

## Principe

Chaque ingest produit **une note mère**, qui porte la réflexion. Tu la parcours ensuite concept par concept. Chaque concept suit l'un de ces trois sorts :

- **(a) Extraire** : le concept est nouveau dans le vault et mérite sa propre note. Tu crées une **note fille** `type: concept`, que la mère référence.
- **(b) Référencer** : une note existante explique déjà le concept. La mère la lie, là où le concept apparaît.
- **(c) Laisser** : le concept est trivial, trop vague ou hors sujet. Il reste en texte simple.

Zéro note fille, c'est un résultat normal. N'extrais pas pour le principe.

**Critères d'extraction** (tous requis) :
1. le concept est réutilisable hors du contexte de la mère ;
2. il peut s'expliquer seul, en quelques phrases au moins ;
3. aucune note existante ne le couvre déjà. Si une note proche existe, préfère (b), ou une mise à jour de cette note si elle a été créée par le skill.

Une note fille suit le même parcours : elle peut elle-même référencer l'existant. Tu n'extrais pas de petite-fille dans le même ingest : signale-la plutôt dans « Non retenus ».

## Procédure

`W=~/.claude/skills/wiki-llm/scripts/wiki.py`

1. **Brouillon de la mère.** Rédige la note mère complète (format dans [SKILL.md](SKILL.md)), sans liens pour l'instant. Choisis son `type` et un nom conforme.
2. **Repérage des concepts.** Liste les concepts présents dans la mère et dans ses filles potentielles.
3. **Inventaire.** Lance un query ([query.md](query.md)) pour **chaque** concept, élargissement par le graphe compris : c'est là que les ascendants et descendants des notes trouvées font apparaître des liens qu'une recherche plein texte ne voit pas. Ne garde un lien vers une note trouvée par le graphe que s'il apporte quelque chose au lecteur de la mère.
4. **Décision par concept**, (a), (b) ou (c), et placement des liens dans le texte.
5. **Dossier.** Les clés citées viennent de `$W context` (voir [SKILL.md](SKILL.md)).
   - **Note mère liée à un projet** : elle va dans `<dossier_entreprise>/4 Projets/<Projet>/` de l'entreprise actuelle, sauf si l'utilisateur nomme une autre entreprise. Déduis le projet de la discussion, en le cherchant parmi les projets listés par `$W context`. En cas de doute, demande. Si le projet n'existe pas encore, ajoute aux propositions la création de son dossier et de sa note d'accueil `<Projet>.md`. La note mère référence la note d'accueil du projet.
   - **Note mère sans projet** (réflexion personnelle, idée générale) : elle va dans le dossier thématique existant le plus proche de ses voisins pertinents. À défaut, demande à l'utilisateur.
   - **Note fille générique** (concept transposable hors de l'entreprise) : elle va dans `<dossier_concepts>/`. C'est le cas le plus fréquent. Avant de créer une note dans ce dossier, vérifie qu'il ne couvre pas déjà le concept sous un autre nom ou un alias.
   - **Note fille propre à l'entreprise** (système interne, décision d'équipe, convention maison) : elle va dans le dossier du projet.
   - **Règle de séparation** : une note de `<dossier_concepts>/` ne contient ni nom interne, ni chiffre, ni détail propre à une entreprise. Ce qui est spécifique reste dans la note mère.
6. **Liens retour**, avec parcimonie. Une note existante ne reçoit un lien vers la nouvelle note que si elle **utilise** le concept nouvellement expliqué : c'est typiquement une note fille qui comble un trou. Ne propose jamais de lien retour par symétrie.
7. **Vérification.** Exécute `$W check-name` sur chaque nouveau nom, et vérifie que chaque `[[cible]]` se résout avec `$W resolve`.
8. **Affichage** des propositions (format ci-dessous), puis **attente de la validation**. Tu n'écris rien avant.
9. **Écriture** des seules propositions validées (voir « Écriture »).

## Format des propositions

Numérote chaque proposition (`P1`, `P2`, etc.) pour que l'utilisateur puisse répondre par identifiant.

```
## Note mère
P1 — création — `ML/Quantization binaire pour HNSW - 2026-12-10.md`
<contenu complet, frontmatter compris>

## Notes filles
P2 — création — `ML/Distance de Hamming - 2026-12-10.md`
<contenu complet>
(ou « Aucune : <raison en une ligne> »)

## Références vers l'existant (déjà placées dans le texte ci-dessus)
P3 — [[ML/HNSW]] — explique le graphe navigable — trouvée par recherche
P4 — [[ML/Product quantization]] — alternative comparée dans la mère — descendant de [[ML/HNSW]]

## Modifications de notes existantes
P5 — lien retour dans `ML/Vector search benchmark.md` — elle compare des index sans expliquer la distance de Hamming
<diff minimal>

## Contradictions
<les deux versions, avec leurs sources> (ou rien)

## Non retenus
- « embedding » : déjà banal dans le vault, pas de note dédiée utile
```

Si l'utilisateur rejette une référence, le texte lié redevient du texte simple. S'il rejette une note fille, son lien dans la mère disparaît, et le concept reste expliqué en une phrase dans la mère si c'est nécessaire. Si les modifications demandées sont substantielles, réaffiche uniquement les parties concernées avant d'écrire.

## Notes existantes

- **Notes de l'utilisateur** (sans le frontmatter `type` du skill) : tu n'y fais que des **ajouts de liens**. Soit un lien inséré sur un mot déjà présent, soit une ligne dans `## Voir aussi`, créée en fin de note si besoin. Jamais de réécriture de sa prose ni de son frontmatter.
- **Notes créées par le skill** : tu peux les étendre ou les corriger. Relis la note d'abord, change le minimum, mets à jour `updated` et ne la renomme jamais.
- **Contradiction** avec une note existante : signale-la en exposant les deux versions. Ne l'écrase jamais en silence.

## Écriture

Pour les seules propositions validées, dans cet ordre :

1. **Sources** dans `_wiki/raw/`. Nom : `<type> <YYYY-MM-DD> - <nom rapide>.<ext>`, type parmi `discussion`, `PDF`, `URL`, `note`, `image`. Une source n'est jamais modifiée après sa création.
   - Fichier (PDF…) : `$W add-raw "<fichier>" "PDF 2026-12-10 - HNSW Malkov.pdf"`. La commande refuse un nom non conforme et n'écrase jamais rien.
   - URL : un `.md` qui contient uniquement l'URL.
   - Discussion : un `.md` avec un court résumé daté (questions posées, conclusions), 200 mots au plus. Crée-le seulement si la note mère a besoin d'une trace de sa provenance.
2. **Notes** : les filles d'abord, puis la mère, puis les modifications de notes existantes.
3. **Contrôle** : `$W broken "<note>"` sur chaque note créée ou modifiée. La sortie doit être vide. Corrige toute sortie avant de continuer. Si la correction touche une note qui ne figurait pas dans les propositions validées, fais-en une nouvelle proposition.
4. **Régénération** : `$W build`.
5. **Journal** : `$W log ingest "<chemin 1>" "<chemin 2>" ...`. Utilise `ingest` si au moins une note est créée, `update` si seules des notes existantes sont modifiées.

Termine par la liste des fichiers écrits, en `[[liens]]`, pour que l'utilisateur puisse les ouvrir dans Obsidian.
