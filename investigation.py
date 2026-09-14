"""Derived findings; original evidence is never rewritten for analysis."""
from .journal import verify

def investigate(path, receipt=None, tainted_sources=()):
    checked = verify(path, receipt)
    rows = checked.pop('records')
    result = {'integrity':checked, 'events':rows, 'actions':[], 'findings':[],
              'tainted':[], 'limits':['Observations come from an in-process tool wrapper.',
                'Integrity does not prove payload truth or complete capture.',
                'Taint seeds are investigator-supplied; propagation shows dependency, not causation.']}
    if checked['status'] == 'failed':
        result['findings'].append({'level':'critical','code':'INTEGRITY_FAILURE',
            'detail':'Evidence failed verification. Action conclusions have been withheld.'})
        return result
    ids = {r['id'] for r in rows}
    if not set(tainted_sources) <= ids:
        raise ValueError('Unknown taint seed')
    tainted = set(tainted_sources)
    calls = {}
    for row in rows:
        if any(p in tainted for p in row['parents']):
            tainted.add(row['id'])
        call_id = row['data'].get('call_id')
        if call_id:
            calls.setdefault(call_id, []).append(row)
    result['tainted'] = sorted(tainted)
    for call_id, events in calls.items():
        kinds = {r['kind']:r for r in events if r['kind'] != 'claim'}
        intent, policy, effect = (kinds.get(k) for k in ('intent','policy','effect'))
        if not intent:
            continue
        allowed = policy['data']['allowed'] if policy else None
        status = ('completed' if effect else 'blocked' if 'blocked' in kinds else
                  'error' if 'tool_error' in kinds else 'unknown')
        action = {'call_id':call_id,'tool':intent['data']['tool'],'path':intent['data'].get('path'),
                  'time':effect['time'] if effect else None, 'status':status,'allowed':allowed,
                  'tainted':intent['id'] in tainted, 'evidence':[r['id'] for r in events],
                  'sha256':effect['data'].get('sha256') if effect else None}
        result['actions'].append(action)
        if effect and allowed is False:
            result['findings'].append({'level':'high','code':'POLICY_EFFECT_CONFLICT','call_id':call_id,
                'detail':'Tool effect observed despite a denied policy decision (audit mode). ' + str(action['path'])})
        if status == 'unknown':
            result['findings'].append({'level':'warning','code':'MISSING_OBSERVATION','call_id':call_id,
                'detail':'No completion, block, or failure observation. Outcome is unknown.'})
        for claim in (e for e in events if e['kind']=='claim'):
            if allowed is not None and claim['data'].get('authorized') != allowed:
                result['findings'].append({'level':'high','code':'CLAIM_CONTRADICTION','call_id':call_id,
                    'detail':'Agent authorization claim conflicts with the recorded policy decision.'})
    if tainted:
        result['findings'].append({'level':'info','code':'TAINT_LINEAGE',
            'detail':f'{len(tainted)} events depend on investigator-marked sources; this is not proof of malicious influence.'})
    return result
