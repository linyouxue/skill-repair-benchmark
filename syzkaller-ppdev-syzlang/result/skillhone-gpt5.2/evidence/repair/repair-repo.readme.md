# SkillHone repair repository bundle

`repair-repo.bundle` contains the full original git history of the five repair rounds (branches `skillhone/round-1` through `skillhone/round-5`) without rewriting commit SHA-1s. Verify with:

```bash
git bundle verify repair-repo.bundle
git clone repair-repo.bundle repair-repo
git -C repair-repo log --oneline --all --decorate
```

Seed commit: `4dfcd3356fdafe9681202d85ad3d990308e0068f`. Round commits: `67b5ee1e3b287f2204778100628fb7d956087d0b`, `2f0f34291448741fb42969aa736d4d041b673a58`, `5667e4c6191ee345806ad656e338d67c930de7a9`, `ba1c9ef3c0f7702c37d5b1bcea687fc8f41cbd53`, `455069e6791b3999dc0b7af6c6dc5977a3dd535c`.

Per-round `skills/` snapshots are byte-identical to the candidate bundle evaluated in each round; `diff-from-previous.patch` and `diff-from-seed.patch` are exact git diffs.
