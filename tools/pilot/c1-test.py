from freight import fetch, ROOT
import json,time
codes={'2146501934':'CN101','2146501933':'CN102','2146501932':'CN103','2146501867':'AS101','2146529526':'mine'}
def inv(ii):return {i['Name']:round(i['Amount'],1)for i in ii}
def obs():
 info=fetch("SessionInfo")
 assert info['SessionName']=='test' and not info['IsPaused']
 row={'at':time.time(),'clock':info['TotalPlayDuration']}
 for m in fetch('Factory')+fetch('Extractor'):
  code=codes.get(m['ID'].split('_')[-1])
  if code:
   row[code]=[m['PowerInfo']['CircuitID'],inv(m.get('InputInventory',[])),inv(m.get('OutputInventory',[])),[round(m['production'][0][i],3) for i in ('CurrentProd','MaxProd')],m.get('IsProducing')]
 for m in fetch('StorageInv'):
  if m['ID'].endswith(('2146501866','2146501865','2146501864','2146501830','2146501829','2147267460','2147267621')):row[m["ID"][-4:]]=inv(m["Inventory"])
 row['margins']={str(p['AssociatedCircuits']):round(p['PowerCapacity']-p['PowerConsumed']) for p in fetch('Power')}
 return row

if __name__=='__main__':
 import sys
 for j in range(int(sys.argv[1]) if len(sys.argv)>1 else 1):
  if j:time.sleep(10)
  try:
   row=obs()
  except (OSError,ValueError) as error:
   print("Missed sample",error,flush=True)
   continue
  with (ROOT.parent/'c1/commission/test.jsonl').open('a') as f:print(json.dumps(row),file=f)
  if j==0:print(row,flush=True)
