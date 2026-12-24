# The songs table holds only used songs

A song must never repeat, and a song the owner replaced must never come back. We treat every row in `songs` as used: a song is added only when it is chosen for a daily pick, and its row stays if it is replaced. This lets one unique key on the normalised title and artist enforce both rules.

## Considered Options

- **A separate table or flag for banned songs**: rejected because it adds a second place to check without preventing anything the unique key doesn't.

## Consequences

- Never store spare candidates in `songs`; doing so would permanently ban them.
- A song with no daily pick is a replaced song, not an orphan to clean up.
