#!/usr/bin/env python3
"""Tests for dispatch.sh assign-first / mention-fallback dispatch logic.

Verifies that assign_packer and dispatch_init use the assign-first pattern:
1. assign (multica issue assign --output json) → run_outcome.status=queued → dispatch_method=assign
2. assign didn't queue → check active runs → assign_already_running
3. no active run → mention fallback (multica issue comment add) → mention_fallback
4. id_fallback path (invalid uuid) → assign fails, no mention fallback

The mock multica CLI records all invocations to a log file for assertion.
"""

import json
import os
import stat
import subprocess
import tempfile
import textwrap
import pytest

# ── constants ──────────────────────────────────────────────────────────

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_DIR = os.path.join(
    REPO_ROOT, 'for-multica', 'skills', 'linyaps-src-init-dispatch', 'scripts'
)
DISPATCH = os.path.join(SCRIPT_DIR, 'dispatch.sh')
CHECK_STATUS = os.path.join(SCRIPT_DIR, 'check-agent-status.sh')

ISSUE_UUID = '11111111-1111-1111-1111-111111111111'
PACKER_1_UUID = '9c34a3e8-8052-4b74-a095-54db6414a311'
PACKER_2_UUID = 'a1b2c3d4-1234-5678-9abc-def012345678'
BINARY_INIT_UUID = '353646a1-0adb-4e5f-be22-1de300ef4104'
SRC_INIT_1_UUID = '447778b2-1be0-4f60-cf33-2ef411f05215'


# ── helpers ────────────────────────────────────────────────────────────

def _write_multica(tmp_path, log_path, agents, issue_uuid=ISSUE_UUID,
                   assign_run_outcome=None, active_runs=None):
    """Create a mock ``multica`` executable in *tmp_path*/bin.

    Parameters
    ----------
    agents : dict
        ``{agent_name: {'uuid': str, 'status': str, 'tasks': [...]}}``
        The platform agent list returned by ``multica agent list``.
    assign_run_outcome : str | None
        If given, ``multica issue assign --output json`` returns this raw
        JSON string.  Default: ``{"run_outcome":{"status":"queued"}}``.
    active_runs : str | None
        If given, ``multica issue runs --active --output json`` returns this
        raw JSON.  Default: ``[]``.
    """
    bin_dir = os.path.join(str(tmp_path), 'bin')
    os.makedirs(bin_dir, exist_ok=True)
    multica_path = os.path.join(bin_dir, 'multica')

    if assign_run_outcome is None:
        assign_run_outcome = json.dumps({"run_outcome": {"status": "queued"}})
    if active_runs is None:
        active_runs = '[]'

    # Build the platform agent list JSON (with id=uuid for simplicity)
    platform_agents = []
    for name, info in agents.items():
        platform_agents.append({
            "id": info['uuid'],
            "name": name,
            "status": info.get('status', 'idle'),
        })
    platform_json = json.dumps(platform_agents)

    # Build per-agent tasks map for `multica agent tasks <id>`
    tasks_map = {}
    for name, info in agents.items():
        tasks_map[info['uuid']] = info.get('tasks', [])

    tasks_map_json = json.dumps(tasks_map)

    script_template = r'''#!/usr/bin/env bash
set -e
LOG="__LOG_PATH__"
echo "$@" >>"$LOG"

if [[ "$1" == "agent" && "$2" == "list" ]]; then
    echo '__PLATFORM_JSON__'
    exit 0
fi

if [[ "$1" == "agent" && "$2" == "tasks" ]]; then
    python3 -c "
import json, sys
tm = json.loads(sys.argv[2])
aid = sys.argv[1]
print(json.dumps(tm.get(aid, [])))
" "$3" '__TASKS_MAP_JSON__'
    exit 0
fi

if [[ "$1" == "workspace" ]]; then
    if [[ "$2" == "switch" ]]; then exit 0; fi
    if [[ "$2" == "list" ]]; then
        python3 -c "import json; print(json.dumps([{'slug':'linyaps','id':'ws-1'}]))"
        exit 0
    fi
fi

if [[ "$1" == "issue" && "$2" == "assign" ]]; then
    echo '__ASSIGN_OUTCOME__'
    exit 0
fi

if [[ "$1" == "issue" && "$2" == "runs" ]]; then
    echo '__ACTIVE_RUNS__'
    exit 0
fi

if [[ "$1" == "issue" && "$2" == "comment" ]]; then
    python3 -c "import json; print(json.dumps({'trigger_outcomes':[{'status':'queued'}]}))"
    exit 0
fi

echo "mock: unknown command: $@" >&2
exit 1
'''
    script = (script_template
              .replace('__LOG_PATH__', log_path)
              .replace('__PLATFORM_JSON__', platform_json)
              .replace('__TASKS_MAP_JSON__', tasks_map_json)
              .replace('__ASSIGN_OUTCOME__', assign_run_outcome)
              .replace('__ACTIVE_RUNS__', active_runs))
    with open(multica_path, 'w') as f:
        f.write(script)
    os.chmod(multica_path, 0o755)
    return multica_path


