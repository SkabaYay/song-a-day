# Song a Day

A public website that shows every visitor the same song each day, with its genre and popularity.

## Language

**Song**:
A title by a particular artist that has been chosen for a **Daily Pick**, including one later replaced. Different recordings of the same title by the same artist are the same song.
_Avoid_: Track, recording (a recording is one version of a song)

**Candidate**:
A title by a particular artist that could be chosen for a **Daily Pick**, but has not been.
_Avoid_: Spare song, result, match

**Daily Pick**:
The one **Song** assigned to a UTC date, together with its **Genre**, **Popularity Label** and **Listener Count**.
_Avoid_: Song of the day, selection

**Replaced Song**:
A **Song** the **Owner** removed from a **Daily Pick**. It can never be picked again.
_Avoid_: Deleted song, skipped song

**Genre**:
The curated musical category under which a **Daily Pick** was chosen.
_Avoid_: Tag, style

**Popularity Label**:
One of "Popular", "Moderate" or "Niche", determined by the **Listener Count**.
_Avoid_: Popularity score, tier

**Listener Count**:
The number of ListenBrainz users known to have listened to a **Daily Pick**'s **Song**. It is not a worldwide figure.
_Avoid_: Plays, listens, streams

**Clip**:
A short excerpt of a **Song** that a **Visitor** can play on the page. Not every Song has one.
_Avoid_: Preview, sample

**Visitor**:
A member of the public viewing the site without signing in.
_Avoid_: User

**Owner**:
The person who runs the site and can replace a **Daily Pick**.
_Avoid_: Admin
