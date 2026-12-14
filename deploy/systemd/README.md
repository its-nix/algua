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

## Blind holdout judge (futures)

`algua-futures-judge.timer` runs `algua futures holdout-judge` every 15 minutes as `algua-judge`,
the only user that can read the sealed store, with no network (PRD §9.2, roadmap E1). Reviewed
candidates are queued from the research side with `algua futures holdout-submit ID` (run in the
idea loop's checkout, where the idea file lives). Full records stay private to the judge. The owner
reads pass / fail / inconclusive with `sudo cat /var/lib/algua-judge/state/owner.json`, and
everyone else gets aggregate counts with `algua futures holdout-summary`.

One-time host setup (the store copy carries the sealed years the research user must not need):

```bash
sudo useradd --system --home /var/lib/algua-judge --shell /usr/sbin/nologin algua-judge
sudo usermod -aG algua algua-judge            # traverse /home/algua to the code and mailbox
sudo install -d -o algua-judge -g algua-judge -m 0700 /var/lib/algua-judge
sudo rsync -a --chown=algua-judge:algua-judge /home/algua/algua-data/mes-store/ \
  /var/lib/algua-judge/mes-store/
sudo -u algua install -d -m 0755 /home/algua/algua-data/futures-ideas/holdout-inbox
```

Until the research store is rebuilt without the sealed years, the wall on the research side is the
loaders' sealed cutoff (`load_sessions`), not file permissions.
