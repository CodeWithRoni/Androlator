import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {mkdtempSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
const db=join(mkdtempSync(join(tmpdir(),'androlator-')),'devices.db')
async function session(run){
  const p=spawn(process.argv[2],[db],{stdio:['pipe','pipe','inherit']})
  const reader=createInterface({input:p.stdout})[Symbol.asyncIterator]()
  const timeout=setTimeout(()=>p.kill(),40000)
  try{
    await run(async(op,fields={})=>{
      p.stdin.write(JSON.stringify({v:1,op,...fields})+'\n')
      return JSON.parse((await reader.next()).value)
    })
  } finally {
    p.stdin.end()
    if(p.exitCode===null)await once(p,'exit')
    clearTimeout(timeout)
    assert.equal(p.exitCode,0)
  }
}
const profile={name:"Office",kind:"Phone",avd:"@managed",cores:2,ram:2}
await session(async ask=>{
  assert.equal((await ask('list')).profiles.length,0)
  assert.equal((await ask('add',profile)).profiles[0].avd,'@managed')
  assert.ok((await ask('add',profile)).error)
  const list=(await ask('add',{...profile,name:'Tablet',kind:'Tablet'})).profiles
  assert.equal(list.length,2)
  assert.notEqual(list[0].uid,list[1].uid)
  assert.ok((await ask('edit',{...profile,id:1,dns:'invalid'})).error)
  assert.ok((await ask('edit',{...profile,id:1,name:'Tablet'})).error)
  assert.ok((await ask('edit',{...profile,id:1,avd:'../escape'})).error)
  assert.equal((await ask('list')).profiles[0].name,'Office')
  const updated=await ask('edit',{...profile,id:1,name:'Work',cold:true,network:'LTE',renderer:'swangle'})
  assert.equal(updated.profiles[0].name,'Work')
})
await session(async ask=>{
  const rows=(await ask('list')).profiles
  assert.equal(rows[0].network,'LTE')
  assert.equal(rows[0].renderer,'swangle')
  assert.equal(rows[0].cold,true)
  assert.equal(rows[1].network,'Full')
  assert.ok((await ask('stop',{id:2})).error)
  assert.equal((await ask('remove',{id:1})).profiles[0].name,'Tablet')
  assert.equal((await ask('remove',{id:2})).profiles.length,0)
})
console.log('Managed profile isolation, validation, edits, restart and removal passed')
