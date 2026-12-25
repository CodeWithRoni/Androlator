const test = require("node:test")
const assert = require("node:assert/strict")
const fs = require("node:fs")
const vm = require("node:vm")
const logic = {}
vm.runInNewContext(fs.readFileSync("apps/desktop/Logic.js","utf8"), logic)
const rows = [{name:"Office",kind:"Phone",avd:"Pixel_8"},{name:"বাসা",kind:"Tablet",avd:""}]
test("group and query intersect",()=>{
  assert.equal(logic.filtered(rows,"Phone","  pIXEL ").length,1)
  assert.equal(logic.filtered(rows,"Tablet","office").length,0)
  assert.equal(logic.filtered(rows,"","বাসা")[0].kind,"Tablet")
  assert.equal(logic.filtered(rows,"","").length,2)
})
test("bounded history and percentages",()=>{
  let series=[]
  for(let i=0;i<150;i++)series=logic.history(series,i)
  assert.equal(series.length,48)
  assert.equal(series[47],100)
  assert.equal(logic.history([], -3)[0],0)
})
test("add request",()=>{
  assert.deepEqual(JSON.parse(JSON.stringify(logic.config("  Work ","Phone","Pixel_8",2,4))),
    {op:"add",name:"Work",kind:"Phone",avd:"Pixel_8",cores:2,ram:4})
})
