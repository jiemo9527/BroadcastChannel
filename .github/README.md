# Fork automation

## Docker validation and publication

- Main pushes, main-targeting pull requests and manual dispatches run lint, type checks, app tests and synchronization regression tests on Node 22.
- The Docker image is built once and started. HTTP checks verify static content and rejection of a forbidden static-proxy target without depending on Telegram availability.
- Only main (excluding pull request events) publishes that exact tested image as `ghcr.io/jiemo9527/broadcastchannel:main` and `:sha-<full commit SHA>`, then generates provenance.
- Candidate branches validate without publishing. Runtime Telegram channel/feed availability is outside these deterministic smoke checks.

## Upstream Sync

- Daily at 00:00 UTC, or manually on main, compare with `miantiao-me/BroadcastChannel:main`.
- Merge upstream into reserved branch `sync/upstream`, preserving this fork's `.github/` directory, and open/update one PR against main. No automatic main update or PR merge.
- Real business-code conflicts abort with the filenames; no force-push to main. Only the reserved candidate branch can be replaced, with an exact lease.
- Explicitly dispatch `docker.yml` for the candidate: pushes made with `GITHUB_TOKEN` do not trigger push workflows. Repeat runs reuse an unchanged candidate and its existing validation.
- Requires `contents: write`, `pull-requests: write`, `actions: write` and repository setting **Allow GitHub Actions to create and approve pull requests**. No personal token required.
- Review and merge the update PR only after validation. Main's push workflow then publishes the image.

## Local regression checks

```sh
python -m unittest discover -s .github/tests -v
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

On Windows with symlinks disabled, `CLAUDE.md` is a Git symlink placeholder; use `pnpm exec eslint . --ignore-pattern CLAUDE.md` rather than modifying that upstream symlink.
