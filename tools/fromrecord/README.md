# A part from the record

How Blue Eyes was made (December 2026), to be done the same way for the next songs.
Input: the full song and the vocal (or trumpet) stem from Moises. Run everything in a
scratch folder that holds `voc16.wav`, `voc22.wav` (the stem) and `mix22.wav` (the song).

1. `crepe_run.py` — the sung pitch every 10 ms (CREPE, full model; about three minutes
   of work per minute of song on two cores).
2. `notes.py` — the record's tuning and the voiced frames.
3. `acc.py` — the band without the voice (song minus stem) and its tempo.
4. `grid.py`, then `phase.py` — a steady beat grid, then where the chords change in each
   bar. That shows the real downbeat and any odd bar (Blue Eyes has a three-beat bar in the
   break before the second verse). Put the bar layout in `g2.py`.
5. `slots2.py` and `zoom2.py` — the singing laid out bar by bar, eighth by eighth, and as
   pictures with the grid. Read the melody from these into a file like
   `blue_eyes_melody.py`: the melody played straight, scoops, falls and wobbles left out;
   where the voice sits between two notes, the band's chord decides.
6. `verify2.py` — every written note checked against the singing near where it's written,
   and every held sung note checked for a written one.
7. `build.py` — the MusicXML (concert pitch, trumpet octave, the record's tempo and bars).
   `lock.py` locks it to the singer key with the public half in `assets/voice-key.json`.
