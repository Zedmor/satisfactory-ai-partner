import {test} from 'node:test';
import assert from 'node:assert/strict';
import {changedJobs,mentionText} from './foreman.mjs';
test('only explicit operator mentions in #satisfactory',()=>{
 const m={author:{id:'owner'},mentions:{users:new Set(['123'])},content:'<@123> where?',guildId:'server',channelId:'channel'};
 const text=x=>mentionText(x,'123','server','channel','owner');
 assert.equal(text(m),'where?');
 for(const override of [{author:{id:'random'}},{channelId:'wrong'},{author:{bot:true,id:'owner'}},{webhookId:'123'},{guildId:'other'},{mentions:{users:new Set()}}])
   assert.equal(text({...m,...override}),null);
});
test('no historical posts, repeated outcomes or mid-job notices',()=>{
 const ready={id:'one',status:'ready'},failed={id:'two',status:'failed'};
 assert.deepEqual(changedJobs(null,[ready]),[]);
 assert.deepEqual(changedJobs({one:'ready'},[ready]),[]);
 assert.deepEqual(changedJobs({one:'running'},[ready,failed]),[failed,ready]);
 assert.deepEqual(changedJobs({},[{id:'one',status:'running'}]),[]);
});

import {queueChanges,queueText,manageQueue} from './foreman.mjs';
test('construction summaries disclose status and ignore old and repeated receipts',()=>{
 const board={worker:'telemetry offline',paused:false,jobs:[{id:'test',state:'done',title:'First job',changed:1},
    {id:'two',state:'review',title:'Second job',changed:2},{id:'other',state:'cancelled',title:'Third job'}]};
 assert.deepEqual(queueChanges(null,board),[]);
 assert.deepEqual(queueChanges({test:'done',two:'queued'},board),[board.jobs[1]]);
 assert.deepEqual(queueChanges({test:'done',two:'review'},board),[]);
 assert.match(queueText(board),/1 of 2.*telemetry offline/);
 assert.match(queueText({...board,paused:true}),/1 of 2.*paused/);
});
test('Discord cannot arm stamps, approve receipts or pass shell arguments',async()=>{
 for(const op of ['arm','verify','resolve','tick','cancel']){
   await assert.rejects(manageQueue(op,'foo',2,'Check work'));
 }
 for(const name of ['a b','--help','a/../b','',null]){
   await assert.rejects(manageQueue('add',name,2,'test'));
 }
});
