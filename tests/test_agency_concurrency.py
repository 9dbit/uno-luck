import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from app import agency


def test_separate_players_reserve_together_and_duplicate_picks_replay(tmp_path, monkeypatch):
    monkeypatch.setenv('AGENCY_WALLET_MODE', 'sandbox')
    monkeypatch.setenv('UNO_AGENCY_DB_PATH', str(tmp_path/'uno.sqlite'))
    barrier = threading.Barrier(2, timeout=5)
    reserves = []

    def wallet_call(action, data):
        if action == 'reserve':
            reserves.append(data['round_ref'])
            barrier.wait()
            return {'id': data['round_ref']}
        assert action == 'status'
        return {'balance': '1000', 'reserved': '0'}

    monkeypatch.setattr(agency, 'remote', wallet_call)
    def player(cookie):
        digest = agency.sha(cookie)
        s = {'tenant_id': 'demo', 'player_id': cookie[0], 'session_id': cookie[0],
             'coin_scale': 0, 'game': 'uno-luck'}
        db = agency.db_open()
        try:
            db.execute('INSERT INTO agency_launches VALUES(?,?,?,?,?)',
                       (digest, 'redeem-'+digest, digest, json.dumps(s), time.time()))
        finally:
            db.close()
        request = SimpleNamespace(cookies={agency.COOKIE: cookie}, headers={'x-uno-client':'spin-ui'})
        return request, {'request_id': str(uuid.uuid4()), 'stake': 25, 'expected_phase': 1}

    a, b = player('a'*64), player('b'*64)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(agency.pick, req, SimpleNamespace(headers={}), payload)
                   for req, payload in (a, a, b)]
        first, replay, other = [f.result(timeout=10) for f in futures]
    assert first['round'] == replay['round']
    assert sum([first['replayed'], replay['replayed']]) == 1
    assert first['round']['id'] != other['round']['id']
    assert len(set(reserves)) == len(reserves) == 2
