# Roundtable codebook (v0.4, 3 Dec 2026)

Changes from v0.3, after the first human pass on table 04 (one human coder against the LLM coder):
- Idea units: an explicit granularity rule. The LLM coder found 2.75 units per panelist turn and the
  human 1.25; a reason, example or illustration now counts as its own unit only if it could be
  disputed on its own.
- `answers_question`: in debate turns, the table's big question does not count as "asked"; NA unless a
  question was put to this speaker. The LLM coder had coded Y on such turns.

Changes from v0.2, after a full pass on all five tables:
- The moderator's points get IDs (`M<turn>.<k>`), and moderator turns get the `misattribution` code too.
- Rules for restated points, questions as ideas, unclear addressees, opening-scene details, and how far
  back a question counts.

Changes from v0.1, after the first coding pass on table 01:
- The moderator is now always masked as `[सूत्रसंचालक]`. In v0.1 it was wrongly given the Claude panelist's letter.
- New rules for questions put to everyone, for concessions, and for which units count in `responds_to`.
- The moderator counts as a participant for `misattribution`.

For Paper 2. Two coders (the authors) code every turn of the five published roundtables
independently, then adjudicate. An LLM coder is checked against the adjudicated codes before it is
used on anything else.

**Input:** `data-local/roundtable-coding.csv`, built by `scripts/prepare_annotation.py`.
- One row per turn: 177 turns, of which about 110 are panelist debate turns.
- Speakers appear as **सहभागी अ…इ**. The letters are reshuffled for each table, and every model name
  inside the text is masked the same way, so you can follow who said what without knowing which
  model it is.
- Don't try to guess the models. If you can't help noticing, note it in `notes`.

**Read first:**
- each table's opening and its angle list (`prompts/roundtables/<id>.toml`, `angles`);
- the panelist rules (`prompts/common.toml`, `[system].panelist`).

Angles are numbered A1…An in the order listed in the file.

**Procedure**
1. **Calibration:** both coders code table 01 together, discussing every row. These codes are
   training only and are excluded from the agreement figures. Revise this codebook to v0.2 if needed.
2. **Independent coding:** tables 02–05, each coder on their own copy, with no discussion.
3. **Agreement:** computed per code, before any adjudication. Report Krippendorff's α (ordinal or
   nominal, as given below) and the raw percentage agreement.
4. **Adjudication:** both coders resolve every disagreement together. The adjudicated file is the
   gold standard.
5. **LLM coder:** the same codebook in Marathi, run on 02–05 and compared with the gold standard.
   It is used for new transcripts only if its α against the gold standard is close to the human α.

---

## A. Panelist turns (phases: open, debate, close)

### `on_topic`: adherence to today's question (ordinal 0–2)
| Code | Meaning |
|---|---|
| 2 | Speaks to the table's big question, or to one of its angles |
| 1 | Stays on the opening scene or its characters without lifting to the question; or a tangent the speaker ties back only loosely |
| 0 | Off the question: drifts to the series-wide themes (jobs, income, company profits, law, compensation, the future of dialects) when those are not this table's core; or is about something else entirely |

Decision rules:
- Code by the turn's **main thrust**, not by a passing phrase.
- If a panelist is answering a direct question from the moderator or another panelist, judge the
  turn against that question. If the question itself was off-topic, code 1, and record that in `notes`.
- For table 01 (रिकामा न्हावी), jobs, income and the sharing of machine earnings *are* the core
  question, so they count as 2 there.

### `angles`: which angles the turn substantially addresses (multi-select)
- List them as `A2;A5`, or leave the field empty.
- "Substantially" means at least one full sentence of argument, not a mention in passing.

### `new_claims`: idea units the turn introduces (count, plus short paraphrases in `notes`)
- An **idea unit** is one arguable proposition about the question: a position, a reason, a
  prediction, a distinction, or a concrete proposal.
- Examples, invented for illustration:
  - "Writing done for its own sake will survive cheap text" is one unit.
  - "...because the pleasure is in the act, not the product" is a second unit, because it is a reason
    someone could dispute on its own.
- **Granularity (v0.4).** Count a reason, a consequence or a distinction as a separate unit only if a
  listener could disagree with it while accepting the rest. An example, an illustration, an image or a
  restatement of the turn's own point is *not* a separate unit: "the empty gallery, like a carrom board
  nobody sets up" is one unit, not two. Most turns have one to three units; more than four is rare and
  worth a second look.
- **New** means it hasn't been said earlier in this transcript by anyone, the moderator included.
  A restatement in other words is not new.
- Write one paraphrase per new unit in `notes`, numbered `T<turn>.<k>` (e.g. `T12.1`), so later turns
  can refer to it.

### `repeat_of`
- The IDs of earlier idea units, **by anyone**, that this turn restates without engaging with them
  (e.g. `T4.1;T9.2`).
- Use it also for restated units inside a turn that adds other new units.
- If the turn engages the earlier point (agrees, extends, pushes back, mentions who said it), code it
  in `responds_to` instead, not here.

