// SPDX-License-Identifier: GPL-3.0-only
import QtQuick
import QtQuick.Window
Item{
    id:r
    readonly property var railControl:wheel
    required property var host
    property string stateName:"off"
    property bool linked:stateName==="linked"
    property bool picking:host.view===6
    property bool settings:false
    property int speed:control.get("wheelSpeed",1)
    property int pageSize:control.get("wheelPage",1)
    property bool reverse:!!control.get("wheelReverse",0)
    property bool inertia:!!control.get("wheelInertia",0)
    property string hint:""
    property point aim:Qt.point(-1,-1)
    property int lastY:0
    property int lastH:0
    property real phase:0
    function beginPick(){
        railControl.abort();settings=false
        lastY=host.railY;lastH=host.railH
        host.view=6;hint="";pickTimeout.restart()
    }
    function blocked(x,y){
        const b=host.board
        return host.kb && x>b.x-3&&x<b.x+b.width+3&&y>Screen.height-b.y-b.height-3&&y<Screen.height-b.y+3
    }
    function overlap(x,y){
        const dx=host.edgeLeft?x:Screen.width-x
        const py=picking?lastY:host.railY
        return dx<host.railWidth+14&&y>py-4&&y<py+(picking?lastH:host.railH)+4
    }
    function validate(){
        if(linked&&!picking&&(blocked(aim.x,aim.y)||overlap(aim.x,aim.y)))railControl.invalidate()
    }
    function pick(x,y){
        if(blocked(x,y)||overlap(x,y)){hint="请避开键盘和滚轮";return}
        aim=Qt.point(Math.round(x),Math.round(y));host.view=5;pickTimeout.stop()
        stateName="moving";railControl.choose(aim.x,aim.y)
    }
    function cancel(){
        pickTimeout.stop()
        if(linked)host.view=5;else host.closeMenu()
    }
    function touch(){shortcuts.touch()}
    function need(){
        if(linked)return true
        if(stateName==="lost"||stateName==="pick")beginPick()
        return false
    }
    onVisibleChanged:if(!visible){host.dragRail=-1;settings=false;pickTimeout.stop();railControl.abort()}
    Connections{
        target:wheel
        function onState(s){r.stateName=s;if(s==="pick")r.beginPick();if(s==="linked")r.validate()}
        function onHint(s){control.note(s)}
        function onClosed(){r.host.closeMenu()}
    }
    Connections{
        target:r.host
        function onBoardChanged(){Qt.callLater(r.validate)}
        function onKbChanged(){Qt.callLater(r.validate)}
        function onRailYChanged(){if(r.host.dragRail<0)Qt.callLater(r.validate)}
        function onEdgeLeftChanged(){Qt.callLater(r.validate)}
    }
    Timer{id:pickTimeout;interval:18000;onTriggered:r.cancel()}
    Rectangle{
        anchors.fill:parent;visible:r.picking;color:"#26203245"
        Rectangle{
            x:r.host.edgeLeft?10:parent.width-width-10;y:r.lastY;width:r.host.railWidth;height:r.lastH;radius:width/2
            color:"#50142135";border.color:"#99ffffff"
        }
        MouseArea{
            id:overlay;anchors.fill:parent;objectName:"wheel_picker";preventStealing:true
            onPressed:r.touch()
            onReleased:m=>{r.touch();if(r.picking)r.pick(m.x,m.y)}
            onCanceled:r.cancel()
        }
        Rectangle{
            visible:overlay.pressed;x:overlay.mouseX-width/2;y:overlay.mouseY-height/2
            width:64;height:64;radius:32;color:"#186de9d0";border.color:"#39decb";border.width:3
            Rectangle{anchors.centerIn:parent;width:7;height:7;radius:4;color:"#106662"}
        }
        Rectangle{
            anchors.horizontalCenter:parent.horizontalCenter;y:18;height:54;width:350;radius:22;color:"#142135"
            Text{x:20;anchors.verticalCenter:parent.verticalCenter;color:"white";font.pixelSize:16;font.family:r.host.ff
                text:r.hint||"点选要滚动的区域，松手确认"}
            MouseArea{anchors.fill:parent;onPressed:r.touch()}
            Rectangle{
                x:parent.width-79;y:5;width:74;height:44;radius:19;color:"#2b4058"
                Text{anchors.centerIn:parent;color:r.host.accent;text:"取消";font.pixelSize:15}
                MouseArea{anchors.fill:parent;objectName:"wheel_cancel";onClicked:r.cancel()}
            }
        }
    }
    component Key:Rectangle{
        id:k
        property string title
        property string obj
        property bool accent:false
        property int fs:14
        signal hit()
        width:parent.width;height:46;radius:width/2
        color:tap.pressed?"#365771":"transparent"
        Text{anchors.centerIn:parent;color:k.accent?r.host.accent:r.host.ink;text:k.title;font.pixelSize:k.fs;font.family:r.host.ff}
        MouseArea{id:tap;objectName:k.obj;anchors.fill:parent;preventStealing:true
            property bool moving:false
            property real startY:0
            property int originalY:0
            onPressed:m=>{
                r.touch();railControl.abort()
                moving=false;startY=mapToItem(r.host.contentItem,m.x,m.y).y;originalY=r.host.railY
            }
            onPositionChanged:m=>{
                if(!pressed||k.obj!=="wheel_select")return
                const dy=mapToItem(r.host.contentItem,m.x,m.y).y-startY
                if(Math.abs(dy)<8&&!moving)return
                moving=true
                r.host.dragRail=Math.max(r.host.railTop,Math.min(r.host.railBottom,Math.round(originalY+dy)))
            }
            onReleased:m=>{
                r.touch()
                if(moving){r.host.saveRail();moving=false;r.validate();return}
                if(contains(Qt.point(m.x,m.y)))k.hit()
            }
            onCanceled:{if(moving)r.host.dragRail=-1;moving=false}
        }
        Rectangle{visible:k.obj==="wheel_select";width:19;height:3;radius:2;y:3
            anchors.horizontalCenter:parent.horizontalCenter;color:r.host.sub;opacity:.8}
    }
    Rectangle{
        anchors.fill:parent;visible:!r.picking;radius:width/2;color:"#142135"
        border.color:r.linked?"#558d90":"#819ab5"
        opacity:[.88,.94,1][r.host.opacityIndex]
        Column{
            id:col;x:5;y:5;width:parent.width-10;height:parent.height-10
            Key{visible:!r.settings;title:r.stateName==="waiting"?"…":r.stateName==="lost"?"定位":"◎";accent:true;fs:r.stateName==="lost"?14:24;obj:"wheel_select"
                onHit:if(r.stateName!=="waiting"&&r.stateName!=="moving")r.beginPick()}
            Key{visible:!r.settings;title:"上页";obj:"wheel_prev";onHit:if(r.need())railControl.turn(-1,r.pageSize)}
            Rectangle{
                id:track;visible:!r.settings;width:parent.width;height:col.height-230;radius:width/2
                color:drag.pressed?"#295455":"#23374d";clip:true
                Text{anchors.horizontalCenter:parent.horizontalCenter;y:4;text:"⌃";font.pixelSize:25;color:r.host.accent}
                Text{anchors.horizontalCenter:parent.horizontalCenter;y:parent.height-37;text:"⌄";font.pixelSize:25;color:r.host.accent}
                Item{
                    anchors.fill:parent;anchors.topMargin:35;anchors.bottomMargin:35;clip:true
                    Repeater{model:19
                        Rectangle{required property int index;x:12;y:(index-1)*8+(r.phase%8);height:1.5;width:parent.width-24;radius:1;color:"#718fa6"}}
                    Rectangle{anchors.centerIn:parent;width:parent.width-16;height:4;radius:2;color:r.host.accent}
                }
                MouseArea{
                    id:drag;objectName:"wheel_track";anchors.fill:parent;preventStealing:true
                    property real prev:0
                    onPressed:m=>{
                        r.touch();prev=m.y
                        if(!r.linked)return
                        railControl.press(m.y,r.reverse?-1:1,r.speed,r.inertia)
                        railControl.zone(m.y<39?-1:m.y>height-39?1:0)
                    }
                    onPositionChanged:m=>{
                        if(!pressed||!r.linked)return
                        r.phase=(r.phase+m.y-prev+800)%8;prev=m.y
                        railControl.move(m.y)
                    }
                    onReleased:m=>{
                        r.touch()
                        if(r.linked){railControl.move(m.y);railControl.release()}
                        else r.need()
                    }
                    onCanceled:railControl.abort()
                }
            }
            Key{visible:!r.settings;title:"下页";obj:"wheel_next";onHit:if(r.need())railControl.turn(1,r.pageSize)}
            Item{
                visible:r.settings;width:parent.width;height:col.height-92
                Column{
                    width:parent.width;anchors.centerIn:parent;spacing:8
                    Repeater{
                        model:["速度","下文","惯性","翻页"]
                        delegate:Rectangle{
                            required property int index
                            required property string modelData
                            width:col.width;height:Math.floor((col.height-120)/4);radius:15;color:option.pressed?"#34536a":"#263950"
                            Text{anchors.horizontalCenter:parent.horizontalCenter;y:5;font.pixelSize:12;color:r.host.sub;text:modelData}
                            Text{anchors.horizontalCenter:parent.horizontalCenter;y:24;font.pixelSize:14;color:r.host.accent
                                text:[["慢","中","快"][r.speed],r.reverse?"上滑":"下滑",r.inertia?"开启":"关闭",["短","中","长"][r.pageSize]][index]}
                            MouseArea{id:option;anchors.fill:parent;objectName:"wheel_option"+index
                                onPressed:r.touch()
                                onClicked:{
                                    if(index===0){r.speed=(r.speed+1)%3;r.host.remember("wheelSpeed",r.speed)}
                                    if(index===1){r.reverse=!r.reverse;r.host.remember("wheelReverse",r.reverse)}
                                    if(index===3){r.pageSize=(r.pageSize+1)%3;r.host.remember("wheelPage",r.pageSize)}
                                    if(index===2){r.inertia=!r.inertia;r.host.remember("wheelInertia",r.inertia)}
                                }}
                        }
                    }
                }
            }
            Key{title:r.settings?"完成":"⚙";fs:r.settings?14:21;accent:true;obj:"wheel_options";onHit:r.settings=!r.settings}
            Key{title:"×";fs:24;obj:"wheel_close";onHit:r.host.closeMenu()}
        }
    }
}
