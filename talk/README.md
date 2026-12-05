# Manual Labour: the AICAP 2027 talk

The 15-minute presentation for AICAP 2027 (NTU, Singapore, 27 to 29 January 2027).

[Open the slides in your browser](https://darrylteo.github.io/acdm-uml-agents/talk/talk.html), or download `talk.html` and open it in Chrome. It is one offline file.

## Presenting

- Next build: click, Right arrow, Space, Page Down, or one mouse-wheel notch. Back: Left arrow.
- `F` full screen, `P` presenter view with notes and a clock, `N` notes strip, `B` blank screen, `G` jump to any slide.
- Every number on the slides is read from the paper's results when the deck is built.

## Rebuilding

Edit the HTML, JavaScript, or CSS in [src/](src/). Run the following commands from the repository root. The checks and screenshots use Chrome. Set the `CHROME` environment variable if Chrome is installed at a custom path.

```sh
python talk/src/scripts/build.py
python talk/src/scripts/eval_deck.py
python talk/src/scripts/shoot.py --all-steps
```

The builder reads the paper numbers and released models, then writes `talk/talk.html` with the assets embedded.

## Licence

The authors’ original slide content is CC BY 4.0. The embedded fonts use the SIL Open Font License, and D3 uses the ISC licence. Third-party quotations and EUROCONTROL manual excerpts retain their original rights. The Hololive fan art is used under COVER’s derivative works guidelines and is excluded from the project’s licences.

- [Repository licence and third-party notices](../LICENSE)
- [Font and D3 licences](src/vendor/)
- [COVER derivative works guidelines](https://hololivepro.com/en/terms/)
