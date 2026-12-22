# Blog tasks; `make` builds and publishes the site itself.

# List the recipes.
default:
    @just --list

# Publish part N of the prop-atp series: squash, tag and push its code
# branch, then move its draft into the posts and `make publish`.
publish-part n:
    python3 scripts/publish_part.py {{n}}

# What `publish-part N` would do, without doing it.
publish-part-dry n:
    python3 scripts/publish_part.py --dry-run {{n}}

# Run the Criterion benchmarks of a prop worktree pinned to one core,
# RUNS times, into its bench/results.csv (read by #+BENCH: in the posts).
bench-record worktree runs="3" *filter:
    python3 scripts/bench_record.py {{worktree}} --runs {{runs}} {{filter}}
