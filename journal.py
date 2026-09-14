"""Versioned JSONL evidence with detached checkpoint verification.

Single writer, trusted process and filesystem. An independently retained receipt
pins a chain prefix; it is NOT an authenticated signature or proof of truth.
"""
from __future__ import annotations
import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

ZERO = '0' * 64

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def verify(path, receipt=None):
    """Return parsed records only as evidence, never execute their contents."""
    records, errors, seen = [], [], set()
    previous, run_id = ZERO, None
    try:
        raw = Path(path).read_text(encoding='utf-8')
        for number, line in enumerate(raw.splitlines(), 1):
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError('record is not an object')
            required = {'schema','run_id','seq','id','time','kind','source','data','parents','prev','hash'}
            if set(row) != required or row['schema'] != 1:
                raise ValueError('unsupported record schema')
            if not isinstance(row['data'], dict) or not isinstance(row['parents'], list):
                raise ValueError('invalid payload or parents')
            if number == 1:
                run_id = row['run_id']
            if row['run_id'] != run_id or row['seq'] != number:
                errors.append(f'Record {number}: run or sequence mismatch')
            if row['id'] in seen:
                errors.append(f'Record {number}: duplicate event ID')
            if any(parent not in seen for parent in row['parents']):
                errors.append(f'Record {number}: missing or forward dependency')
            if row['prev'] != previous:
                errors.append(f'Record {number}: predecessor mismatch')
            body = {k:v for k,v in row.items() if k != 'hash'}
            if row['hash'] != digest(body):
                errors.append(f'Record {number}: content digest mismatch')
            previous = row['hash']
            seen.add(row['id'])
            records.append(row)
        if not records:
            errors.append('Empty journal')
        if receipt is not None:
            if (receipt.get('schema') != 1 or receipt.get('count') != len(records)
                or receipt.get('head') != previous or receipt.get('run_id') != run_id):
                errors.append('Receipt mismatch: truncation, replacement, or different checkpoint')
    except (OSError, ValueError, TypeError, KeyError) as exc:
        errors.append(f'Unreadable evidence: {exc}')
    return {'status': 'failed' if errors else ('verified' if receipt else 'unanchored'),
            'errors':errors, 'count':len(records), 'head':previous,
            'run_id':run_id, 'records':records}

class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Refuse to replace an existing investigation.
        with self.path.open('x', encoding='utf-8'):
            pass
        self.run_id = uuid.uuid4().hex
        self._count, self._head, self._ids = 0, ZERO, set()
        self._lock = threading.RLock()

    def append(self, kind, data, *, source='witness', parents=()):
        with self._lock:
            if any(parent not in self._ids for parent in parents):
                raise ValueError('Dependencies must refer to earlier recorded events')
            row = {'schema':1, 'run_id':self.run_id, 'seq':self._count+1,
                   'id':uuid.uuid4().hex, 'time':datetime.now(timezone.utc).isoformat(),
                   'kind':str(kind), 'source':str(source), 'data':data,
                   'parents':list(parents), 'prev':self._head}
            # Snapshot nested caller-owned data before hashing or writing.
            row = json.loads(canonical(row))
            row['hash'] = digest(row)
            with self.path.open('a', encoding='utf-8', newline='\n') as stream:
                stream.write(canonical(row).decode('utf-8')+'\n')
                stream.flush()
                os.fsync(stream.fileno())
            self._count, self._head = row['seq'], row['hash']
            self._ids.add(row['id'])
            return json.loads(canonical(row))

    def checkpoint(self):
        with self._lock:
            return {'schema':1, 'run_id':self.run_id, 'count':self._count, 'head':self._head}

    def save_receipt(self, path):
        with Path(path).open('x', encoding='utf-8') as stream:
            json.dump(self.checkpoint(), stream, indent=2)
