import actions,time,json,sys,math
from pathlib import Path

TARGETS=["Build_ConveyorBeltMk"+x for x in ("1_C_2146977033","3_C_2147267302","1_C_2146962520","1_C_2147263543")]
GIFTS=["Build_ConveyorBeltMk3_C_"+x for x in ("2147349512","2147349510","2147031147","2147029961")]

def run(expected,commit,gifts=False):
    targets=GIFTS if gifts else TARGETS
    code="Desc_Gift_C" if gifts else "Desc_OreBauxite_C"
    f=Path(__file__).resolve().parents[1]/"planner/runs/e1/survey/stator-cleanup.jsonl"
    if gifts:f=f.with_name("circuit-cleanup.jsonl")
    start=actions.status()
    actions.epoch_scope.set(start['epoch'])
    def wh(op,**kw):
        return actions.call("warehouse",session="test",op=op,**kw)
    def quantity():
        return wh("bag")["items"].get(code,0)
    assert quantity()==expected
    quiet=0
    for i in range(230):
        now=actions.status()
        assert now['session']=="test" and now['mode']=="foot" and now['health']==100 and not now['paused']
        assert now['speed_cm_s']<1 and math.dist(list(start['position_cm'].values()),list(now['position_cm'].values()))<10
        before=expected
        heads=[]
        for b in targets:
            r=wh("chain",target=b,inspect=True,collectOre=not gifts,collectGift=gifts,expected=expected,commit=commit,batch=True)
            heads.append((r.get('item'),r.get('moving',False)))
            if 'before' in r and commit:
                assert r['before']==expected and expected < r.get('after') <=expected+5,r
                expected=r['after']
                with f.open("a")as out:
                    print(json.dumps(dict(time=time.time(),belt=b,before=r['before'],after=r['after'],chain=r["name"])),file=out)
        if not commit:
            print(heads)
            return
        if i%10==0:print(i,expected,heads,flush=True)
        quiet=quiet+1 if expected==before else 0
        if quiet>=6:break
        time.sleep(.18)
    assert quantity()==expected
    print("Final bag",expected)
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description="Check or clear the two assigned stator or circuit board routes.")
    parser.add_argument("expected",type=int)
    parser.add_argument("--collect",action="store_true")
    parser.add_argument("--gifts",action="store_true")
    args=parser.parse_args()
    run(args.expected,args.collect,args.gifts)