def _make_config(tmp_path, agents):
    """Write an agent-config.json with the given agent definitions."""
    cfg = {"assignment": {"agents": agents}}
    cfg_path = os.path.join(str(tmp_path), 'agent-config.json')
    with open(cfg_path, 'w') as f:
        json.dump(cfg, f, ensure_ascii=False)
    return cfg_path


def _make_project_dir(tmp_path, binary=False):
    """Create a project directory; if *binary*, add pak_linyaps.sh."""
    pdir = os.path.join(str(tmp_path), 'project')
    os.makedirs(pdir, exist_ok=True)
    if binary:
        pak = os.path.join(pdir, 'pak_linyaps.sh')
        with open(pak, 'w') as f:
            f.write('#!/usr/bin/env bash\necho mock\n')
        os.chmod(pak, 0o755)
    return pdir


def run_assign_packer(tmp_path, agents, config_agents,
                      assign_run_outcome=None, active_runs=None):
    """Run dispatch.sh assign_packer and return (proc, calls_log)."""
    log_path = os.path.join(str(tmp_path), 'calls.log')
    _write_multica(tmp_path, log_path, agents,
                   assign_run_outcome=assign_run_outcome,
                   active_runs=active_runs)
    cfg_path = _make_config(tmp_path, config_agents)
    pdir = _make_project_dir(tmp_path, binary=False)

    env = dict(os.environ)
    env['PATH'] = os.path.join(str(tmp_path), 'bin') + os.pathsep + env.get('PATH', '')
    env['MULTICA_ISSUE_TASK_ID'] = ISSUE_UUID

    p = subprocess.run(
        ['bash', DISPATCH,
         'assign_packer',
         '--pkgName=test-pkg',
         f'--project_dir={pdir}',
         '--arch=x86_64',
         '--workspace=linyaps',
         f'--config={cfg_path}'],
        capture_output=True, text=True, env=env,
    )
    calls = ''
    if os.path.exists(log_path):
        with open(log_path) as f:
            calls = f.read()
    return p, calls


def run_dispatch_init(tmp_path, agents, config_agents,
                      binary=True, assign_run_outcome=None, active_runs=None):
    """Run dispatch.sh dispatch_init and return (proc, calls_log)."""
    log_path = os.path.join(str(tmp_path), 'calls.log')
    _write_multica(tmp_path, log_path, agents,
                   assign_run_outcome=assign_run_outcome,
                   active_runs=active_runs)
    cfg_path = _make_config(tmp_path, config_agents)
    pdir = _make_project_dir(tmp_path, binary=binary)

    env = dict(os.environ)
    env['PATH'] = os.path.join(str(tmp_path), 'bin') + os.pathsep + env.get('PATH', '')
    env['MULTICA_ISSUE_TASK_ID'] = ISSUE_UUID

    p = subprocess.run(
        ['bash', DISPATCH,
         'dispatch_init',
         '--pkgName=test-pkg',
         f'--project_dir={pdir}',
         '--arch=x86_64',
         '--workspace=linyaps',
         f'--config={cfg_path}'],
        capture_output=True, text=True, env=env,
    )
    calls = ''
    if os.path.exists(log_path):
        with open(log_path) as f:
            calls = f.read()
    return p, calls


# ── packer config agent factories ─────────────────────────────────────

def _packer_cfg(uuid):
    return {'id': f'packer-{uuid[:8]}', 'name': 'linyaps-packer-1',
            'uuid': uuid, 'capabilities': ['linyaps_packaging']}


def _binary_init_cfg(uuid):
    return {'id': f'bin-init-{uuid[:8]}', 'name': 'linyaps-binary-init-1',
            'uuid': uuid, 'type': 'binary', 'capabilities': ['project_init']}


def _source_init_cfg(uuid):
    return {'id': f'src-init-{uuid[:8]}', 'name': 'linyaps-src-init-1',
            'uuid': uuid, 'type': 'source', 'capabilities': ['src_project_init']}


# ── 1. regression: no legacy "comment-first" string ────────────────────

def test_no_legacy_string_regex_in_scripts():
    """dispatch.sh must NOT contain the old '先评论后指派' comment-first pattern."""
    with open(DISPATCH) as f:
        content = f.read()
    assert '先评论后指派' not in content, "Legacy comment-first pattern found in dispatch.sh"


# ── 2. dispatch_init: assign-first / mention-fallback ───────────────────

