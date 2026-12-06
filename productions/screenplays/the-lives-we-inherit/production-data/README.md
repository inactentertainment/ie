# Production data workflow
Read AGENTS.md first. Run from repository root:

`python productions/screenplays/the-lives-we-inherit/production-data/validate.py`

`python productions/screenplays/the-lives-we-inherit/production-data/validate.py --impact LWI-C003`

Copy revision-template.json into a dated revision file, fill all 13 dispositions and actual approval reference, then run validator with --revision PATH. Blocked areas fail validation; do not claim completion. The impact report includes provisional identity groups, existing scene links, cue links and all 13 review areas. Missing links may exist; creative text must be reviewed manually. This does not automatically rewrite prose or publish pages. The existing alternate treatment remains separate. Current database is provisional, not verified genealogy. Never put private family details in a public repository.
