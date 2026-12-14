"""Observe L2 freight, including sorted stock in the four destination bins."""
from freight import ROOT, snapshot, fetch, goods
import time
import json
import sys

PRODUCTS = {'casings':'Aluminum Casing', 'sheets':'Alclad Aluminum Sheet','copper':'Copper Ingot'}
LOCATIONS = {'casings':[2147267657,2147267656], 'sheets':[2147267619,2147267618], 'copper':[2147267558,2147267557]}
WORKS = {'casings':[2147319493], 'sheets':[2147319594], 'copper':[2147319595]}
def observe():
    row=snapshot()
    stores={int(x['ID'].split('_')[-1]):goods(x) for x in fetch('StorageInv') if x['ClassName']=='Build_StorageContainerMk2_C'}
    for group,ids in [('hm',LOCATIONS),('p1',WORKS)]:
        row[group]={}
        for item,actors in ids.items():
            for actor in actors:
                if set(stores[actor])-{PRODUCTS[item]}:
                    raise RuntimeError('Mixed stock in '+str(actor))
            row[group][item]=sum(stores[a].get(PRODUCTS[item],0) for a in actors)
    if row['derailed'] or row['fuse'] or row['path']!='PDE_NoError' or row['drive']!='SDLE_NoError':
        raise RuntimeError('Check rail and power')
    for dock,cargo in zip(row['docks']+row['cars'],['in','out','out','in','in','out']):
        if set(dock)-({'Copper Ingot'} if cargo=='in' else {'Aluminum Casing','Alclad Aluminum Sheet'}):
            raise RuntimeError('Unexpected freight')
    row['reserve']=round(row['available']-row['draw'],1)
    machines=fetch('Factory')
    checks={'sheet':'2147319596','casing':'2147319751','left_wire':'2147155856',
        'right_wire':'2147156230','source':'2147191693','scrap':'2147319992','solution':'2147319993'}
    row['machines']={}
    for name,suffix in checks.items():
        m,=[v for v in machines if v['ID'].endswith(suffix)]
        row['machines'][name]={'active':m['IsProducing'],'rate':round(m['production'][0]['CurrentProd'],2),
            'in':{v['Name']:round(v['Amount'],2) for v in m['InputInventory']},
            'out':{v['Name']:round(v['Amount'],2) for v in m['OutputInventory']}}
    return row

if __name__=='__main__':
    for i in range(int(sys.argv[1]) if len(sys.argv)>1 else 1):
        for attempt in range(3):
            try:
                r=observe()
                break
            except OSError:
                if attempt==2:raise
                time.sleep(.5)
        with (ROOT/'freight-flow.jsonl').open('a') as f:f.write(json.dumps(r)+'\n')
        if i%10==0:print(r['game'],r['status'],r['pos'][:2],r['cars'],r['docks'],r['hm'],r['p1'],flush=True)
        if len(sys.argv)>1:time.sleep(5)
