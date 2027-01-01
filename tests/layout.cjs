const assert = require("node:assert/strict")
const fs = require("node:fs")
const vm = require("node:vm")
const js = fs.readFileSync("components/desktop/layout.js", "utf8")
const old = {location:"bottom", height:42}
const state = [old]
const sandbox = {
    panels: () => state.slice(),
    print: () => {},
    Panel: class {
        constructor() {state.push(this); this.ids=[]}
        addWidget(id) {this.ids.push(id); return true}
    }
}
vm.runInNewContext(js, sandbox)
assert.equal(state.length, 1)
for (let i=0;i<2;i++) vm.runInNewContext(js.replace("false /* APPLY */", "true"), sandbox)
assert.deepEqual(state.map(p=>p.height), [42,30,46])
assert.equal(state[1].ids[1], "org.y700.statusbar.hud")
assert.equal(state[2].ids[0], "org.y700.assistive.ball")
state.length=0
vm.runInNewContext(js.replace("false /* APPLY */", "true"), sandbox)
assert.deepEqual(state.map(p=>p.height), [30,54,46])
console.log("layout OK")
