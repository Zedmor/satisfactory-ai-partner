"""Compare C3 shipments, dock stock and machine rates over actual play time."""
import argparse
import json
from pathlib import Path
import time

import actions
import foreman as f

ROOT = Path(__file__).resolve().parents[1] / 'planner/runs/c3/commission'


def sample():
    api = f.api_cache()
    game = api('getSessionInfo')
    f.need(game['SessionName'] == 'test' and not game['IsPaused'], 'Load the test world')
    with actions.bridge() as client:
        token = actions.client_scope.set(client)
        try:
            st = actions.status()
            f.need(st['session'] == 'test' and not st['paused'], 'Check pilot world')
            worker = actions.call('warehouse', op='construction', command='status',
                                  session='test', expected_epoch=st['epoch'])
        finally:
            actions.client_scope.reset(token)
    f.need(worker['version'] >= 9 and not worker.get('fault') and not worker.get('c3Fault'),
           'Check C3 worker')
    status = f.eastern_observation(api)
    machines = {m['ID']: m for m in api('getFactory')}
    hmf = machines['Build_ManufacturerMk1_C_2146929165']
    dock, = [b for b in api('getStorageInv') if b['ID'] == 'Build_StorageContainerMk2_C_2147112479']
    power, = [g for g in api('getPower') if 3 in g['AssociatedCircuits']]
    return dict(at=time.time(), play=game['TotalPlayDuration'], epoch=st['epoch'],
                sent=worker.get('c3Frames', 0), receipt=worker.get('c3Delivery'),
                held=sum(i['Amount'] for i in dock['Inventory']), status=status,
                inputs={i['Name']:i['Amount'] for i in hmf['InputInventory']},
                heavyRate=hmf['production'][0]['CurrentProd'],
                reserveMW=power['PowerProduction']-power['PowerConsumed'])


def assess(rows):
    for a,b in zip(rows,rows[1:]):
        f.need(a['epoch'] == b['epoch'] and 0 < b['play'] - a['play'] <= 25
               and 0 < b['at'] - a['at'] <= 25 and b['sent'] >= a['sent'],
               'Interrupted sample or counter reset')
    first, last = rows[0], rows[-1]
    seconds = last['play'] - first['play']
    return dict(playSeconds=seconds, delivered=last['sent']-first['sent'],
                deltaStock=last['held']-first['held'], minReserveMW=min(r['reserveMW'] for r in rows),
                heavyRateLast=last['heavyRate'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=1)
    args = parser.parse_args()
    f.need(1 <= args.samples <= 360, 'Use 1 to 360 samples')
    dest = ROOT / time.strftime('c3-duty-%Y%m%d-%H%M%S.json')
    rows = []
    for i in range(args.samples):
        if i:
            time.sleep(10)
        rows.append(sample())
        summary = assess(rows)
        dest.write_text(json.dumps(dict(rows=rows, summary=summary), indent=2)+'\n')
        print(rows[-1]['status'], summary, flush=True)