class TestDispatchInitAssignFirst:
    """dispatch_init uses assign-first pattern with mention fallback."""

    def test_dispatch_init_assign_queued_skips_mention(self, tmp_path):
        """assign triggers run (run_outcome.status=queued) → dispatch_method=assign, no comment add."""
        cfg_agents = [_binary_init_cfg(BINARY_INIT_UUID)]
        agents = {'linyaps-binary-init-1': {
            'uuid': BINARY_INIT_UUID, 'status': 'idle', 'tasks': []}}
        p, calls = run_dispatch_init(
            tmp_path, agents, cfg_agents, binary=True,
            assign_run_outcome=json.dumps({"run_outcome": {"status": "queued"}}))
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        assert out['assigned'] is True
        assert out['dispatch_method'] == 'assign'
        assert 'comment add' not in calls

    def test_dispatch_init_already_running_skips_mention(self, tmp_path):
        """assign doesn't queue but agent has active run → assign_already_running, no comment."""
        cfg_agents = [_binary_init_cfg(BINARY_INIT_UUID)]
        agents = {'linyaps-binary-init-1': {
            'uuid': BINARY_INIT_UUID, 'status': 'busy', 'tasks': []}}
        p, calls = run_dispatch_init(
            tmp_path, agents, cfg_agents, binary=True,
            assign_run_outcome=json.dumps({"run_outcome": None}),
            active_runs=json.dumps([{"agent_id": BINARY_INIT_UUID, "status": "running"}]))
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        assert out['assigned'] is True
        assert out['dispatch_method'] == 'assign_already_running'
        assert 'comment add' not in calls

    def test_dispatch_init_mention_fallback(self, tmp_path):
        """assign fails + no active run → mention fallback → mention_fallback."""
        cfg_agents = [_binary_init_cfg(BINARY_INIT_UUID)]
        agents = {'linyaps-binary-init-1': {
            'uuid': BINARY_INIT_UUID, 'status': 'idle', 'tasks': []}}
        p, calls = run_dispatch_init(
            tmp_path, agents, cfg_agents, binary=True,
            assign_run_outcome=json.dumps({"run_outcome": None}),
            active_runs='[]')
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        assert out['assigned'] is True
        assert out['dispatch_method'] == 'mention_fallback'
        assert f'mention://agent/{BINARY_INIT_UUID}' in calls

    def test_dispatch_init_id_fallback_no_mention(self, tmp_path):
        """id_fallback path (uuid invalid) → assign fails, no mention fallback."""
        cfg_agents = [_binary_init_cfg('')]  # empty uuid → invalid
        agents = {'linyaps-binary-init-1': {
            'uuid': BINARY_INIT_UUID, 'status': 'idle', 'tasks': []}}
        p, calls = run_dispatch_init(
            tmp_path, agents, cfg_agents, binary=True,
            assign_run_outcome=json.dumps({"run_outcome": None}))
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        # id_fallback: assign attempted with cfg_id, not uuid; if assign fails,
        # no mention fallback (uuid invalid)
        assert out['dispatch_method'] == ''
        assert 'comment add' not in calls
        assert 'mention://agent/' not in calls

    def test_dispatch_init_source_project(self, tmp_path):
        """source project (no pak_linyaps.sh) → assigned=false, reason=source_project."""
        cfg_agents = [_source_init_cfg(SRC_INIT_1_UUID)]
        agents = {'linyaps-src-init-1': {
            'uuid': SRC_INIT_1_UUID, 'status': 'idle', 'tasks': []}}
        p, calls = run_dispatch_init(
            tmp_path, agents, cfg_agents, binary=False)
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        assert out['assigned'] is False
        assert out['reason'] == 'source_project'
        assert 'assign' not in calls
        assert 'comment add' not in calls


# ── 3. assign_packer: assign-first / mention-fallback ───────────────────

class TestAssignPackerAssignFirst:
    """assign_packer uses assign-first pattern with mention fallback."""

    def test_assign_packer_assign_queued_skips_mention(self, tmp_path):
        """assign triggers run → dispatch_method=assign, no comment add."""
        cfg_agents = [_packer_cfg(PACKER_1_UUID)]
        agents = {'linyaps-packer-1': {
            'uuid': PACKER_1_UUID, 'status': 'idle', 'tasks': []}}
        p, calls = run_assign_packer(
            tmp_path, agents, cfg_agents,
            assign_run_outcome=json.dumps({"run_outcome": {"status": "queued"}}))
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        assert out['assigned'] is True
        assert out['dispatch_method'] == 'assign'
        assert 'comment add' not in calls

    def test_assign_packer_mention_fallback(self, tmp_path):
        """assign fails + no active run → mention fallback → mention_fallback."""
        cfg_agents = [_packer_cfg(PACKER_1_UUID)]
        agents = {'linyaps-packer-1': {
            'uuid': PACKER_1_UUID, 'status': 'idle', 'tasks': []}}
        p, calls = run_assign_packer(
            tmp_path, agents, cfg_agents,
            assign_run_outcome=json.dumps({"run_outcome": None}),
            active_runs='[]')
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        assert out['assigned'] is True
        assert out['dispatch_method'] == 'mention_fallback'
        assert f'mention://agent/{PACKER_1_UUID}' in calls
