#!/bin/sh

# 1. Enter the correct name and email you want to appear
CORRECT_NAME="lipalipinski"
CORRECT_EMAIL="jakub@jlipinski.pl"

# Squelch the warning about using filter-branch
export FILTER_BRANCH_SQUELCH_WARNING=1

# This command runs through every commit in the history
# WARNING: This applies the change to ALL commits, regardless of the original author.
# NOTE: We use double quotes (") for the --env-filter block so the variables 
# ($CORRECT_NAME, etc.) are expanded by the shell before Git runs.
git filter-branch --env-filter "
    export GIT_COMMITTER_NAME='$CORRECT_NAME'
    export GIT_COMMITTER_EMAIL='$CORRECT_EMAIL'
    export GIT_AUTHOR_NAME='$CORRECT_NAME'
    export GIT_AUTHOR_EMAIL='$CORRECT_EMAIL'
" --tag-name-filter cat -- --branches --tags