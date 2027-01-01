// SPDX-License-Identifier: GPL-3.0-only
// Loaded only while the user has the wheel open. No window names, contents or persistent history.
var seen=null;
function report(reset) {
    var p=workspace.cursorPos, w=workspace.activeWindow;
    var hit=workspace.windowAt(p,1);
    var ok=w && hit.length && hit[0]===w;
    callDBus("org.y700.Side","/Side","org.y700.Side","WheelState",
             [reset?1:0,Math.round(p.x),Math.round(p.y),ok?1:0,w?w.pid:0].join(" "));
}
function resized(){report(true);}
function activate(){
    if(seen){try{seen.frameGeometryChanged.disconnect(resized);}catch(e){}}
    seen=workspace.activeWindow;
    if(seen)seen.frameGeometryChanged.connect(resized);
    report(true);
}
workspace.windowActivated.connect(activate);
workspace.cursorPosChanged.connect(function(){report(false);});
if(workspace.stackingOrderChanged)workspace.stackingOrderChanged.connect(function(){report(false);});
workspace.windowAdded.connect(function(){report(false);});
workspace.windowRemoved.connect(function(){report(false);});
activate();
