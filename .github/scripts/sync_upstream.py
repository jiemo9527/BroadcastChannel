"""Prepare an upstream update PR without overwriting main or fork automation."""
import json
import os
from pathlib import Path
import subprocess


def git(repo, *args, check=True):
    result = subprocess.run(["git", "-C", str(repo), *args], text=True, capture_output=True)
    if check and result.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stdout}{result.stderr}")
    return result


def output(repo, *args):
    return git(repo, *args).stdout.strip()


def ancestor(repo, older, newer):
    return git(repo, "merge-base", "--is-ancestor", older, newer, check=False).returncode == 0


def prepare_candidate(repo, upstream, upstream_branch, target_branch, candidate_branch):
    repo = Path(repo)
    git(repo, "fetch", "origin", f"+refs/heads/{target_branch}:refs/remotes/origin/{target_branch}")
    git(repo, "fetch", upstream, f"+refs/heads/{upstream_branch}:refs/remotes/upstream/{upstream_branch}")
    base = f"origin/{target_branch}"
    source = f"upstream/{upstream_branch}"
    source_sha = output(repo, "rev-parse", source)
    result = {"changed": False, "push_needed": False, "upstream_sha": source_sha}
    if ancestor(repo, source, base):
        return result

    remote_ref = f"refs/heads/{candidate_branch}"
    existing = output(repo, "ls-remote", "origin", remote_ref)
    expected = existing.split()[0] if existing else ""
    if expected:
        git(repo, "fetch", "origin", f"+{remote_ref}:refs/remotes/origin/{candidate_branch}")
        if ancestor(repo, base, expected) and ancestor(repo, source, expected):
            git(repo, "checkout", "-B", candidate_branch, expected)
            return {**result, "changed": True, "head_sha": expected, "expected_sha": expected}

    git(repo, "checkout", "-B", candidate_branch, base)
    merged = git(repo, "merge", "--no-commit", "--no-ff", source, check=False)
    # Fork automation is deliberately maintained here, not by the upstream repo.
    git(repo, "restore", f"--source={base}", "--staged", "--worktree", "--", ".github")
    conflicts = output(repo, "diff", "--name-only", "--diff-filter=U")
    if conflicts or (merged.returncode and not (repo / ".git/MERGE_HEAD").exists()):
        git(repo, "merge", "--abort", check=False)
        raise RuntimeError(f"Upstream sync needs manual resolution: {conflicts or merged.stderr}")
    git(repo, "-c", "core.hooksPath=", "commit", "-m", f"chore: sync upstream {source_sha[:12]}")
    return {
        **result, "changed": True, "push_needed": True,
        "head_sha": output(repo, "rev-parse", "HEAD"), "expected_sha": expected,
    }


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True).strip()


def main():
    repository = os.environ["GITHUB_REPOSITORY"]
    repo = Path(os.environ["GITHUB_WORKSPACE"])
    target = "main"
    branch = "sync/upstream"
    git(repo, "config", "user.name", "github-actions[bot]")
    git(repo, "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    result = prepare_candidate(repo, "https://github.com/miantiao-me/BroadcastChannel.git", "main", target, branch)
    summary = "Upstream is already included; no update required."
    if result["changed"]:
        if result["push_needed"]:
            git(repo, "push", f"--force-with-lease=refs/heads/{branch}:{result['expected_sha']}",
                "origin", f"HEAD:refs/heads/{branch}")
        pulls = json.loads(gh("pr", "list", "--repo", repository, "--head", branch,
                             "--base", target, "--state", "open", "--json", "number,url"))
        if pulls:
            url = pulls[0]["url"]
        else:
            url = gh("pr", "create", "--repo", repository, "--head", branch, "--base", target,
                     "--title", "chore: sync upstream BroadcastChannel",
                     "--body", "Merge upstream main after reviewing the diff and passing checks. "
                     "Fork-owned .github automation is preserved. This PR is not auto-merged.")
        # GITHUB_TOKEN pushes do not trigger push workflows; explicitly validate this ref.
        runs = json.loads(gh("run", "list", "--repo", repository, "--workflow", "docker.yml",
                             "--branch", branch, "--commit", result["head_sha"], "--event", "workflow_dispatch",
                             "--limit", "20", "--json", "status,conclusion"))
        valid_run = any(r["status"] != "completed" or r["conclusion"] == "success" for r in runs)
        if not valid_run:
            gh("workflow", "run", "docker.yml", "--repo", repository, "--ref", branch)
        summary = f"Update PR: {url}\n\nCandidate: `{result['head_sha']}`\n\nValidation explicitly dispatched or already present. Main was not modified."
    print(summary)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
        stream.write(summary + "\n")


if __name__ == "__main__":
    main()
