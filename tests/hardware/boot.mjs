import {spawn,execFileSync} from 'node:child_process'
import {createInterface} from 'node:readline'
import {setTimeout as wait} from 'node:timers/promises'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
const child=spawn('./target/debug/androlatord',['test.db'],{stdio:['pipe','pipe','inherit']})
const input=createInterface({input:child.stdout})[Symbol.asyncIterator]()
async function ask(op,params={}){
  child.stdin.write(JSON.stringify({v:1,op,...params})+'\n')
  const r=JSON.parse((await input.next()).value)
  if(r.error) throw Error(r.error)
  return r
}
async function until(state,detail){
  let previous=''
  for(let i=0;i<170;i++){
    const r=(await ask('list')).profiles[0]
    if(previous!==r.state){console.log(r.state,r.detail);previous=r.state}
    if(r.state==='Failed'||r.detail==='Installation failed')throw Error(JSON.stringify(r))
    if(r.state===state && (!detail || r.detail===detail))return
    await wait(2000)
  }
  throw Error('Timeout: '+state)
}
try{
  assert.equal((await ask('list')).managed,true)
  const profile={name:'CI',kind:'Phone',avd:'@managed',cores:2,ram:2,renderer:'swiftshader',cold:true}
  const id=(await ask('add',profile)).profiles[0].uid
  await ask('start',{id})
  await assert.rejects(ask('start',{id}),/Already running/)
  await until('Running')
  await ask('install',{id,file:resolve(process.argv[2])})
  await until('Running','APK installed')
  const adb=(...args)=>execFileSync('adb',['-e',...args],{encoding:'utf8',timeout:20000})
  const home='dev.androlator.home/.HomeActivity'
  assert.match(adb('shell','am','start','-W','-n',home),/Status: ok/)
  await wait(2500)
  assert.match(adb('shell','dumpsys','activity','activities'),/ResumedActivity.*dev\.androlator\.home/i)
  assert.match(adb('shell','pm','path','dev.androlator.home'),/package:/)
  adb('shell','touch','/data/local/tmp/androlator-persist')
  await ask('stop',{id})
  await until('Stopped')
  await ask('start',{id})
  await until('Running')
  adb('shell','test','-f','/data/local/tmp/androlator-persist')
  let found=false
  for(let retry=0;retry<15;retry++){
    if(adb('shell','pm','list','packages','dev.androlator.home').includes('package:dev.androlator.home')){
      found=true;break
    }
    await wait(1000)
  }
  assert.ok(found,'Launcher package missing after cold boot')
  assert.match(adb('shell','pm','path','dev.androlator.home'),/package:/)
  assert.match(adb('shell','am','start','-W','-n',home),/Status: ok/)
  await ask('stop',{id})
  await until('Stopped')
}finally{child.stdin.end()}
