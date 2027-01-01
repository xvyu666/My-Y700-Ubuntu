// SPDX-License-Identifier: GPL-3.0-only
import QtQuick
import QtQuick.Window
import QtQuick.Controls as QQ
import QtQuick.Layouts
import org.kde.layershell 1.0 as LS
import org.kde.kirigami as Kirigami
import org.kde.plasma.keyboard.lib as Plasma
import "Layout.js" as L

Window {
    id: panel
    objectName: "board"
    flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | Qt.Tool
    color: "transparent"
    title: "Y700 触屏键盘"
    property int mode: bridge.read("mode",0)
    property int page: 0
    property bool devFloat: !!bridge.read("devFloat",0)
    readonly property bool floating: mode===1 || (dev && devFloat)
    readonly property bool dev: mode===2
    readonly property bool portrait: Screen.width<Screen.height
    property bool secure:false
    property bool chinese: false
    property string pre: ""
    property var words: []
    property bool previous: false
    property bool more: false
    property bool expanded: false
    property bool autoPop: bridge.autoEnabled()
    property int mods: 0
    property bool lockCaps: false
    property double lastShift: 0
    property bool shifted: (mods&1)!==0 || lockCaps
    property string recording: ""
    property string info: ""
    readonly property string orient: (dev?"Dev":"")+(portrait?"Portrait":"")
    property int scalePct: 100
    property int paneX: 30
    property int paneY: 66
    readonly property int maxX: Math.max(0,Screen.width-boardW)
    readonly property int maxY: Math.max(0,Screen.height-boardH-34)
    readonly property int safeX: Math.max(0,Math.min(maxX,paneX))
    readonly property int safeY: Math.max(0,Math.min(maxY,paneY))
    readonly property int defaultAlpha: dev?90:floating?80:100
    property int strength: 100
    readonly property real alpha: strength/100
    property bool tuning: false
    function opacityTo(percent) {
        strength=Math.min(100,Math.max(30,Math.round(percent)))
        bridge.save("alpha"+mode,strength)
    }
    function loadAlpha(){strength=Math.max(30,Math.min(100,bridge.read("alpha"+mode,defaultAlpha)))}
    function restoreFloat(){
        scalePct=Math.min(130,Math.max(85,bridge.read("scale"+orient,100)))
        paneX=bridge.read("x"+orient,30)
        paneY=bridge.read("y"+orient,66)
    }
    Component.onCompleted:{restoreFloat();loadAlpha()}
    onPortraitChanged:Qt.callLater(restoreFloat)
    readonly property int barH: floating?48:portrait?64:54
    readonly property bool narrow: boardW<(dev && floating?990:810)
    readonly property bool dark: Qt.styleHints.colorScheme===Qt.Dark
    readonly property color canvas: dark?"#202937":"#dce4ee"
    readonly property color normal: dark?"#394554":"#fcfdff"
    readonly property color func: dark?"#4a596e":"#bdcce0"
    readonly property color accent: dark?"#3988cf":"#1969af"
    readonly property color ink: dark?"#f3f7ff":"#112d49"
    readonly property color muted: dark?"#c5d3e4":"#445d78"
    readonly property color sub: dark?"#273649":"#cbd7e6"
    readonly property real fontSize: dev?(portrait?20:23):floating?21:portrait?28:26
    width: Screen.width
    height: floating?Screen.height:boardH
    readonly property int boardW: floating?Math.min(Screen.width-14,Math.round((dev?938:698)*scalePct/100)):Screen.width
    readonly property int boardH: floating?Math.min(Screen.height-54,Math.round((dev?376:301)*scalePct/100)):Math.min(Math.round(Screen.height*.62),
        portrait?(dev?518:418):Math.round(Math.min(dev?438:334,Math.max(dev?330:260,Screen.height*(dev ? .498 : .389)))))
    LS.Window.scope: "y700-plasma-keyboard"
    LS.Window.layer: LS.Window.LayerOverlay
    LS.Window.anchors: floating ? LS.Window.AnchorBottom | LS.Window.AnchorLeft : LS.Window.AnchorBottom
    LS.Window.exclusionZone: floating ? -1 : height
    LS.Window.keyboardInteractivity: LS.Window.KeyboardInteractivityNone
    LS.Window.activateOnShow: false
    LS.Window.margins: bridge.margins(0,0)
    function cleanup(){
        tuning=false;page=0;mods=0;lockCaps=false;expanded=false;lastShift=0
    }
    function setMode(m){
        if(m===mode)return
        cleanup();mode=m;restoreFloat();loadAlpha();chinese=false;bridge.changeMode(m)
    }
    function act(k){
        if(recording!=="" || tuning)return
        switch(k){
        case "numbers":page=1;break
        case "symbols":page=2;break
        case "abc":page=0;break
        case "fn":page=page===3?0:3;break
        case "lang":if(!dev){cleanup();bridge.toggle()}return
        case "selectAll":bridge.tap("a",4);break
        case "shift":
            if(lockCaps){lockCaps=false;mods&=~1;lastShift=0;return}
            if(Date.now()-lastShift<340 && (mods&1)){lockCaps=true;mods&=~1;lastShift=0}
            else {mods^=1;lastShift=Date.now()}
            return
        case "ctrl":mods^=4;return
        case "alt":mods^=8;return
        case "copy":bridge.clipboardKey("c");break
        case "paste":bridge.clipboardKey("v");break
        default:
            let out=k
            if((mods&1) && k.length===1)out=L.label(k,false,true,dev)
            else if(lockCaps && /^[a-z]$/.test(k))out=k.toUpperCase()
            bridge.tap(out,mods)
        }
        mods=0
    }
    Connections {
        target: bridge
        function onOpened(show){
            if(!show){cleanup();words=[];pre="";info=""}
            panel.visible=show
        }
        function onSensitive(s){secure=s}
        function onChanged(im){chinese=!dev && (im==="wetypex" || im==="pinyin");mods=0;lockCaps=false}
        function onOptions(items,p,n){
            words=items;previous=p;more=n
            if(items.length===0)expanded=false
            else tuning=false
            strip.contentX=0;grid.contentY=0
        }
        function onComposing(s){pre=s}
        function onVoice(s){tuning=false;recording=s}
        function onWarning(s){info=s;toast.restart()}
    }
    Timer { id:toast;interval:2300;onTriggered:info="" }
    Item {
        id:board;objectName:"surface"
        width:panel.boardW;height:panel.boardH
        x:floating?safeX:0;y:floating?panel.height-panel.boardH-safeY:0
    Rectangle {
        anchors.fill: parent
        opacity:panel.alpha*panel.alpha
        color:panel.canvas;radius:panel.floating?17:0
        border.width:panel.floating?1:0;border.color:panel.func
    }
    component Tool: Rectangle {
        id:tool
        required property string caption
        property string iconName: ""
        property bool active:false
        property bool solid:false
        property bool important:false
        signal trigger()
        Layout.fillHeight:true
        Layout.preferredWidth: Math.max(45,tx.implicitWidth+(narrow?16:28))
        radius:10
        color:touch.pressed?func:solid?accent:active?normal:Qt.rgba(panel.canvas.r,panel.canvas.g,panel.canvas.b,1-panel.alpha)
        Row {
            spacing:5
            anchors.centerIn: parent
            Image {
                width:22;height:22;anchors.verticalCenter:parent.verticalCenter
                visible:tool.iconName!==""
                source:tool.iconName===""?"":"file:///usr/share/icons/breeze/"+(tool.iconName==="audio-input-microphone"?"devices":"actions")+"/22/"+tool.iconName+".svg"
                sourceSize.width:44;sourceSize.height:44
            }
            Text {
                id:tx;text:tool.caption;color:tool.solid?"white":tool.important||tool.active?(dark?"#a0d4ff":"#115b9e"):ink
                anchors.verticalCenter:parent.verticalCenter
                font.pixelSize:narrow?16:18;font.bold:tool.active||tool.important
            }
        }
        TapHandler {id:touch;onTapped:tool.trigger()}
    }
    RowLayout {
        id:toolbar;enabled:!tuning
        anchors.top:parent.top;anchors.topMargin:5;anchors.left:parent.left;anchors.right:parent.right
        anchors.leftMargin:8;anchors.rightMargin:8;height:barH-10;spacing:narrow?2:6
        visible:words.length===0 && recording===""
        Rectangle {
            color:sub;radius:12;Layout.fillHeight:true
            Layout.preferredWidth: narrow?170:243
            RowLayout {
                anchors.fill:parent;anchors.margins:3;spacing:0
                Repeater {
                    model:["日常","悬浮","开发"]
                    Tool {
                        required property int index
                        required property string modelData
                        objectName:"mode"+index
                        Layout.fillWidth:true;active:mode===index
                        caption:modelData
                        onTrigger:setMode(index)
                    }
                }
            }
        }
        Item {
            Layout.fillWidth:true;Layout.fillHeight:true;Layout.minimumWidth:35
            Rectangle {
                anchors.centerIn:parent;width:Math.min(86,parent.width-6);height:6;radius:3;color:muted;opacity:.55; visible:floating
            }
            Text {
                anchors.centerIn:parent;visible:!floating && dev && !narrow
                text:"Ctrl + C / V   ·   Fn  功能键";color:muted;font.pixelSize:15
            }
            MouseArea {
                id:handle
                enabled:floating;anchors.fill:parent;objectName:"drag";preventStealing:true
                property point origin
                property int baseX
                property int baseY
                property int targetX
                property int targetY
                property bool moving:false
                onPressed:(p)=>{
                    origin=mapToItem(panel.contentItem,p.x,p.y)
                    targetX=baseX=safeX;targetY=baseY=safeY
                    moving=false
                }
                function sample(p){
                    let at=mapToItem(panel.contentItem,p.x,p.y)
                    let dx=at.x-origin.x,dy=at.y-origin.y
                    if(!moving && dx*dx+dy*dy<16)return
                    moving=true
                    targetX=Math.max(0,Math.min(maxX,Math.round(baseX+dx)))
                    targetY=Math.max(0,Math.min(maxY,Math.round(baseY-dy)))
                    if(!frame.running)frame.start()
                }
                function paintPosition(){paneX=targetX;paneY=targetY}
                onPositionChanged:(p)=>{if(pressed)sample(p)}
                function finish(){
                    frame.stop()
                    if(moving){
                        paintPosition()
                        bridge.save("x"+orient,safeX);bridge.save("y"+orient,safeY)
                    }
                    moving=false
                }
                onReleased:(p)=>{sample(p);finish()}
                onCanceled:finish()
                Timer {id:frame;interval:12;repeat:false;onTriggered:handle.paintPosition()}
            }
        }
        Tool {
            visible:dev;objectName:"devFloat";caption:devFloat?"停靠":"悬浮";active:devFloat
            onTrigger:{
                devFloat=!devFloat;bridge.save("devFloat",devFloat?1:0)
                mods=0;restoreFloat()
            }
        }
        Tool {visible:floating;caption:"−";objectName:"shrink";onTrigger:{scalePct=Math.max(85,scalePct-5);bridge.save("scale"+orient,scalePct)}}
        Tool {visible:floating;caption:"+";objectName:"grow";onTrigger:{scalePct=Math.min(130,scalePct+5);bridge.save("scale"+orient,scalePct)}}
        Tool {caption:narrow?"◐":"◐  "+strength+"%";objectName:"opacity";active:tuning;onTrigger:tuning=true}
        Tool {caption:autoPop?"点按":"手动";active:autoPop;objectName:"autopop";onTrigger:{autoPop=!autoPop;bridge.automatic(autoPop)}}
        Tool {visible:!secure;caption:"语音";objectName:"voice";iconName:"audio-input-microphone";active:true;important:true;Layout.preferredWidth:narrow?83:106;onTrigger:bridge.mic()}
        Tool {caption:narrow?"":"收起";iconName:"input-keyboard-virtual-hide";objectName:"hide";Layout.preferredWidth:narrow?49:92;onTrigger:bridge.closePanel()}
    }
    RowLayout {
        visible:recording!=="";anchors.left:parent.left;anchors.right:parent.right;anchors.top:parent.top
        anchors.margins:6;height:barH-12
        Tool {caption:"取消";objectName:"cancel";onTrigger:bridge.stopVoice(true)}
        Text {Layout.fillWidth:true;horizontalAlignment:Text.AlignHCenter;text:"●   微信语音   "+recording;color:dark?"#ff9c99":"#af2736";font.pixelSize:19}
        Tool {caption:"完成";objectName:"finish";solid:true;onTrigger:bridge.stopVoice(false)}
    }
    component Candidate: Rectangle {
        id: cand
        required property string modelData
        required property int index
        objectName:"cand"+index
        width: modelData.length? Math.max(62,Math.min(panel.boardW*.68,word.implicitWidth+32)):0
        height:barH-10;radius:10
        color: press.pressed?func:index===0?normal:"transparent"
        Text {
            id:word; text:cand.modelData; anchors.centerIn:parent; width:parent.width-12
            horizontalAlignment:Text.AlignHCenter;elide:Text.ElideRight
            color:cand.index===0?(dark?"#92ceff":"#075fae"):ink
            font.pixelSize:panel.floating?21:24;font.bold:cand.index===0
        }
        TapHandler {id:press;onTapped:bridge.select(cand.index)}
    }
    RowLayout {
        visible:words.length>0 && recording===""
        anchors.left:parent.left;anchors.right:parent.right;anchors.top:parent.top
        anchors.margins:5;height:barH-10;spacing:4
        Tool {visible:previous;caption:"‹";onTrigger:bridge.page(false)}
        ListView {
            id:strip;orientation:ListView.Horizontal;clip:true;Layout.fillHeight:true;Layout.fillWidth:true
            model:words;spacing:2;delegate:Candidate {}
            boundsBehavior:Flickable.StopAtBounds
        }
        Tool {visible:more;caption:"›";onTrigger:bridge.page(true)}
        Tool {caption:expanded?"返回":"展开";active:true;objectName:"expand";onTrigger:expanded=!expanded}
        Tool {caption:"";iconName:"input-keyboard-virtual-hide";onTrigger:bridge.closePanel()}
    }
    GridView {
        id:grid;anchors.fill:parent;anchors.margins:6;anchors.topMargin:barH;clip:true
        visible:expanded;model:expanded?words:[];cellWidth:width/Math.max(3,Math.floor(width/158));cellHeight:barH
        delegate:Candidate {objectName:"grid"+index;width:grid.cellWidth-4}
    }
    Column {
        id:area
        anchors.fill:parent;anchors.topMargin:barH;anchors.bottomMargin:floating?8:5
        anchors.leftMargin:5;anchors.rightMargin:5
        visible:!expanded;enabled:recording==="" && !tuning
        property var rows:L.make(plasmaLetters,dev,page)
        Repeater {
            model:area.rows
            Row {
                id:r
                required property var modelData
                property real units:modelData.reduce((s,k)=>s+k.w,0)
                width:area.width;height:area.height/area.rows.length
                Repeater {
                    model:r.modelData
                    BreezeKeyPanel {
                        id:key
                        required property var modelData
                        property string code:modelData.k
                        property string alt:modelData.alt
                        property string label:secure && code==="lang"?"ABC":L.label(code,chinese&&!secure,(mods&1)!==0 || (lockCaps && /^[a-z]$/.test(code)),dev)
                        property bool mark:code==="lang"||code==="enter"||(code==="shift" && shifted)||(code==="ctrl" && (mods&4))||(code==="alt" && (mods&8))||(code==="fn" && page===3)
                        property bool functionKey:code.length>1 && code!=="space"
                        property bool consumed:false
                        property bool isSpace:code==="space"
                        property real lastX:0
                        property bool repeating:["back","left","right","up","down","del"].includes(code)
                        objectName:"key_"+code;opacity:code==="pad"?0:1;enabled:code!=="pad"
                        width:r.width*modelData.w/r.units;height:r.height
                        backgroundOpacity:panel.alpha/(1+panel.alpha-panel.alpha*panel.alpha)
                        padding:floating||dev?2.4:3
                        radius:Math.min(11,height*.16)
                        color:pressKey.pressed?(dark?"#5982af":"#91bdeb"):mark?accent:functionKey?func:normal
                        Text {
                            anchors.centerIn:parent
                            color:key.mark?"white":key.isSpace?muted:ink
                            text:key.label
                            style:panel.strength<70?Text.Outline:Text.Normal;styleColor:key.mark?"#113c5a":normal
                            font.family:Plasma.BreezeConstants.fontFamily
                            font.bold:key.mark
                            font.pixelSize:Math.min(key.height*.53,key.functionKey||key.isSpace?(narrow?16:19):fontSize)
                            width:parent.width-4;horizontalAlignment:Text.AlignHCenter
                            fontSizeMode:Text.HorizontalFit;minimumPixelSize:11
                        }
                        Text {
                            anchors.top:parent.top;anchors.right:parent.right;anchors.topMargin:1;anchors.rightMargin:6
                            style:panel.strength<70?Text.Outline:Text.Normal;styleColor:normal
                            text:key.alt;visible:!dev || key.code.length===1 && !/[a-z]/.test(key.code)
                            font.pixelSize:floating?11:13;color:muted
                        }
                        Rectangle {
                            visible:key.code==="shift" && lockCaps
                            width:7;height:7;radius:4;color:"white";anchors.right:parent.right;anchors.top:parent.top;anchors.margins:7
                        }
                        TapHandler {
                            id:pressKey
                            gesturePolicy:TapHandler.ReleaseWithinBounds
                            onPressedChanged:{
                                if(pressed){
                                    key.consumed=false;key.lastX=point.position.x
                                    if(key.repeating){key.consumed=true;act(key.code);repeatTimer.interval=410;repeatTimer.start()}
                                }else repeatTimer.stop()
                            }
                            onPointChanged:{
                                if(pressed && key.isSpace){
                                    let dx=point.position.x-key.lastX
                                    let step=floating?14:18
                                    if(Math.abs(dx)>=step){
                                        let n=Math.min(6,Math.floor(Math.abs(dx)/step))
                                        for(let i=0;i<n;i++)bridge.tap(dx>0?"right":"left",0)
                                        key.lastX+=Math.sign(dx)*n*step;key.consumed=true
                                    }
                                }
                            }
                            longPressThreshold:.39
                            onLongPressed:{if(key.alt && !key.consumed){key.consumed=true;act(key.alt)}}
                            onTapped:{if(!key.consumed)act(key.code)}
                        }
                        Timer {
                            id:repeatTimer;repeat:true
                            onTriggered:{
                                if(!pressKey.pressed||!panel.visible||!area.enabled){stop();return}
                                act(key.code);interval=key.code==="back"?69:85
                            }
                        }
                    }
                }
            }
        }
    }
    Rectangle {
        anchors.fill:parent;visible:tuning;color:"#440c1725";radius:panel.floating?17:0
        MouseArea {anchors.fill:parent;onClicked:tuning=false}
        Rectangle {
            anchors.centerIn:parent;width:Math.min(470,parent.width-24);height:204;radius:17
            color:normal;border.width:1;border.color:func
            MouseArea {anchors.fill:parent}
            ColumnLayout {
                anchors.fill:parent;anchors.margins:16;spacing:5
                RowLayout {
                    Layout.fillWidth:true;Layout.preferredHeight:38
                    Text {text:["日常","悬浮","开发"][mode]+" · 不透明度";font.bold:true;font.pixelSize:19;color:ink}
                    Text {text:strength+"%";font.pixelSize:21;color:ink;Layout.fillWidth:true;horizontalAlignment:Text.AlignRight}
                }
                QQ.Slider {
                    id:slider;objectName:"opacitySlider";Layout.fillWidth:true;Layout.preferredHeight:42
                    from:30;to:100;stepSize:1;value:strength
                    onMoved:opacityTo(value)
                }
                RowLayout {
                    Layout.fillWidth:true;Layout.preferredHeight:39
                    Repeater {
                        model:[40,60,80,100]
                        Tool {required property int modelData;caption:modelData+"%";objectName:"preset"+modelData
                            Layout.fillWidth:true;solid:strength===modelData;onTrigger:opacityTo(modelData)}
                    }
                }
                RowLayout {
                    Layout.fillWidth:true;Layout.preferredHeight:38
                    Tool {caption:"恢复默认";objectName:"resetOpacity";onTrigger:opacityTo(defaultAlpha)}
                    Item {Layout.fillWidth:true}
                    Tool {caption:"完成";objectName:"doneOpacity";solid:true;onTrigger:tuning=false}
                }
            }
        }
    }
    Rectangle {
        visible:info!=="";color:accent;radius:10;width:Math.min(parent.width-16,msg.implicitWidth+32);height:barH-8
        anchors.horizontalCenter:parent.horizontalCenter;y:4
        Text {id:msg;text:info;color:"white";font.pixelSize:18;anchors.centerIn:parent}
    }
    }
}
