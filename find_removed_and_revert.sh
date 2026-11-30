#!/bin/bash

feed=$(
  git log --since="28 days ago" . |
    perl -ne 'if (/^\s*remove (\S+)$/) { print "$1\n"; }' |
    sort -u |
    fzf --prompt="Select feed > " --height=40% --reverse
)

[[ -z "$feed" ]] && exit 0

hash_id=$(git log --since="28 days ago" \
  --fixed-strings --grep="remove $feed" \
  --format="%H")

git revert --no-edit $hash_id

perl -pi -e 's/(\s+)"https:\/\/wfwf\d+\.com/\1"https:\/\/wfwf534.com/' $feed/conf.json
perl -pi -e 's/(\s+)"https:\/\/wftoon\d+\.com/\1"https:\/\/wftoon237.com/' $feed/conf.json
perl -pi -e 's/-b \d+ -t 0.01 -a \d+/-b 10 -t 0.01 -a 10/' $feed/conf.json
