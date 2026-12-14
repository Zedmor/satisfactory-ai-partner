from freight import fetch, ROOT
import json,time
codes={'2146645853':'CN101','2146645765':'MN101','2146645683':'MN102','2147401892':'computer','2147319884':'silica1','2147319883':'silica2','2147319882':'silica3','2147143546':'quartz'}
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
  if m['ID'].startswith('Build_StorageContainerMk2_C_214664'):row[m["ID"][-4:]]=inv(m["Inventory"])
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
  with (ROOT.parent/'r1/commission/test.jsonl').open('a') as f:print(json.dumps(row),file=f)
  if j==0:print(row,flush=True)
