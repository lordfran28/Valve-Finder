# Reading a scanned sheet

These are the programs that read a printed piano/vocal sheet and give back the
melody, bar by bar, so a trumpet part can be built from it without anyone
guessing at the notes.

Reading a scan by eye puts wrong notes on the page. This reads the picture
instead: it finds the staff lines, rubs them out, matches the noteheads,
measures the stems, beams, dots and rests, and adds up every bar. **A bar that
does not come to the full measure is flagged**, and a flagged bar is read by
hand from a blown-up picture before it goes anywhere. That check is the whole
point: it is what keeps wrong notes off the page.

## Reading a song

    import songread
    songread.run('sheet.pdf', [17, 18, 19], fifths=-1)

`fifths` is the key signature (−1 = one flat, +2 = two sharps). Each page's
treble staves are read in turn and every bar is printed with its total and its
notes. Where a song changes key part-way, read each stretch on its own with
`treble=[[0, 2]]` and the key it is in.

## Looking at a flagged bar

    import barzoom
    barzoom.zoom('sheet.pdf', 18, 6, 1298, 1914, 'bar.png')

That writes a blown-up picture of one bar with every pitch line named down the
side, so the bar can be settled for certain.

## The pieces

- `scan.py` — the page, the staff lines, and rubbing them out.
- `scan2.py` — stems, beams, flags, dots, barlines.
- `scan3.py` — noteheads, by template match; whole notes and hollow ones too.
- `scan4.py` — rests, and splitting the events into bars.
- `scan5.py` — where the music starts, graces, chords, ties, accidentals.
- `chordtop.py` — the tune is often the top of a chord. On a poor scan the
  upper notehead fills in and only the one underneath is found, which is the
  wrong note. This looks at a narrow upright strip of the staff and takes the
  top of the stack.
- `scanread.py` — puts it together for one staff, and the two repairs that save
  most flagged bars: two voices in one staff, and a triplet the reader cannot see.
- `songread.py` — a whole song, page by page.
- `scantok.py` — the bars as tokens for `tokpiece.py`.
- `verify.py` — reads a published song again from its scan and says where it differs.

## songs/

One file per song: title, composer, key, time, tempo, the group it belongs to
on the shelf, the lead paragraph, and the bars as tokens. `tokpiece.py` builds
and publishes from these.

## What it cannot do yet

- A staff where the melody is written as arpeggiated chords: it gives the top
  of each chord, which is the arrangement, not always the sung line.
- Songs whose scan is too coarse for the noteheads to come out whole.
- Repeat marks, endings and D.S. al Coda: the playing order is written out by
  hand into the song file.
