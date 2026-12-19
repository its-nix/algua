# Algua — systemd packaging (research VPS)

The VPS installs the units listed in `vps-managed-units` from `main`: the deploy timer, the futures
idea loop, its watchdog and the blind holdout judge. The stock-platform jobs, the dashboard and the
leap/forage ideation units were deleted on 2026-12-14.

## Continuous deployment (research VPS)

`algua-deploy.timer` checks `origin/main` every 5 minutes. `deploy/scripts/algua-deploy.sh` (root)
fast-forwards `/home/algua/Projects/algua` to the newest `main` commit (first parent, up to 10
back) on which CI's `gate` job passed (CI runs on every push to `main`). A commit whose CI is still
running is skipped, so frequent merges cannot starve deploys, and a red commit is never deployed. It then runs `uv sync --frozen` as
Changes to `main` can install units as root on this host, so `main` stays protected.
Deploys are logged to `/var/lib/algua-deploy/deployed.jsonl`; a CI failure or dirty checkout fails
the unit (`systemctl --failed`). The futures idea loop merges this checkout's `HEAD` at the start
of each cycle. Units not in the list keep their host drop-ins and are installed by hand.

This deploys research code only.

Bootstrap once (later changes to these units arrive through the deploy itself):

```bash
sudo install -m 0644 deploy/systemd/algua-deploy.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now algua-deploy.timer
```

## The funnel's batch

`algua-funnel.timer` runs `algua funnel work` until the batch in `algua-funnel.service` is full; when a model
is at its limit it stops and goes on half an hour later. One-time host setup, as `algua`:

- the research panel in `~/algua-data/funnel/panel` (`algua funnel build-panel`; it ends at the sealed start);
- `~/.config/algua/drive.json`, the Google sign-in, and `~/.config/algua/funnel.env` with
  `ALGUA_DRIVE_FOLDER_ID`, `ALGUA_FUNNEL_WRITER` and `ALGUA_FUNNEL_CRITIC` (`provider/model`, first that
  answers; the two lists may not overlap). Both files mode 0600, neither in this repository;
- in `~/algua-data/funnel/work`: `tried.txt`, names of older ideas, and `links.json` from `algua funnel links`.

How far the batch is: the Ideas sheet, or `algua funnel report` with
`ALGUA_FUNNEL_LEDGER=~/algua-data/funnel/ledger/ledger.db` (the default). Once the batch is full the timer still
fires, reads the sheet and does nothing.

When it stands still, `journalctl -u algua-funnel` says why:

- `{"waiting": ...}` with each model's exit code (3: at its limit; 124: too slow): it tries again by itself;
- "the agent script fails": a failed unit that needs repair;
- `drive_unavailable`, `drive_auth` or `drive_schema`: a failed unit too; the next run tries again, but a refused
  sign-in or a deleted column (`id`, `pitch`) needs repair;
- three ideas that each crashed three times ("machine:" in the sheet), or six ideas in a row without a card: it
  refuses to go on until someone has looked. Deleting those files under `work/ideas` lets the sheet's rows bring
  the ideas back. A run that is cut off (a reboot, the six hours) counts as a crash of the idea it was at;
- six batches of pitches in a row that could not be used: the same; delete `work/unusable_pitches` to go on;
- "Google refused its row": only that row of the sheet is behind, the batch goes on.

An idea's code can read the research panel (2010 to 2023) and the ledger in its jail, and could forge its own result
there. So read the code of an idea at "review" before you approve it for the judge, which scores it again.
After a rebuild of the research panel, delete `work/facts.json`: it is made once from the panel.
A run by hand and the timer's never overlap: the second one stops with "lock is held by another process".

## Blind holdout judge (futures)

`algua-futures-judge.timer` runs `algua funnel judge` every 15 minutes as `algua-judge`, the only
user that can build or read a panel of the sealed years, with no network (PRD §9.2, roadmap E1).
The service runs the idea's code with no network, a private `/tmp` and only its own folder writable.
That is no full jail, so it runs only submissions that someone other than their writer has read, code
and research evidence both: candidates reach its mailbox through `algua/funnel/exam.submit`, and wait
there until the reviewer adds the ticket (the mailbox file's name without `.json`, a hash of the whole
submission) to the judge's own list:
`echo <ticket> | sudo -u algua-judge tee -a /var/lib/algua-judge/state/approved.txt`.

Full records stay private to the judge. The owner reads pass / fail / inconclusive with
`sudo cat /var/lib/algua-judge/state/owner.json`; aggregate counts come from
`algua funnel exam-summary`, run with sudo because the judge's folder is closed to everyone else.

One-time host setup:

```bash
sudo useradd --system --home /var/lib/algua-judge --shell /usr/sbin/nologin algua-judge
sudo usermod -aG algua algua-judge            # traverse /home/algua to the code and mailbox
sudo install -d -o algua-judge -g algua-judge -m 0700 /var/lib/algua-judge
# place the owned files under /var/lib/algua-judge/{markets-raw/<market>,mes-raw}, owned by algua-judge
sudo -u algua-judge env HOME=/var/lib/algua-judge ALGUA_FUNNEL_PANEL=/var/lib/algua-judge/panel \
  /home/algua/Projects/algua/.venv/bin/algua funnel build-panel \
  --raw-dir /var/lib/algua-judge --for-judge  # through funnel/forward.OWNED: rebuild after a top-up
sudo -u algua install -d -m 0755 /home/algua/algua-data/futures-ideas/holdout-inbox
```

On the research side the wall is code, not file permissions: `algua/markets/minutes.read` refuses any
read past the sealed start unless the operating-system user is `algua-judge`, but the research
user's own copies of the price files still include those years. Idea code must therefore run in a jail
that shows it only the research panel, which ends at the sealed start.
