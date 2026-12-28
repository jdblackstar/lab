#!/usr/bin/env bash
# Install the released runtime, then exercise the real engine, package contents, and
# local controller boundary.
set -euo pipefail
XMAGE_SMOKE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$XMAGE_SMOKE_ROOT"
export PATH="$XMAGE_SMOKE_ROOT/.venv/bin:$PATH"

# xmage_poc requires Python 3.12+; fail fast instead of cryptic import errors later.
python -c 'import sys; sys.exit(sys.version_info < (3, 12))' || {
  echo "smoke_xmage_poc.sh needs Python 3.12+, found $(python -V 2>&1)" >&2
  exit 1
}

# Installing downloads the JAR pinned in release.json and verifies its checksum.
prime env install xmage-poc --no-upgrade --plain
# The pinned release must be built from this checkout's bridge and XMage revision;
# otherwise cut a new xmage-runtime-v* release and pin it.
python - <<'PY'
import hashlib, json, sys
sys.path.insert(0, 'scripts')
from build_xmage_poc import REVISION, bridge_source_sha256
build = json.loads(open('environments/xmage_poc/xmage_poc/runtime/build.json').read())
assert build['xmage_revision'] == REVISION, build['xmage_revision']
assert build['bridge_source_sha256'] == bridge_source_sha256(), (
    'build.json pins a runtime built from other bridge sources; release and pin a new one'
)
jar = 'environments/xmage_poc/xmage_poc/runtime/xmage-poc.jar'
actual = hashlib.sha256(open(jar, 'rb').read()).hexdigest()
assert build['jar_sha256'] == actual, (
    f'build.json pins jar sha256 {build["jar_sha256"]}, runtime carries {actual}'
)
PY
# Resolve the v1 plugin, then check Java and the bridge as an eval's startup does.
vf-validate xmage-poc --runtime.type subprocess -n 1 -o environments/xmage_poc/outputs/ci-validate --run.dir validate --clean
# vf-validate exits 0 even when the run fails. XMage has no gold or noop checks, so a
# healthy run reports every task "unchecked" (valid_rate null); fail on anything else.
python - environments/xmage_poc/outputs/ci-validate/validate/summary.json <<'PY'
import json, sys
summary = json.load(open(sys.argv[1]))
outcomes = summary['outcomes']
ok = outcomes['valid'] + outcomes['unchecked']
if not (summary['total'] > 0 and summary['owed'] == 0 and ok == summary['terminal'] == summary['total']):
    sys.exit(f'vf-validate xmage-poc failed: {summary}')
PY
python -c "import asyncio; from xmage_poc.environment import XMageEnv, XMageEnvConfig; asyncio.run(XMageEnv(XMageEnvConfig(taskset={'id': 'xmage-poc'})).start())"
XMAGE_INTEGRATION=1 python -m pytest environments/xmage_poc/tests -q
python scripts/smoke_xmage_poc_eval.py --protocol-only --output "environments/xmage_poc/outputs/ci-protocol"
python scripts/smoke_xmage_poc_eval.py --protocol-only --observation-format json --inject-invalid-replies --output "environments/xmage_poc/outputs/ci-json-protocol"
python scripts/smoke_xmage_poc_eval.py --protocol-only --opponent scripted --pilot-seat player_b --recording-mode benchmark --inject-invalid-replies --output "environments/xmage_poc/outputs/ci-pilot-protocol"
for opponent in random xmage_mad; do
  python scripts/smoke_xmage_poc_eval.py --protocol-only --opponent "$opponent" --pilot-seat player_b --output "environments/xmage_poc/outputs/ci-$opponent-protocol"
done

uv build environments/xmage_poc --out-dir environments/xmage_poc/dist
# Check both distribution formats, then load the wheel outside the checkout.
python - <<'PY'
from pathlib import Path
import tarfile
import zipfile
dist = Path('environments/xmage_poc/dist')
with zipfile.ZipFile(next(dist.glob('*.whl'))) as archive:
    assert not any('/outputs/' in n or '/target/' in n for n in archive.namelist())
    assert archive.getinfo('xmage_poc/runtime/xmage-poc.jar').file_size > 1_000_000
    assert 'xmage_poc/decks/white.txt' in archive.namelist()
    from io import BytesIO
    import json
    with zipfile.ZipFile(BytesIO(archive.read('xmage_poc/runtime/xmage-poc.jar'))) as engine:
        assert 'mage/cards/l/LightningBolt.class' in engine.namelist()
        assert 'mage/cards/f/FireIce.class' in engine.namelist()
        assert 'mage/player/ai/ComputerPlayer7.class' in engine.namelist()
    assert json.loads(archive.read('xmage_poc/runtime/build.json'))['catalog_names'] > 30_000
with tarfile.open(next(dist.glob('*.tar.gz'))) as archive:
    # The sdist carries the pin and hook; building its wheel downloads the JAR.
    assert not any(n.endswith('/xmage_poc/runtime/xmage-poc.jar') for n in archive.getnames())
    assert any(n.endswith('/xmage_poc/runtime/release.json') for n in archive.getnames())
    assert any(n.endswith('/hatch_build.py') for n in archive.getnames())
    assert not any('/outputs/' in n or '/target/' in n for n in archive.getnames())
PY
XMAGE_ARTIFACT_TMP="$(mktemp -d)"
trap 'rm -rf "$XMAGE_ARTIFACT_TMP"' EXIT
uv venv --python "$XMAGE_SMOKE_ROOT/.venv/bin/python" "$XMAGE_ARTIFACT_TMP/venv"
uv pip install --python "$XMAGE_ARTIFACT_TMP/venv/bin/python" environments/xmage_poc/dist/*.whl
(
  cd "$XMAGE_ARTIFACT_TMP"
  PYTHONPATH="" "$XMAGE_ARTIFACT_TMP/venv/bin/python" -c "import asyncio; from xmage_poc.environment import XMageEnv, XMageEnvConfig; asyncio.run(XMageEnv(XMageEnvConfig(taskset={'id': 'xmage-poc'})).start())"
  PYTHONPATH="" "$XMAGE_ARTIFACT_TMP/venv/bin/python" - <<'PY'
import json, os, shutil, subprocess
from xmage_poc.transport import ROOT
java = os.environ.get('XMAGE_JAVA_BIN') or shutil.which('java')
result = subprocess.check_output([java, '-Xmx1g', '-jar', str(ROOT / 'runtime/xmage-poc.jar'), 'cards', 'Lightning Bolt', 'Fire // Ice'], text=True)
assert json.loads(result)['catalog_names'] > 30_000
PY
)

# The eval path needs no credentials: prime-rl's `uv run eval` (via scripts/prime_rl_eval.sh,
# which needs uv, Python 3.12 and network) against a local scripted endpoint. The smoke
# reads prime-rl's file monitor, since `uv run eval` exits 0 even when episodes error.
python scripts/smoke_xmage_poc_eval.py --output "environments/xmage_poc/outputs/ci-prime-rl-eval"
