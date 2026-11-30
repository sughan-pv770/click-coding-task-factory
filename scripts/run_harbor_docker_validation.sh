#!/usr/bin/env bash
set -euo pipefail

# Official Innodata AI Hackathon Harbor v0.25.x Docker Validation Runner
# Runs `harbor lint --select ALL`, `harbor run -a nop`, and `harbor run -a oracle`
# across all packaged tasks inside isolated Linux Docker containers, archives
# verifier artifacts into `reports/harbor_docker_logs/`, and updates reports & deck.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

LOGS_ROOT="${ROOT_DIR}/reports/harbor_docker_logs"
mkdir -p "${LOGS_ROOT}"

echo "=== Verifying Docker & Harbor CLI ==="
if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  echo "ERROR: No running Docker daemon found on this machine." >&2
  echo "Harbor executes every task inside a Linux container, so Docker is required." >&2
  echo "Run this script inside the repo's GitHub Codespace (.devcontainer ships Docker-in-Docker)," >&2
  echo "or install and start Docker Desktop (WSL2 backend), then re-run." >&2
  exit 2
fi
docker info --format 'Docker Server: {{.ServerVersion}}'
harbor --version || harbor --help | head -n 5

FAILED=0

for TASK_DIR in "${ROOT_DIR}"/tasks/*; do
  [ -f "${TASK_DIR}/task.toml" ] || continue
  SLUG="$(basename "${TASK_DIR}")"
  echo ""
  echo "============================================================"
  echo "TASK: ${SLUG}"
  echo "============================================================"

  echo "[1/3] harbor lint --select ALL ${TASK_DIR}"
  harbor lint --select ALL "${TASK_DIR}"

  NOP_OUT="${LOGS_ROOT}/${SLUG}/nop"
  ORA_OUT="${LOGS_ROOT}/${SLUG}/oracle"
  rm -rf "${NOP_OUT}" "${ORA_OUT}"

  echo "[2/3] harbor run (nop -> expected reward 0.0)"
  harbor run -p "${TASK_DIR}" -a nop -k 1 -o "${NOP_OUT}" --no-delete -y | tee "${LOGS_ROOT}/${SLUG}_nop_stdout.log"

  echo "[3/3] harbor run (oracle -> expected reward 1.0)"
  harbor run -p "${TASK_DIR}" -a oracle -k 1 -o "${ORA_OUT}" --no-delete -y | tee "${LOGS_ROOT}/${SLUG}_oracle_stdout.log"

  NOP_REWARD="$(find "${NOP_OUT}" -name reward.txt -exec cat {} + | head -n 1 | tr -d '[:space:]')"
  ORA_REWARD="$(find "${ORA_OUT}" -name reward.txt -exec cat {} + | head -n 1 | tr -d '[:space:]')"
  echo "  -> Docker Verified Rewards: nop=${NOP_REWARD:-MISSING}, oracle=${ORA_REWARD:-MISSING}"

  if [ "${NOP_REWARD}" != "0.0" ] && [ "${NOP_REWARD}" != "0" ]; then
    echo "ERROR: Expected nop reward 0.0 for ${SLUG}, got '${NOP_REWARD}'"
    FAILED=1
  fi
  if [ "${ORA_REWARD}" != "1.0" ] && [ "${ORA_REWARD}" != "1" ]; then
    echo "ERROR: Expected oracle reward 1.0 for ${SLUG}, got '${ORA_REWARD}'"
    FAILED=1
  fi
done

if [ "${FAILED}" -ne 0 ]; then
  echo "DOCKER VALIDATION FAILED!"
  exit 1
fi

echo ""
echo "=== Ingesting verified Docker logs into reports/ ==="
python3 scripts/ingest_harbor_docker_logs.py
if [ -f "scripts/build_pitch_deck.py" ]; then
  python3 scripts/build_pitch_deck.py || true
fi

echo ""
echo "ALL HARBOR DOCKER VALIDATION GATES PASSED & ARCHIVED IN reports/harbor_docker_logs/!"
