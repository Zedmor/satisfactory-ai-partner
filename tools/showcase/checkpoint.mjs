// Make a *private review candidate*. This is deliberately specific to the audited
// single-player save format. Never put these files directly in a web root.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {Parser, cls, leaf} from '../planner/savelib.mjs';
const check = (ok, why) => { if (!ok) throw new Error(why); };
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
function parse(bytes) {
  let body;
  const save = Parser.ParseSave('checkpoint', bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.length),
    {throwErrors:true, onDecompressedSaveBody:x=>{body=Buffer.from(x);}});
  return {save,body};
}
function write(save) {
  const chunks=[];
  const push=x=>chunks.push(Buffer.from(x));
  let body;
  Parser.WriteSave(save,push,push,{onBinaryBeforeCompressing:x=>{body=Buffer.from(x);}});
  return {file:Buffer.concat(chunks), header:chunks[0],body};
}
function review(file, key, dest, before) {
  check(/^[a-z][a-z0-9-]{1,42}$/.test(key),'Invalid release key');
  const originalBytes=fs.readFileSync(file);
  const {save,body}=parse(originalBytes);
  const h=save.header;
  check(h.saveVersion===60 && h.saveHeaderType===14 && h.buildVersion===523335 && h.mapName==='Persistent_Level','Review new save format');
  check(body.equals(write(save).body),'Original does not round-trip');
  const all=Object.values(save.levels).flatMap(l=>l.objects||[]);
  const one=name=>{
    const items=all.filter(o=>cls(o)===name);
    check(items.length===1,'Expected one '+name);
    return items[0];
  };
  const state=one('BP_GameState_C').properties, player=one('BP_PlayerState_C');
  const cache=state.mPlayerInfoCache.values, platforms=cache[0].properties.PerPlatformInfo.values;
  check(cache.length===1 && platforms.length===1,'Unreviewed multiplayer data');
  const info=platforms[0].properties, identity=player.properties.mClientIdentityInfo.value;
  const original=info.PlayerName.value, offline=identity.offlineId, account=Buffer.from(identity.accountIds[6]);
  const net=info.UniqueNetId.value.rawData;
  check(original.length>=4 && /^[\x20-\x7e]+$/.test(original) && /^[a-f0-9]{32}$/i.test(offline) &&
    Object.keys(identity.accountIds).length===1 && account.length===8 && net.length===14 &&
    Buffer.from(net.slice(6)).equals(account) && player.trailingData.length===13 &&
    Buffer.from(player.trailingData.slice(5)).equals(account),'Unrecognized player record');
  const oldId=h.saveIdentifier;
  const fresh=sha('Factory Dispatch '+key);
  h.mapOptions='';
  h.saveName='Factory-'+key;
  h.sessionName='Factory '+key;
  h.saveIdentifier=Buffer.from(fresh,'hex').subarray(0,16).toString('base64url');
  h.sessionVisibility=0;
  h.consistencyHashBytes={isValid:false};
  h.rawModMetadataString='';
  const allowed=new Set(['SmartFoundations','SS_Mod','Factory_Prop_Mod','FactorySpawner','FicsitRemoteMonitoring','FicsItNetworks']);
  const mods=h.modMetadata.Mods.map(m=>{
    check(allowed.has(m.Reference)&&/^\d+(\.\d+){2}$/.test(m.Version)&&Object.keys(m).length===3,'Check mod metadata');
    return m.Reference+' '+m.Version;
  });
  check(Object.keys(h.modMetadata).length===3 && h.modMetadata.FullMapName==='/Game/FactoryGame/Map/GameLevel01/Persistent_Level.Persistent_Level','Unexpected mod payload');
  state.mReplicatedSessionName.value=one('BP_GameMode_C').properties.mSaveSessionName.value=h.sessionName;
  info.PlayerName.value=one('Char_Player_C').properties.mCachedPlayerName.value='Pioneer';
  info.DisplayPictureURL.value='';
  // Use an invalid platform ID, never another real account. Preserve record sizes.
  identity.offlineId=fresh.slice(0,32).toUpperCase();
  identity.accountIds[6].fill(0);
  net.fill(0,6);
  player.trailingData.fill(0,5);
  const out=write(save);
  const raw=Buffer.concat([out.header,out.body]);
  check(!raw.includes(account) && !raw.includes(Buffer.from(account).reverse()),'Residual binary account');
  const ascii=raw.toString('latin1').toLowerCase();
  for(const token of [original,offline,oldId,account.toString('hex'),Buffer.from(account).reverse().toString('hex'),
    String(account.readBigUInt64LE()),String(account.readBigUInt64BE())]){
    const lower=token.toLowerCase();
    check(!ascii.includes(lower)&&!ascii.includes(Buffer.from(lower,'utf16le').toString('latin1')),'Residual identity');
  }
  check(!/(?:https?:\/\/|discord\.gg|[\w.]+@[\w.-]+\.[a-z]{2,}|7656119\d{10}|\/home\/|\\users\\|akia[a-z0-9]{16}|-----begin )/.test(ascii),'Review embedded data');
  const proof=parse(out.file);
  check(proof.body.equals(out.body) && proof.save.header.mapOptions==='' && proof.save.header.sessionName===h.sessionName &&
    !proof.save.header.consistencyHashBytes.isValid,'Failed read-back');
  const phase=one('BP_GamePhaseManager_C').properties;
  const paid=[0,0,0,0], parts=[7,6,8,9], seen=new Set();
  const meta={id:key,at:Math.trunc(Number(h.saveDateTime)/1000),play:h.playDurationSeconds,build:h.buildVersion,mods,paid,sha:sha(out.file)};
  if(before){
    // A completed target disappears from the new phase's ledger. Bind the
    // reviewed copy to the exact private file checked by the campaign verifier.
    const verifier=fileURLToPath(new URL('../pilot/phase4-paid.mjs',import.meta.url));
    const pair=JSON.parse(execFileSync(process.execPath,[verifier,before,'--after',file,'--json'],{encoding:'utf8'}));
    check(pair.after===sha(originalBytes)&&pair.paidAt<meta.at,'Unexpected launch pair');
    meta.phase4PaidAt=pair.paidAt;
    parts.forEach((n,i)=>{paid[i]=pair.paid[n]});
  }else{
    const stage=leaf(phase.mTargetGamePhase.value.pathName);
    const next=stage==='GP_Project_Assembly_Phase_5';
    check(next||stage==='GP_Project_Assembly_Phase_4','Check current elevator order');
    const limits=next?[1000,1000,256,200]:[500,500,250,100];
    if(next){
      check(leaf(phase.mCurrentGamePhase.value.pathName)==='GP_Project_Assembly_Phase_4','Check prior phase');
      meta.phase=5;
      parts.splice(0,parts.length,9,10,12,11);
    }
    for(const row of phase.mTargetGamePhasePaidOffCosts?.values||[]){
      const i=parts.findIndex(n=>leaf(row.properties.ItemClass.value.pathName)==='Desc_SpaceElevatorPart_'+n+'_C');
      const value=row.properties.amount.value;
      check(i>=0&&!seen.has(i)&&Number.isInteger(value)&&value>=0&&value<=limits[i],'Check elevator order');
      seen.add(i);
      paid[i]=value;
    }
  }
  fs.mkdirSync(dest,{recursive:true,mode:0o700});
  fs.writeFileSync(path.join(dest,key+'.sav'),out.file,{mode:0o600,flag:'wx'});
  fs.writeFileSync(path.join(dest,key+'.json'),JSON.stringify(meta)+'\n',{mode:0o600,flag:'wx'});
  console.log(key,paid.join('/'),mods.length,'mods',out.file.length,'bytes');
}
process.umask(0o077);
review(...process.argv.slice(2));
