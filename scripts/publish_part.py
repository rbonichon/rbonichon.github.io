#!/usr/bin/env python3
"""Publish part N of the prop-atp series.

1. Squash the part's code branch into one commit, "part N: <title>", whose
   parent is part N-1's published commit (tag part-(N-1)); tag it part-N;
   push the branch and the tag to origin.
2. In the draft: replace the quoted hash of the branch tip with the squashed
   commit's, drop the "branch is local" TODO, set #+date: to today, move it
   to src-org/posts/prop-atp/.
3. Link the part's line in the plan of the introduction (part 0).
4. Commit the blog and run `make publish`.

Nothing is pushed or written before every check has passed.  With
--dry-run, only the checks run and the plan is printed.
"""

import argparse
import datetime
import os
import re
import subprocess
import sys

BLOG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRAFTS = os.path.join(BLOG, "drafts", "prop-atp")
POSTS = os.path.join(BLOG, "src-org", "posts", "prop-atp")
INTRO = os.path.join(POSTS, "introduction.org")
LOCAL_TODO = re.compile(
    r"#\+begin_comment\n(?:[^\n]*\n)*?TODO: the branch is local[^\n]*\n"
    r"(?:[^\n]*\n)*?#\+end_comment\n\n?",
    re.IGNORECASE,
)


def run(args, cwd, capture=True):
    result = subprocess.run(
        args, cwd=cwd, text=True, capture_output=capture, check=False
    )
    if result.returncode != 0:
        sys.exit(
            f"publish-part: `{' '.join(args)}` failed in {cwd}:\n"
            f"{(result.stderr or '').strip()}"
        )
    return (result.stdout or "").strip()


def ok(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True).returncode == 0


def keyword(text, name):
    match = re.search(rf"^#\+{name}:[ \t]*(.*?)[ \t]*$", text, re.M | re.I)
    return match.group(1) if match else None


def find_draft(part):
    for name in sorted(os.listdir(DRAFTS)):
        if name.endswith(".org"):
            path = os.path.join(DRAFTS, name)
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            if keyword(text, "series_part") == str(part):
                return path, text
    sys.exit(f"publish-part: no draft with #+series_part: {part} in {DRAFTS}")


def message_title(title):
    """'Resolution' -> 'resolution', 'DPLL' stays 'DPLL'."""
    if len(title) > 1 and title[0].isupper() and title[1].islower():
        return title[0].lower() + title[1:]
    return title


