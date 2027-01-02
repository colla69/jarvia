# The config of Jarvia for minion-army. The engine sources it from dev only, and every change to
# .minion/ goes to the owner. Settings that are not here keep the engine's defaults.

# The paths that only the owner merges, in addition to .minion/, .github/, .githooks/ and .claude/.
OWNER_ONLY_PATHS='^LICENSE$'

# The worker and the fixer build and check through the project's scripts only. The test and lint
# scripts create .venv in a fresh worktree by themselves, so no setup hook is needed.
# Each command is allowed with and without ./ in front, because CLAUDE.md and the issues write
# it without, and a worker types what it reads.
WORKER_TOOLS=(
  'Bash(scripts/setup.sh)' 'Bash(./scripts/setup.sh)'
  'Bash(scripts/test.sh)' 'Bash(./scripts/test.sh)'
  'Bash(scripts/test.sh *)' 'Bash(./scripts/test.sh *)'
  'Bash(scripts/lint.sh)' 'Bash(./scripts/lint.sh)'
  'Bash(scripts/lint.sh --fix)' 'Bash(./scripts/lint.sh --fix)'
  'WebFetch' 'WebSearch'
)

REVIEWER_TOOLS=(
  'Bash(scripts/setup.sh)' 'Bash(./scripts/setup.sh)'
  'Bash(scripts/test.sh)' 'Bash(./scripts/test.sh)'
  'Bash(scripts/test.sh *)' 'Bash(./scripts/test.sh *)'
  'Bash(scripts/lint.sh)' 'Bash(./scripts/lint.sh)'
)
