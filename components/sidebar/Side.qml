import QtQuick
import QtQuick.Window
import QtQuick.Layouts
import org.kde.layershell 1.0 as LS

Window {
    id: root
    title: "Y700 侧边工具箱"
    flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.Tool
    color: "transparent"
    visible: true
    // 0 edge, 1 shortcuts, 2 controls, 3 settings, 4 shortcut palette
    property int rest: control.get("rest",1)
    property int view: rest
    property bool full: view>=2 && view<=4
    property bool rolling:view===5 || view===6
    property bool left: !!control.get("left",0)
    property bool portrait: Screen.height>Screen.width
    property real landscapeY: positionPreference("landscape",46)
    property real portraitY: positionPreference("portrait",53)
    property real pct: portrait?portraitY:landscapeY
    property int sizeIndex: control.get("size",1)
    property int opacityIndex: control.get("opacity",1)
    property int first: control.get("first",0)
    property int second: control.get("second",1)
    property bool low: !!control.get("low",0)
    property bool plug: !!control.get("plug",0)
    property int policy:-1
    property bool fixedAngle:policy===0
    property bool rotating:false
    property bool kb: false
    property string stage: ""
    property bool desktop: false
    property bool top: true
    property bool busy: false
    property int mode: 1
    property int battery: -1
    property bool charging: false
    property rect board: Qt.rect(0,0,0,0)
    property bool recording: stage!==""
    property string message: ""
    readonly property string ff: "Noto Sans CJK SC"
    readonly property color ink: "#f4f7ff"
    readonly property color sub: "#aebfd6"
    readonly property color accent: "#7fe2d0"
    readonly property color coral: "#ff9c9e"
    readonly property color neutral: "#273448"
    readonly property int keySize: [46,54,62][sizeIndex]
    readonly property var actions:["keys","mic","top","desk","rotation","shortcuts","pin0","pin1","wheel"]
    readonly property var labels:["键盘","语音","顶栏","桌面","方向锁定","快捷键","","","滚轮"]
    readonly property var energy:["省电","均衡","高性能"]
    readonly property int wide: Math.min(306,Screen.width-14)
    readonly property int railWidth: [56,62,68][sizeIndex]
    property int wheelLandscape:control.get("wheelLandscape",-1)
    property int wheelPortrait:control.get("wheelPortrait",-1)
    property int wheelPosition:portrait?wheelPortrait:wheelLandscape
    property int dragRail:-1
    readonly property int railH:Math.min(Screen.height-20,[348,374,404][sizeIndex])
    readonly property int railTop:12
    readonly property int railBottom:Math.max(railTop,Screen.height-railH-12)
    readonly property int homeRail:wheelPosition<0?Math.round(Screen.height*.57-railH/2+23):
        railTop+Math.round((railBottom-railTop)*wheelPosition/1000)
    readonly property int railGoal:Math.max(railTop,Math.min(railBottom,dragRail<0?homeRail:dragRail))
    readonly property bool railUnder:kb&&(left?board.x<railWidth+16:board.x+board.width>Screen.width-railWidth-16)
    readonly property bool railFlip:railUnder&&space<railH+18&&board.y<railH+18&&
        (left?board.x+board.width<=Screen.width-railWidth-16:board.x>=railWidth+16)
    readonly property bool edgeLeft:rolling&&railFlip?!left:left
    readonly property int railY: {
        if(!railUnder||railFlip)return railGoal
        let upper=space-railH-6,lower=Screen.height-board.y+6
        if(railGoal<=upper||railGoal>=lower)return railGoal
        if(upper>=4&&(lower+railH>Screen.height-4||railGoal-upper<=lower-railGoal))return upper
        if(lower+railH<=Screen.height-4)return lower
        return space>=board.y?4:Screen.height-railH-4
    }
    function saveRail(){
        const p=Math.max(0,Math.min(1000,Math.round(1000*(railY-railTop)/Math.max(1,railBottom-railTop))))
        if(portrait)wheelPortrait=p;else wheelLandscape=p
        remember(portrait?"wheelPortrait":"wheelLandscape",p)
        dragRail=-1
    }
    readonly property int capsuleH:keySize*2+42
    readonly property int itemH:view===1?capsuleH:height
    readonly property int travel:Math.max(1,Screen.height-itemH-76)
    property real dragY:-1
    property bool lifted:false
    readonly property int capsuleY:Math.round(dragY>=0?dragY:anchorY)
    property real glow: lifted?1:0
    Behavior on glow {NumberAnimation{duration:root.lifted?75:145;easing.type:Easing.OutCubic}}
    NumberAnimation{
        id:settle;target:root;property:"dragY";duration:112;easing.type:Easing.OutCubic
        onFinished:root.dragY=-1
    }
    function positionPreference(key,fallback){
        const percent=control.get(key,fallback)
        const fine=control.get(key+"Fine",percent*100)
        return Math.round(fine/100)===percent?fine/100:percent
    }
    function storePosition(value){
        const fine=Math.max(0,Math.min(10000,Math.round(value*100)))
        if(portrait)portraitY=fine/100;else landscapeY=fine/100
        control.savePosition(portrait?"portrait":"landscape",fine)
    }
    function clearDrag(){
        settle.stop();dragY=-1;lifted=false
    }
    onViewChanged:if(view!==1)clearDrag()
    function follow(y,lo,hi){
        // A short elastic margin slows the last few pixels, never crossing the display edge.
        let pos=Math.min(hi,Math.max(lo,y))
        const excess=y-pos
        if(excess!==0)pos+=7*excess/(Math.abs(excess)+34)
        dragY=Math.min(Screen.height-capsuleH-4,Math.max(4,pos))
    }
    function drop(save,lo,hi){
        if(!lifted)return
        const current=dragY
        lifted=false
        if(save)storePosition((Math.min(hi,Math.max(lo,current))-36)*100/travel)
        if(Math.abs(current-anchorY)<.55){dragY=-1;return}
        settle.from=current;settle.to=anchorY;settle.start()
    }
    width: view===6?Screen.width:view===5?railWidth:view===4?Math.min(370,Screen.width-24):full?wide:view===1?keySize+6:21
    height: rolling||view===1?Screen.height:view===4?Math.min(480,Screen.height-20):view===3?447:view===2?487:108
    readonly property int inset: view===6||view===0?0:full||view===5?10:6
    readonly property int desired: Math.round(travel*pct/100)+36
    readonly property bool collision: kb && (left?board.x<width+inset:board.x+board.width>Screen.width-width-inset)
    readonly property int space: Screen.height-board.y-board.height
    readonly property int anchorY: rolling?0:Math.max(4,Math.min(Screen.height-itemH-5,
        collision && desired+itemH>space-6 && desired<Screen.height-board.y+6?
        (space>=itemH+4?space-itemH-5:board.y>itemH+8?Screen.height-board.y+5:5):desired))
    LS.Window.scope: "y700-side"
    LS.Window.layer: LS.Window.LayerOverlay
    LS.Window.anchors: LS.Window.AnchorTop | (edgeLeft?LS.Window.AnchorLeft:LS.Window.AnchorRight)
    LS.Window.exclusionZone: -1
    LS.Window.keyboardInteractivity: LS.Window.KeyboardInteractivityNone
    LS.Window.activateOnShow:false
    LS.Window.margins:control.margins(edgeLeft?inset:0,view===1?0:anchorY,edgeLeft?0:inset,0)
    function remember(k,v){control.put(k,Number(v))}
    onRollingChanged:if(!rolling)wheel.close()
    onPortraitChanged:{if(rolling)closeMenu();if(lifted)clearDrag()}
    onRecordingChanged:if(recording&&rolling)closeMenu()
    function open(v) {
        if(v===5){
            if(recording){control.note("请先结束听写");return}
            view=5;wheel.start();return
        }
        if (v<2) {
            rest=v
            remember("rest",v)
        }
        if(v===4)deckView.start()
        view=v
        message=""
        if(full) { control.refresh(); timeout.restart() }
    }
    function closeMenu(){view=rest;message=""}
    function titleFor(key){
        if(key==="rotation")return fixedAngle?"恢复自动旋转":"锁定当前方向"
        if(key==="keys")return kb?"收起键盘":"屏幕键盘"
        if(key==="mic")return recording?"结束听写":"微信语音"
        if(key==="top")return top?"隐藏顶栏":"恢复顶栏"
        return desktop?"恢复窗口":"回到桌面"
    }
    function btnKey(i) {
        const val=i===0?first:second
        return val===6||val===7?"pin"+i:actions[val]
    }
    function btnLabel(i){
        let val=i===0?first:second
        return val===6||val===7?deckView.pinned(i).name.slice(0,7):labels[val]
    }
    function selected(key){
        if(key==="wheel"||key==="shortcuts"||key.startsWith("pin"))return false
        if(key==="rotation")return fixedAngle
        return key==="keys"?kb:key==="mic"?recording:key==="top"?!top:desktop
    }
    function choose(key){
        if(key==="wheel"){open(5);return}
        if(key==="shortcuts"){open(4);return}
        if(key.startsWith("pin")){shortcuts.fire(deckView.pinned(Number(key.slice(-1))).id);return}
        if(key==="more") {open(2);return}
        if(key==="edge"){open(1);return}
        if(key==="close"){closeMenu();return}
        if(key==="settings"){open(3);return}
        if(key==="back"){open(2);return}
        if(key==="none")return
        if(key==="rotation" && rotating)return
        if(full && key!=="rotation" && key!=="mic" && !recording)closeMenu()
        control.act(key)
        if(key==="mic"&&full)timeout.restart()
    }
    function changeSlot(i) {
        const other=i===0?second:first
        const old=i===0?first:second
        const options=[0,1,2,3,4,5,8]
        if(deckView.pinned(i).id)options.push(6+i)
        let idx=(options.indexOf(old)+1)%options.length
        if(options[idx]===other)idx=(idx+1)%options.length
        const val=options[idx]
        if(i===0)first=val;else second=val
        remember(i===0?"first":"second",val)
    }
    function slide(dx,dy){
        if(Math.abs(dx)>Math.abs(dy)) {
            if((left?dx:-dx)>0) open(2)
            else if(!recording)open(0)
        } else {
            storePosition(pct+dy*100/Math.max(80,travel))
        }
    }
    Connections {
        target:control
        function onOpen(s){open(["edge","compact","panel","settings","shortcuts"].indexOf(s))}
        function onKeyboard(show,x,y,w,h){board=Qt.rect(x,y,w,h);kb=show}
        function onVoice(v){stage=v;if(recording && (view===0 || (first!==1 && second!==1 && !full)))view=1}
        function onOrientation(v,pending){root.policy=v;root.rotating=pending}
        function onHome(v){desktop=v}
        function onBar(v){top=v}
        function onProfile(index,working){mode=index;busy=working}
        function onCharge(n,ac){battery=n;charging=ac}
        function onToast(s){if(full){message=s;clearInfo.restart()}else control.note(s)}
    }
    Timer{id:clearInfo;interval:3000;onTriggered:message=""}
    Timer{id:timeout;interval:10500;onTriggered:{if(view===2&&!busy&&!recording)closeMenu();else if(view===2)restart()}}
    component Hit: MouseArea {
        id: area
        required property string action
        property bool dragging:false
        property bool longMic:false
        property real x0:0
        property real y0:0
        property bool abort:false
        property int axis:0
        property int startView:-1
        property real startTop:0
        property real lo:36
        property real hi:36
        anchors.fill:parent
        cursorShape:Qt.PointingHandCursor
        preventStealing:true
        function sample(m){
            // The button moves under the finger. Measure against a stationary surface.
            const p=mapToItem(root.contentItem,m.x,m.y)
            const dx=p.x-x0, dy=p.y-y0
            if(longMic){abort=Math.hypot(dx,dy)>52;return}
            if(startView!==1){
                if(Math.hypot(dx,dy)>14){dragging=true;hold.stop()}
                return
            }
            if(!axis){
                if(Math.abs(dy)>=7 && Math.abs(dy)>Math.abs(dx)){
                    axis=2
                    settle.stop()
                    startTop=root.capsuleY
                    lo=36;hi=36+root.travel
                    if(root.collision){
                        const upper=root.space-root.capsuleH-5
                        const lower=Screen.height-root.board.y+5
                        if(startTop<=upper+1)hi=Math.max(lo,Math.min(hi,upper))
                        else if(startTop>=lower-1)lo=Math.min(hi,Math.max(lo,lower))
                    }
                    root.lifted=true
                }else if(Math.abs(dx)>=13)axis=1
                else return
                hold.stop();dragging=true
            }
            if(axis===2){
                const d=Math.abs(dy)
                const offset=d<7?0:dy*(1-49/(d*d))
                root.follow(startTop+offset,lo,hi)
            }
        }
        onPressed: m=>{
            if(action==="wheel"||action==="shortcuts"||action.startsWith("pin"))shortcuts.touch()
            if(root.full)timeout.restart()
            const p=mapToItem(root.contentItem,m.x,m.y)
            x0=p.x;y0=p.y;startView=root.view;axis=0
            dragging=false;longMic=false;abort=false
            if(action==="mic" && !recording)hold.start()
        }
        onPositionChanged: m=>{if(pressed&&startView===root.view)sample(m)}
        onReleased: m=>{
            hold.stop()
            if(startView!==root.view)return
            sample(m)
            if(longMic){control.act(abort?"cancel":"finish");longMic=false;return}
            if(axis===2){root.drop(true,lo,hi);return}
            const p=mapToItem(root.contentItem,m.x,m.y)
            const dx=p.x-x0,dy=p.y-y0
            if(axis===1){if(Math.abs(dx)>=13)root.slide(dx,0);return}
            if(dragging)root.slide(dx,dy)
            else root.choose(action)
        }
        onCanceled:{
            hold.stop()
            if(axis===2&&root.view===1)root.drop(false,lo,hi)
            if(longMic)control.act("cancel")
            longMic=false;axis=0
        }
        Timer{id:hold;interval:320;onTriggered:{if(area.pressed&&!area.dragging){area.longMic=true;control.act("start")}}}
    }
    Rectangle {
        anchors.fill:parent;visible:root.view===0
        color:"transparent"
        Rectangle{
            anchors.centerIn:parent;width:7;height:84;radius:4
            color:edge.pressed?root.accent:"#a834485e"
            border.width:1;border.color:"#70ffffff"
        }
        Hit{id:edge;action:"edge";objectName:"edge"}
    }
    Rectangle{
        id:capsule;objectName:"capsule"
        visible:root.view===1
        x:2;y:root.capsuleY+2;width:parent.width-4;height:root.capsuleH-4
        radius:width/2
        color:"#162234"
        opacity:root.recording?1:Math.min(1,[.62,.86,1][opacityIndex]+.32*root.glow)
        border.width:1;border.color:root.recording?root.coral:"#668196b1"
        Rectangle{
            anchors.fill:parent;radius:parent.radius
            border.width:2;border.color:root.accent;opacity:root.glow;color:"#142dc7b2"
        }
        Column{
            anchors.centerIn:parent
            Item{
                width:keySize;height:32
                Glyph{anchors.centerIn:parent;symbol:root.left?"right":"left";ink:root.sub;width:18;height:18;stroke:2.3}
                Hit{action:"more";objectName:"more"}
            }
            Repeater {
                model:2
                delegate:Item {
                    required property int index
                    property string key:root.recording?(index===(root.first===1?0:1)?"mic":"cancel"):root.btnKey(index)
                    width:keySize;height:keySize
                    Rectangle {
                        anchors.fill:parent;anchors.margins:3;radius:width/2
                        color:pad.pressed&&!root.lifted?"#3b5269":key==="mic"&&recording?"#d73751":root.selected(key)?"#245454":"transparent"
                        Text {
                            anchors.centerIn:parent;color:root.ink;textFormat:Text.PlainText
                            text:key==="wheel"?"↕":key==="shortcuts"?"⌘":key.startsWith("pin")?deckView.pinned(index).icon:""
                            font.pixelSize:text.length>1?15:23
                        }
                        Glyph{
                            visible:!key.startsWith("pin")&&key!=="shortcuts"&&key!=="wheel"
                            anchors.centerIn:parent;width:Math.round(keySize*.51);height:width
                            ink:root.selected(key)&&key!=="mic"?root.accent:root.ink
                            symbol:key==="mic"&&root.recording?"stop":key==="cancel"?"close":key==="rotation"&&root.fixedAngle?"fixed":key
                        }
                    }
                    Hit{id:pad;action:parent.key;objectName:"quick"+index}
                }
            }
        }
    }
    Rectangle {
        anchors.fill:parent;anchors.margins:1
        visible:root.full&&root.view!==4;radius:26
        gradient:Gradient{GradientStop{position:0;color:"#17263a"} GradientStop{position:1;color:"#121c2c"}}
        border.width:1;border.color:"#637a90a7"
        Item {
            x:12;y:8;width:parent.width-24;height:48
            Hit{action:"none";objectName:"header"}
            Item{
                x:0;width:42;height:46;visible:root.view===3
                Glyph{anchors.centerIn:parent;width:21;height:21;symbol:"left"}
                Hit{action:"back";objectName:"back"}
            }
            Text{
                x:root.view===2?8:44;anchors.verticalCenter:parent.verticalCenter
                text:root.view===2?"快捷控制":"侧栏设置";font.family:root.ff;font.pixelSize:20;font.weight:Font.DemiBold;color:root.ink
            }
            Item{
                x:parent.width-90;width:45;height:46;visible:root.view===2
                Glyph{anchors.centerIn:parent;width:22;height:22;symbol:"settings";ink:root.sub}
                Hit{action:"settings";objectName:"settings"}
            }
            Item{
                x:parent.width-44;width:44;height:46
                Glyph{anchors.centerIn:parent;width:22;height:22;symbol:"close";ink:root.sub}
                Hit{action:"close";objectName:"close"}
            }
        }
        Column{
            visible:root.view===2;x:16;y:62;width:parent.width-32
            Grid{
                id:tiles;columns:2;spacing:9;width:parent.width
                Repeater{
                    model:root.actions.slice(0,4)
                    delegate:Rectangle{
                        required property string modelData
                        property bool lit:root.selected(modelData)
                        property bool micOn:modelData==="mic"&&recording
                        width:Math.floor((tiles.width-9)/2);height:80;radius:16
                        color:hit.pressed?"#374e68":micOn?"#5f2b40":lit?"#1c474b":root.neutral
                        border.color:lit?(micOn?"#a6566b":"#327575"):"#354358"
                        Glyph {
                            anchors.horizontalCenter:parent.horizontalCenter;y:12
                            width:27;height:27;symbol:micOn?"stop":modelData
                            ink:micOn?root.coral:lit?root.accent:root.ink
                        }
                        Text{
                            anchors.horizontalCenter:parent.horizontalCenter;y:45
                            text:root.titleFor(modelData);color:parent.micOn?root.coral:parent.lit?root.accent:root.ink
                            font.family:root.ff;font.pixelSize:15;font.weight:Font.Medium
                        }
                        Hit{id:hit;action:modelData;objectName:"tile_"+modelData}
                    }
                }
            }
            Item {
                width:parent.width;height:57
                Rectangle {
                    y:9;width:Math.floor((parent.width-9)/2);height:48;radius:15
                    color:hot.pressed?"#3b5269":root.neutral;border.color:"#354358"
                    Text{x:15;anchors.verticalCenter:parent.verticalCenter;text:"⌘";color:root.accent;font.pixelSize:22}
                    Text{x:47;anchors.verticalCenter:parent.verticalCenter;text:"快捷键";font.family:root.ff;color:root.ink;font.pixelSize:15}
                    Hit{id:hot;action:"shortcuts";objectName:"tile_shortcuts"}
                }
                Rectangle {
                    width:Math.floor((parent.width-9)/2);anchors.right:parent.right;y:9;height:48;radius:15
                    color:wheelHit.pressed?"#3b5269":root.neutral;border.color:"#354358"
                    Text{x:17;anchors.verticalCenter:parent.verticalCenter;text:"↕";color:root.accent;font.pixelSize:23}
                    Text{x:47;anchors.verticalCenter:parent.verticalCenter;text:"滚轮";font.family:root.ff;color:root.ink;font.pixelSize:15}
                    Hit{id:wheelHit;action:"wheel";objectName:"tile_wheel"}
                }
            }
            Item {
                width:parent.width;height:57
                Rectangle {
                    y:9;width:parent.width;height:48;radius:15
                    color:rotateHit.pressed?"#3b5269":root.fixedAngle?"#1c474b":root.neutral
                    border.color:root.fixedAngle?"#327575":"#354358"
                    Row {
                        anchors.left:parent.left;anchors.leftMargin:14;anchors.verticalCenter:parent.verticalCenter;spacing:10
                        Glyph {width:23;height:23;anchors.verticalCenter:parent.verticalCenter;symbol:root.fixedAngle?"fixed":"rotation";ink:root.accent}
                        Text {text:"方向锁定";anchors.verticalCenter:parent.verticalCenter
                            font.family:root.ff;font.pixelSize:15;font.weight:Font.Medium;color:root.ink}
                    }
                    Rectangle {
                        anchors.right:parent.right;anchors.rightMargin:14;anchors.verticalCenter:parent.verticalCenter
                        width:45;height:25;radius:13;color:root.fixedAngle?root.accent:"#53627a"
                        opacity:root.rotating ? .6 : 1
                        Rectangle {x:root.fixedAngle?23:3;y:3;width:19;height:19;radius:10;color:root.fixedAngle?"#112f34":"#eef3fa"}
                    }
                    Hit {id:rotateHit;action:"rotation";objectName:"tile_rotation";Accessible.name:root.titleFor("rotation");Accessible.role:Accessible.Button}
                }
            }
            Item{
                width:parent.width;height:50
                Text{anchors.verticalCenter:parent.verticalCenter;x:3;text:"能效模式";color:root.sub;font.family:root.ff;font.pixelSize:14}
                Row{
                    spacing:5;anchors.right:parent.right;anchors.rightMargin:4;anchors.verticalCenter:parent.verticalCenter
                    Glyph{width:20;height:20;symbol:charging?"bolt":"cell";ink:root.accent}
                    Text{text:battery>=0?battery+"%":"—";font.pixelSize:14;color:root.ink}
                }
            }
            Rectangle{
                width:parent.width;height:49;radius:14;color:"#0a1322"
                Row{
                    x:4;y:4
                    Repeater{
                        model:root.energy
                        delegate:Rectangle{
                            required property int index
                            required property string modelData
                            width:Math.floor((tiles.width-8)/3);height:41;radius:11
                            color:root.mode===index?root.accent:pwr.pressed?root.neutral:"transparent"
                            Text{anchors.centerIn:parent;text:modelData;color:root.mode===index?"#112f34":root.sub;font.family:root.ff;font.weight:Font.Medium;font.pixelSize:15}
                            MouseArea{id:pwr;objectName:"mode"+index;anchors.fill:parent;enabled:!busy;onClicked:{timeout.restart();control.setMode(index)}}
                        }
                    }
                }
            }
            Item{
                width:parent.width;height:40
                Text{
                    anchors.centerIn:parent;color:message!==""||recording?root.coral:root.sub;font.family:root.ff;font.pixelSize:12
                    text:message|| (recording?(stage+"  ·  点此取消"):busy?"正在切换能效…":"按住麦克风说话，松开完成")
                }
                MouseArea{anchors.fill:parent;enabled:root.recording;onClicked:control.act("cancel")}
            }
        }
        Column{
            x:16;y:60;width:parent.width-32;visible:root.view===3;spacing:6
            Repeater{
                model:["停靠位置","按钮尺寸","不透明度","上方快捷键","下方快捷键","低电量省电","插电高性能"]
                delegate:Rectangle{
                    required property int index
                    required property string modelData
                    width:parent.width;height:44;radius:12;color:opt.pressed?"#3b5164":root.neutral
                    Text{anchors.verticalCenter:parent.verticalCenter;x:14;text:modelData;color:root.ink;font.family:root.ff;font.pixelSize:14}
                    Text{
                        anchors.verticalCenter:parent.verticalCenter;anchors.right:parent.right;anchors.rightMargin:14
                        color:root.accent;font.family:root.ff;font.pixelSize:14
                        textFormat:Text.PlainText
                        text:[root.left?"左侧":"右侧",["小","中","大"][sizeIndex],["62%","86%","100%"][opacityIndex],
                              root.btnLabel(0),root.btnLabel(1),low?"≤ 20%":"关闭",plug?"开启":"关闭"][index]+"  ›"
                    }
                    MouseArea{
                        id:opt;objectName:"opt"+index;anchors.fill:parent
                        onClicked:{
                            switch(index) {
                            case 0:root.left=!root.left;remember("left",root.left);break
                            case 1:sizeIndex=(sizeIndex+1)%3;remember("size",sizeIndex);break
                            case 2:opacityIndex=(opacityIndex+1)%3;remember("opacity",opacityIndex);break
                            case 3:case 4:changeSlot(index-3);break
                            case 5:low=!low;remember("low",low);break
                            case 6:plug=!plug;remember("plug",plug);break
                            }
                        }
                    }
                }
            }
            Text{
                anchors.horizontalCenter:parent.horizontalCenter;text:"上下拖动调高度，向屏幕边缘滑动收起"
                font.family:root.ff;font.pixelSize:12;color:root.sub
            }
        }
    }
    WheelRail{id:rail;host:root;width:parent.width;height:root.view===5?root.railH:parent.height
        y:root.view===5?root.railY:0;visible:root.rolling}
    ShortcutPad{id:deckView;host:root;anchors.fill:parent;visible:root.view===4}
    Connections {
        target:shortcuts
        function onPick(i,v){
            if(v<6 && v===(i===0?root.second:root.first))v=i===0?1:0
            if(i===0)root.first=v;else root.second=v
            root.remember(i===0?"first":"second",v)
        }
        function onEdited(i){root.open(4);deckView.selectGroup(i)}
        function onStatus(t){
            if(root.view===4){root.message=t;clearInfo.restart()}
            else control.note(t)
        }
    }
}
