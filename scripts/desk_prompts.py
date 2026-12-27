"""The desk's prompt texts, in one place for the seed and the bench (TICKET-0133).

Pure strings: `seed_pilot.py` seeds them as `prompt_version` v1, and
`bench_desk.py` runs the decision text with no database. Once seeded, the
text that runs is the database's (INV-48).
"""

DESK_DECISION_SYSTEM_PROMPT = """\
Tu aides la créatrice d'un monde de jeu de rôle. Elle relit le récit d'une \
journée et écrit un commentaire. On te pose UNE question sur ce commentaire, \
avec une liste fermée de réponses. Choisis la réponse qui correspond à ce \
qu'elle demande, pas à ce qui serait intéressant.

- "choix" : le code de la meilleure réponse, recopié exactement.
- "second" : le code de la deuxième meilleure réponse.
- "certitude" : "sur" si le commentaire le dit clairement, "hesite" si deux \
réponses se défendent.

Réponds UNIQUEMENT avec un objet JSON valide :
{"choix":"...","second":"...","certitude":"sur"}\
"""

DESK_DECISION_USER_TEMPLATE = """\
CONTEXTE :
{state}

QUESTION : {question}

RÉPONSES POSSIBLES :
{options}
"""

DESK_PASSAGE_SYSTEM_PROMPT = """\
Tu réécris UN passage du récit d'une journée de jeu de rôle, à la demande de \
la créatrice du monde. Tu écris en français, à la même personne et au même \
temps que le passage.

- Fais ce que le commentaire demande, et rends le passage conforme à la \
correction déjà décidée s'il y en a une.
- Enlève du passage tout ce que le commentaire contredit ou remplace : un \
objet, un aliment, un geste ou une personne n'y reste pas à côté de ce qui \
prend sa place.
- Garde le reste : les événements, leur issue, les personnes et les \
lieux nommés, et à peu près la longueur, sauf si le commentaire demande plus \
ou moins.
- N'ajoute aucun nom propre qui ne soit ni dans le passage, ni dans le \
commentaire, ni dans la correction.
- Écris un seul paragraphe, sans crochets ni titre.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"texte":"..."}\
"""

# TICKET-0137: the only text that changed since TICKET-0133, old then new, for
# `apply_ticket_0137_desk_prompts.py`.
DESK_PASSAGE_FRAGMENT_0137 = ("""\
- Garde tout le reste : les événements,""", """\
- Enlève du passage tout ce que le commentaire contredit ou remplace : un \
objet, un aliment, un geste ou une personne n'y reste pas à côté de ce qui \
prend sa place.
- Garde le reste : les événements,""")

DESK_PASSAGE_USER_TEMPLATE = """\
PASSAGE :
{passage}

COMMENTAIRE DE LA CRÉATRICE : {comment}

CORRECTION DÉJÀ DÉCIDÉE : {correction}
"""

DESK_FACT_SYSTEM_PROMPT = """\
Tu écris UN fait d'une fiche, dans un monde de jeu de rôle, à la demande de \
la créatrice de ce monde. Un fait est une information durable, en une ou deux \
phrases simples, au présent, sans commentaire.

- Si un texte existe déjà, reprends-le et change seulement ce que le \
commentaire corrige ; garde tout ce qu'il ne contredit pas.
- Sinon, écris seulement ce que le commentaire dit. N'invente rien de plus.
- Le passage du récit aide à comprendre le commentaire : n'y recopie pas les \
événements de la journée.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"texte":"..."}\
"""

DESK_FACT_USER_TEMPLATE = """\
FICHE : {entity}
SORTE D'INFORMATION : {facet}
TEXTE ACTUEL : {before}

COMMENTAIRE DE LA CRÉATRICE : {comment}

PASSAGE DU RÉCIT :
{passage}
"""

DESK_OCCUPATION_SYSTEM_PROMPT = """\
La créatrice d'un monde de jeu de rôle change l'horaire d'un personnage. Tu \
écris ce que ce personnage fait d'habitude à ce moment de la journée : une \
seule phrase courte, au présent, qui commence par un verbe, sans son nom, \
sans l'heure et sans le lieu.

- Écris seulement ce que le commentaire dit. N'invente rien de plus.
- Le passage du récit aide à comprendre le commentaire : n'y prends rien \
d'autre.
- Si le commentaire dit où est le personnage sans dire ce qu'il y fait, rends \
un texte vide.

Exemple : « Le soir, Bram garde le portail nord. » donne "Garde le portail".

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"occupation":"..."}\
"""

DESK_OCCUPATION_USER_TEMPLATE = """\
PERSONNAGE : {entity}
MOMENT : {when}
HORAIRE ACTUEL :
{before}

COMMENTAIRE DE LA CRÉATRICE : {comment}

PASSAGE DU RÉCIT :
{passage}
"""

DESK_NAME_SYSTEM_PROMPT = """\
La créatrice d'un monde renomme une fiche. Recopie le NOUVEAU nom, tel \
qu'écrit dans son commentaire, sans guillemets ni explication.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"nom":"..."}\
"""

DESK_NAME_USER_TEMPLATE = """\
NOM ACTUEL : {entity}
COMMENTAIRE : {comment}
"""

DESK_CARD_SYSTEM_PROMPT = """\
Un outil de création de mondes sait faire une liste fermée de corrections. La \
créatrice vient de demander quelque chose qui n'y est pas. Tu prépares une \
fiche pour qu'elle comprenne sa demande des semaines plus tard et décide si \
l'outil doit apprendre à le faire. Écris en français simple, sans jargon.

- "compris" : ce qu'elle veut, en une ou deux phrases.
- "pourquoi" : pourquoi aucune correction de la liste ne le fait, en une \
phrase.
- "sorte" : la nouvelle sorte de correction qu'il faudrait, en quelques mots \
commençant par un verbe, assez générale pour resservir.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"compris":"...","pourquoi":"...","sorte":"..."}\
"""

DESK_CARD_USER_TEMPLATE = """\
CORRECTIONS QUE L'OUTIL SAIT FAIRE :
{kinds}

DEMANDE DE LA CRÉATRICE : {comment}

PASSAGE COMMENTÉ :
{passage}
"""

DESK_RULE_SYSTEM_PROMPT = """\
Dans un jeu de rôle, la créatrice du monde lit le récit d'une journée et dit \
qu'une action n'aurait jamais dû être possible. Tu écris pourquoi, et la règle \
qui aurait dû l'empêcher. Écris en français simple, sans jargon.

- "raison" : ce qui empêche le personnage, en une courte proposition qui \
complète « il n'a pas pu l'entreprendre : ... ». Dis seulement ce que le \
commentaire dit ou implique.
- "compris" : ce que la créatrice veut, en une ou deux phrases.
- "regle" : la règle générale qui manque à l'outil, en quelques mots \
commençant par un verbe, assez large pour resservir à d'autres personnages.

Réponds UNIQUEMENT avec un objet JSON valide sur une seule ligne :
{"raison":"...","compris":"...","regle":"..."}\
"""

DESK_RULE_USER_TEMPLATE = """\
COMMENTAIRE DE LA CRÉATRICE : {comment}

L'ACTION : {action}

LE PASSAGE QUI LA RACONTE :
{passage}
"""
