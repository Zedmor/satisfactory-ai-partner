# In-game Foreman chat

Run a single adapter with `node bridge/game.mjs` from the repository root. Set
`FRM_URL` to the FRM HTTP origin, `FRM_PLAYER` to the exact allowed player
name, and `FRM_TOKEN` to the FRM write token in the process environment.
Starting this process explicitly enables polling and public chat replies.

After the initial history read, the player can send `@foreman design` for
the bundled HMF preset or `@foreman status <uuid>` for its job status.
For a custom production request, enter a part name and an items-per-minute rate,
for example `@foreman design Heavy Modular Frame at 2.5/min`. The adapter passes
the name and numeric rate to the designer for validation. If the designer throws
an error, chat receives “The designer could not complete this request.”

The adapter remembers handled messages for its process lifetime. If a reply
fails to post, send a fresh status command to check the job.

Run `node --test bridge/game.test.mjs` for the loopback-only HTTP test.
