# Ticket : créer une carte dans un kanban du vault

## Déclencheurs

Uniquement sur demande explicite : "crée un ticket", "mets ça dans le kanban", "ajoute une carte au GTD", "fais-en un ticket", et leurs variantes. Le ticket peut être demandé seul, ou juste après un ingest pour transformer une idée en action.

## Convention

On reproduit le template Templater `GTD` du vault (`config/templates/GTD.md`) :
- un kanban (plugin Obsidian Kanban) est une note dont le frontmatter contient `kanban-plugin: board`. Chaque colonne est un titre `## <colonne>` ;
- à côté du kanban se trouve un **dossier de capture**. Le tableau de `trigrams.md`, à la racine du vault, associe à ce dossier un **trigramme** (`ABC`, etc.) ;
- un ticket est une note `<TRI>-<n> - <titre>.md` placée dans le dossier de capture, avec ce frontmatter :
  ```
  ---
  Créée le: jeudi 10 décembre 2026 22:15:54
  Modifiée le: jeudi 10 décembre 2026 22:15:54
  Ticket: ABC-109
  ---
  ```
- la carte `- [ ] [[<dossier de capture>/<nom du ticket>]]` est insérée **en tête** de la colonne, `Capture` par défaut.

Le titre d'un ticket peut contenir des accents et de la ponctuation. Le script remplace `\ / : * ? " < > |` par `-` et retire `# ^ [ ]`, comme le template. L'identifiant vaut le plus grand numéro trouvé dans **tout le dossier du kanban**, plus un : un ticket déplacé hors du dossier de capture, dans un dossier de projet par exemple, garde ainsi son numéro réservé.

## Procédure

`W=~/.claude/skills/wiki-llm/scripts/wiki.py`

1. **Kanban et colonne.** Il y a un kanban par entreprise. Sans mention contraire, utilise celui de l'entreprise actuelle : `kanban_par_defaut` dans `$W context`. C'est aussi ce que fait `$W ticket` si tu omets `--board`. `$W boards` liste tous les kanbans avec leurs colonnes, leur dossier de capture et leur trigramme. N'utilise le kanban d'une ancienne entreprise que si l'utilisateur le demande. Si le dossier de capture ou le trigramme manque, demande-les : le script ajoutera la ligne correspondante à `trigrams.md`.

   Le kanban sert aussi de **todo du jour**. Colonne `Capture` par défaut ; colonne `Aujourd'hui` si l'utilisateur dit « aujourd'hui », « pour ce matin », « à faire dans la journée », etc. (`--lane "Aujourd'hui"`).
2. **Rédaction.** Choisis un titre court, à l'infinitif ou sous forme de question, comme les tickets existants. Le corps contient :
   - le projet concerné, sous la forme `Projet : [[<Projet>]]` qui pointe vers sa note d'accueil, si le ticket relève d'un projet ;
   - une ligne de contexte : pourquoi ce ticket ;
   - le résultat attendu ou la prochaine action ;
   - des liens `[[...]]` vers les notes du wiki qui le motivent, en particulier la note mère si le ticket suit un ingest.

   Vérifie chaque lien avec `$W resolve`.
3. **Aperçu.** Écris le corps dans un fichier temporaire, puis :
   ```bash
   $W ticket --title "<titre>" --body-file /tmp/ticket.md --dry-run
   # options : --board "<kanban>"  --lane "<colonne>"  --capture "<dossier>" --trigram XYZ
   ```
   Montre à l'utilisateur le nom de la note, son contenu et la carte avec sa colonne. Attends sa validation.
4. **Création.** Relance la même commande sans `--dry-run`. La commande refuse d'écraser une note existante et échoue si la colonne est introuvable.
5. **Suite.** `$W log ticket "<chemin du ticket>"`, puis `$W build`.

Le kanban peut être ouvert dans Obsidian pendant l'écriture : Obsidian recharge le fichier. Ne touche jamais au bloc `%% kanban:settings` en fin de fichier.
