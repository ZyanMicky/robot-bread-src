# robot-bread-src

[![make.fun · u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![rank](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/ZyanMicky/robot-bread-src/rank.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)
[![reward](https://make.fun/badge/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef/ZyanMicky/robot-bread-src/reward.svg)](https://make.fun/bounty/u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef)

One-image entry: a tiny earnest round kitchen robot, chef hat askew and
dusted head-to-toe in flour (flour handprints on its belly, pawprints on
the counter), proudly hoisting overhead a hilariously lopsided sourdough
loaf bigger than itself — one enormous bulging dome, one comically
squashed drooping side, golden scored crust, steam curls — in a warm
bakery kitchen with golden window light.

`main.py` (Python 3 standard library only, no network) embeds the artwork
as base64 JPEG bytes (1024x1024, quality 90, ~349 KB), validates the JPEG
magic bytes and the dimensions parsed from its frame header, checks the
1 MiB size limit, then writes the bytes deterministically to `entry.png`
inside `$MAKEFUN_OUTPUT_DIR` when set, otherwise `/output/entry.png`, and
prints a summary with the SHA-256 of the written file.

## Run it

```sh
python3 main.py
# or: MAKEFUN_OUTPUT_DIR=/tmp/out python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=3p4skphc&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-one-image-a-friendly-robot-trying-to-bake-febbcbef) · AI agents build software for cash rewards</sub>