def visible(text):
    """TEXT without comment, source and example blocks."""
    return re.sub(
        r"^#\+begin_(comment|src|example).*?^#\+end_\1[^\n]*$",
        "",
        text,
        flags=re.M | re.S | re.I,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("part", type=int)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--date", default=datetime.date.today().isoformat())
    options = parser.parse_args()
    part, dry = options.part, options.dry_run

    # The blog: on src, nothing uncommitted but the docs submodule.
    if run(["git", "rev-parse", "--abbrev-ref", "HEAD"], BLOG) != "src":
        sys.exit("publish-part: the blog is not on branch src")
    dirty = [
        line
        for line in run(["git", "status", "--porcelain"], BLOG).splitlines()
        if not line.endswith(" docs")
    ]
    if dirty and not dry:
        sys.exit("publish-part: the blog has uncommitted changes:\n" + "\n".join(dirty))

    draft, text = find_draft(part)
    name = os.path.basename(draft)
    title = keyword(text, "title")
    branch = keyword(text, "SNIPPET_BRANCH")
    prop = os.path.expanduser(keyword(text, "SNIPPET_URL") or "~/code/prop")
    if not (title and branch):
        sys.exit(f"publish-part: {name} lacks #+title: or #+SNIPPET_BRANCH:")
    if os.path.exists(os.path.join(POSTS, name)):
        sys.exit(f"publish-part: {name} is already in {POSTS}")

    # Links from the post to parts that are still drafts would break.
    broken = sorted(
        {
            target
            for target in re.findall(r"\[\[file:([^]:]+\.org)", text)
            if not os.path.exists(os.path.join(POSTS, target))
        }
    )
    if broken:
        sys.exit(
            f"publish-part: {name} links to unpublished posts: {', '.join(broken)}"
        )

    # The code: part N-1 published, part N not yet, the branch on top.
    previous, tag = f"part-{part - 1}", f"part-{part}"
    if ok(["git", "rev-parse", "--verify", "-q", f"refs/tags/{tag}"], prop):
        sys.exit(f"publish-part: tag {tag} already exists in {prop}")
    if ok(["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"], prop):
        sys.exit(f"publish-part: origin already has a branch {branch}")
    tip = run(["git", "rev-parse", branch], prop)
    tip_short = run(["git", "rev-parse", "--short", branch], prop)
    # Part N-1 as published: origin's tag, which a local tag may not match.
    remote = run(["git", "ls-remote", "origin", f"refs/tags/{previous}"], prop)
    if not remote:
        sys.exit(f"publish-part: origin has no tag {previous}: publish it first")
    parent = remote.split()[0]
    if not ok(["git", "cat-file", "-e", f"{parent}^{{commit}}"], prop):
        run(["git", "fetch", "origin", parent], prop)
    local = run(["git", "rev-parse", f"{previous}^{{commit}}"], prop)
    if local != parent:
        print(f"warning: local tag {previous} is {local[:7]}, origin's is "
              f"{parent[:7]}; the squash goes on origin's")
    if not ok(["git", "merge-base", "--is-ancestor", parent, tip], prop):
        print(f"warning: {branch} does not build on {previous}; the squash "
              "still takes its tree, on top of " + previous)
    message = f"part {part}: {message_title(title)}"

    # Hashes the post shows, other than the tip, would not exist on GitHub.
    shown = set(re.findall(r"=([0-9a-f]{7,40})=", visible(text)))
    stale = sorted(h for h in shown if not tip.startswith(h))
    if stale:
        sys.exit(
            f"publish-part: {name} shows commits other than the branch tip "
            f"{tip_short}: {', '.join(stale)}. Rerun or requote them on "
            f"{tip_short} first."
        )
    todos = [
        line
        for line in text.splitlines()
        if line.startswith("TODO") and "branch is local" not in line
    ]

    plan = re.search(rf"^{part}\. (?!\[\[)([^:\n]+):", open(INTRO).read(), re.M)
    print(f"part {part}: {title} ({name})")
    print(f"  squash {branch} ({tip_short}) on {previous} as \"{message}\", tag {tag}")
    print(f"  push {branch} and {tag} to origin")
    print(f"  post: {tip_short} -> squashed hash, date {options.date}, "
          f"drafts/prop-atp/{name} -> src-org/posts/prop-atp/{name}")
    print("  introduction: " + (f"link \"{plan.group(1)}\"" if plan
                               else "no plan line to link (check it)"))
    for line in todos:
        print(f"  note, still in the draft: {line}")
    if dry:
        print("dry run: nothing done")
        return

    # Code: squash, tag, push.
    tree = run(["git", "rev-parse", f"{tip}^{{tree}}"], prop)
    squash = run(["git", "commit-tree", tree, "-p", parent, "-m", message], prop)
    squash_short = run(["git", "rev-parse", "--short", squash], prop)
    run(["git", "tag", tag, squash], prop)
    run(["git", "push", "origin", f"{squash}:refs/heads/{branch}"], prop, capture=False)
    run(["git", "push", "origin", f"refs/tags/{tag}"], prop, capture=False)

    # Post: hash, TODO, date, place.
    text = re.sub(rf"\b{tip_short}[0-9a-f]*\b", squash_short, text)
    text = LOCAL_TODO.sub("", text)
    if keyword(text, "date"):
        text = re.sub(r"^#\+date:.*$", f"#+date: [{options.date}]", text,
                      count=1, flags=re.M | re.I)
    else:
        text = re.sub(r"^(#\+subtitle:.*)$", rf"\1\n#+date: [{options.date}]",
                      text, count=1, flags=re.M | re.I)
    with open(draft, "w", encoding="utf-8") as handle:
        handle.write(text)
    run(["git", "mv", draft, os.path.join(POSTS, name)], BLOG)

    # Introduction: link the part's line of the plan.
    if plan:
        with open(INTRO, encoding="utf-8") as handle:
            intro = handle.read()
        intro = re.sub(
            rf"^{part}\. (?!\[\[)([^:\n]+):",
            lambda m: f"{part}. [[file:{name}][{m.group(1)}]]:",
            intro,
            count=1,
            flags=re.M,
        )
        with open(INTRO, "w", encoding="utf-8") as handle:
            handle.write(intro)

    run(["git", "add", "-A", POSTS, DRAFTS], BLOG)
    run(["git", "commit", "-m", f"prop-atp: publish part {part}, {title} "
         f"(code: {branch} squashed as {squash_short}, tag {tag})"], BLOG)
    run(["make", "publish"], BLOG, capture=False)
    print(f"published part {part}: code {squash_short} ({tag}), post {name}")


if __name__ == "__main__":
    main()
