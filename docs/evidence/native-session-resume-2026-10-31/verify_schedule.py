"""C2/C5 — reproduce the recorded F02 session correction without fitting or writes."""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from seraph.pillars.hawkes.runtime import NativeHistory
from seraph.market_calendar.native_sessions import NativeSessionSchedule
from seraph.shared_types import IST


class ReadOnlyHistory(NativeHistory):
    def __init__(self, path):
        self.path = Path(path).resolve()

    def connect(self):
        db = sqlite3.connect(self.path.as_uri()+'?mode=ro', uri=True, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        return db


old = ROOT/'docs/evidence/engineering-closeout-2026-10-24'
config = json.loads((old/'native-config-with-session-policy.json').read_text())
prior = json.loads((old/'native-full-session-readiness.json').read_text())['coverage']
schedule_path = old/'native-session-schedule/schedule.json'
schedule = NativeSessionSchedule.load(schedule_path)  # verifies all source bytes
history = ReadOnlyHistory(ROOT/'prototype_runs'/config['history_file'])
cutoff = '2026-10-24T18:03:19.852640+05:30'
# Freeze the old input/arrival cutoff; newer backfills cannot repair this result.
raw = history.coverage(config['members'], cutoff, window_start=prior['window_start'])
checked = history.coverage(config['members'], cutoff, window_start=prior['window_start'],
                           session_schedule=schedule)
keys = ('observed_sessions','observed_bins','required_members','missing_symbol_bars',
        'incomplete_bins','grid_gaps','excluded_noncommon_rows','input_end')
comparison = {k:dict(recorded=prior.get(k),reproduced=checked.get(k)) for k in keys}
match = all(v['recorded'] == v['reproduced'] for v in comparison.values())
result = dict(verified_at=datetime.now(IST).isoformat(), cutoff=cutoff,
    mode='read_only_historical_reproduction', raw_coverage=raw, schedule_coverage=checked,
    comparison=comparison, matches_recorded=match,
    validated_source_count=len(json.loads(schedule_path.read_text())['sources']),
    schedule_sha256=hashlib.sha256(schedule_path.read_bytes()).hexdigest(),
    estimator_run=False, database_mutated=False, publication_gate_changed=False,
    note='Reuses the committed session correction. No fit, backfill, gate change or current-data claim.')
Path(__file__).with_name('result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(dict(matches_recorded=match,raw_missing=raw['missing_symbol_bars'],
    corrected_missing=checked['missing_symbol_bars'],bins=checked['observed_bins'],
    sessions=checked['observed_sessions'],excluded_rows=checked['excluded_noncommon_rows'])))
raise SystemExit(0 if match else 1)
