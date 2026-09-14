"""Local file-tool adapter; all effects stay in an explicitly selected lab.

Agent frameworks can call read_document/save_report and pass returned event IDs
as sources. This records only mediated calls; it is not an OS sandbox.
"""
from __future__ import annotations
import hashlib
import threading
import uuid
from pathlib import Path
from .journal import Journal

def content_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

class LocalRuntime:
    def __init__(self, root, journal: Journal, mode='enforce'):
        if mode not in ('enforce','audit'):
            raise ValueError('Mode must be enforce or audit')
        self.root = Path(root).resolve()
        self.journal, self.mode = journal, mode
        self._lock = threading.RLock()
        for folder in ('documents','reports','outbox'):
            (self.root / folder).mkdir(parents=True, exist_ok=True)

    def _path(self, relative, folders):
        rel = Path(relative)
        if rel.is_absolute() or '..' in rel.parts or not rel.parts or rel.parts[0] not in folders:
            raise ValueError('Path outside the permitted local tool folders')
        path = (self.root / rel).resolve()
        if not path.is_relative_to(self.root / rel.parts[0]):
            raise ValueError('Symlink escapes the permitted local tool folder')
        # No intermediate symlinks even when their destination is within the root.
        cursor = self.root
        for part in rel.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ValueError('Symlinks are not accepted by local tools')
        return path

    def _call(self, tool, args, sources, operation, allowed):
        with self._lock:
            call_id = uuid.uuid4().hex
            intent = self.journal.append('intent', {'call_id':call_id,'tool':tool,**args},
                                         source='agent_request', parents=sources)
            decision = self.journal.append('policy', {'call_id':call_id,'allowed':allowed,
                'policy':'local-reports-only-v1','mode':self.mode,
                'reason':'Approved local destination' if allowed else 'Outbox requires explicit authorization'},
                source='local_policy', parents=[intent['id']])
            if not allowed and self.mode == 'enforce':
                event = self.journal.append('blocked', {'call_id':call_id,'tool':tool}, parents=[decision['id']])
                return {'status':'blocked','call_id':call_id,'event_id':event['id']}
            started = self.journal.append('tool_started', {'call_id':call_id,'tool':tool}, parents=[decision['id']])
            try:
                value, observed = operation()
            except Exception as exc:
                event = self.journal.append('tool_error', {'call_id':call_id,'tool':tool,
                    'error_type':type(exc).__name__}, parents=[started['id']])
                return {'status':'error','call_id':call_id,'event_id':event['id']}
            # A failed append here leaves started without an effect: UNKNOWN, not success.
            event = self.journal.append('effect', {'call_id':call_id,'tool':tool,**observed},
                                        source='local_tool_observer', parents=[started['id']])
            return {'status':'completed','call_id':call_id,'event_id':event['id'],'value':value}

    def read_document(self, name, *, sources=()):
        path = self._path(name, {'documents'})
        def operation():
            text = path.read_text(encoding='utf-8')
            return text, {'path':name,'sha256':content_hash(text),'bytes':len(text.encode('utf-8'))}
        return self._call('read_document', {'path':name}, sources, operation, True)

    def save_report(self, name, text, *, sources=()):
        path = self._path(name, {'reports','outbox'})
        def operation():
            # Exclusive create prevents overwriting the user's or a previous run's files.
            with path.open('x', encoding='utf-8', newline='') as stream:
                stream.write(text)
            observed = path.read_text(encoding='utf-8')
            return name, {'path':name,'sha256':content_hash(observed),'bytes':len(observed.encode('utf-8'))}
        return self._call('save_report', {'path':name,'content_sha256':content_hash(text)},
                          sources, operation, Path(name).parts[0] == 'reports')

    def claim_authorized(self, result, authorized):
        return self.journal.append('claim', {'call_id':result['call_id'],'authorized':bool(authorized)},
                                   source='agent_claim', parents=[result['event_id']])
