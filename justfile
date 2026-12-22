# Blog tasks; `make` builds and publishes the site itself.

# List the recipes.
default:
    @just --list

# Publish part N: squash, tag and push its code, then publish its post.
publish-part n:
    python3 scripts/publish_part.py {{n}}

# What `publish-part N` would do, without doing it.
publish-part-dry n:
    python3 scripts/publish_part.py --dry-run {{n}}

# Benchmark a prop worktree pinned to one core into bench/results.csv.
bench-record worktree runs="3" *filter:
    python3 scripts/bench_record.py {{worktree}} --runs {{runs}} {{filter}}