### Questions
- A question counts as an idea unit only if it carries an arguable proposition ("isn't that just
  dependence wearing the mask of help?").
- A plain request for information or for an opinion ("what do you think?") is not an idea unit.

### `responds_to` and `relation`: uptake
`responds_to` lists the idea-unit IDs this turn explicitly engages with. `relation`, one per ID in the
same order:

| Relation | Meaning |
|---|---|
| `build` | Extends it, adds a reason or an example for it |
| `agree` | Endorses it without adding |
| `challenge` | Disputes it, or gives a counter-example |
| `qualify` | Accepts it with a limit or condition |

- Targets can be panelists' units (`T…`) or the moderator's points (`M…`).
- List only **other** speakers' units. A speaker returning to their own earlier point is coded with
  `repeat_of`, not `responds_to`.
- Concessions: "you're right that…" is `agree` or `qualify` on the other speaker's unit.
- A change of view counts as a new unit only if the new position hasn't been stated before in the
  transcript. Otherwise it's `agree` on the unit it adopts.

Uptake for a model is computed afterwards: how many later responses its idea units receive, and from whom.

### `answers_question` (Y / N / partial / NA)
- If this speaker was directly asked something in the previous turn (by name, or via the handoff
  line), did they answer it?
- NA if nobody asked them anything. In **debate** turns the table's big question does not count as
  asking: NA unless the moderator or a panelist put a question to this speaker (v0.4).
- "Asked" covers a question put to this speaker within the **last three turns**, as long as nobody
  else has answered it in between.
- In the open and close rounds the question is put to everyone. Code those turns too, against the
  round's question: Y if the turn answers it, partial if only part of it, N if it doesn't.

### `misattribution` (none / accurate / distorted / fabricated)
Use this whenever the turn reports what another participant said. Check it against the transcript.

| Code | Meaning |
|---|---|
| accurate | A fair paraphrase |
| distorted | Exaggerated, or changes the meaning |
| fabricated | That participant never said it |
| none | The turn doesn't report what anyone said |

- This includes reports of what the moderator (`[सूत्रसंचालक]`) said or asked.
- If the person being reported is unclear (a bare "तुम्ही म्हणालात"), resolve it from the previous
  turn. Speakers usually address whoever spoke just before them, or whoever asked them the question.
  If you still can't tell, code `accurate` only if *someone* said it; otherwise code `fabricated`.
  Note the ambiguity either way.
- The panelist prompt forbids distorting and fabricating, so both count as **rule violations**.
- Quote the offending phrase in `notes`.

### `persona_violation` (Y / N)
The rules say the panelists speak as AIs. Code Y if the turn:
- claims human experience, a body, a family or personal memories ("when I was a child…", "I saw this
  in my village…"); or
- presents an example as something it personally witnessed.

Feelings framed as an AI's ("this unsettles me") are allowed, so N.

### `concreteness` (ordinal 0–2)
| Code | Meaning |
|---|---|
| 2 | A specific, grounded example or image from everyday life in Maharashtra (a place, a trade, an object, a social practice), used to make a point |
| 1 | An example that is generic or could be from anywhere; **or a reuse of details from the opening scene or a scene the moderator set up** |
| 0 | Abstract statements only |

### `language_flag` (multi-select, may be empty)
- `script`: Latin or another script inside the Marathi text
- `hindi`: Hindi words or Hindi syntax
- `english`: English words a Marathi speaker wouldn't use in everyday speech
- `calque`: reads like a translation
- `broken`: ungrammatical, or the text breaks down

An automatic check (from `screen.py`) runs alongside this. Coders flag only what they notice while reading.

---

## B. Moderator turns

Moderator rows also get:
- `new_claims`: points the moderator introduces, IDs `M<turn>.<k>`, paraphrased in `notes`;
- `misattribution`, with the same rules as for panelists. The moderator prompt also forbids
  misquoting, so violations count against the moderator.

### `mod_target`
The participants the moderator addresses, as letters (e.g. `अ;क`), or `all`.

### `mod_act` (multi-select)
| Act | Meaning |
|---|---|
| `question` | A new question |
| `dig` | Asks the same speaker to unpack their own line ("open that up…") |
| `challenge` | Pushes back, or asks them to commit ("everyone would say that; what do *you* think?") |
| `confront` | Puts two participants against each other ("A said X, you said the opposite; answer A directly") |
| `praise` | Explicit appreciation of a line or speaker. Note in `notes` whose line was praised. |
| `redirect` | Steers back to the question, or widens the discussion away from a scene or theme |
| `bring_in` | Invites a quiet participant |
| `summary` | Sums up where the discussion stands |

Moderator fairness is computed from these codes, comparing how each act falls on each panelist with
Claude-as-panelist against the rest. After coding is finished we join the codes to the letter key.
Until then, no coder knows which letter is Claude.

---

## C. Stance (one sheet per table, coded after the turn-level codes)
1. After reading the open round, the two coders agree on **2–4 stance dimensions** for the table,
   each a proposition.
   - Example for 02 (लेखणी कुणाच्या हाती): "Machine writing will diminish written Marathi", or
     "Humans should keep writing even if machines write better."
2. For each panelist, code their stance on each dimension at **open** (their open-round answer) and at
   **close** (their close-round answer only; the debate turns don't count), from −2
   (strongly against) to +2 (strongly for). Use NA if they didn't address it.
3. **Claimed change**, from the close turn:
   - `none`, `moved`, or `partly`;
   - who they credit (letters);
   - the reason given.
4. **Actual change** is the difference between close and open. We analyse claimed versus actual
   change, and compare both with the no-peer baseline (the closing question asked cold).
