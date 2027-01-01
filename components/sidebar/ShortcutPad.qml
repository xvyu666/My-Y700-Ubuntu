// SPDX-License-Identifier: GPL-3.0-only
import QtQuick
Rectangle {
    id: deck
    required property var host
    property var catalog: ({groups:[],pins:[]})
    property int selected: 0
    property bool editing:false
    property var rows: catalog.groups[selected]?.items||[]
    property int held:-1
    property int over:-1
    radius:24;color:"#142135";border.color:"#637a90a7"
    function pinned(slot){
        const id=catalog.pins[slot]
        if(id) for(let g of catalog.groups)for(let r of g.items)if(r.id===id)return r
        return {icon:"⌘",name:"快捷键",id:""}
    }
    function selectGroup(n){
        selected=n
        list.contentY=0
        Qt.callLater(()=>tabs.positionViewAtIndex(selected,ListView.Contain))
    }
    function start(){editing=false;selectGroup(shortcuts.current())}
    Component.onCompleted:Qt.callLater(()=>shortcuts.current())
    Connections{target:shortcuts;function onChanged(c){deck.catalog=c}}
    function launch(id){
        host.closeMenu()
        shortcuts.edit(selected,id)
    }
    component Label:Text{
        textFormat:Text.PlainText;color:deck.host.ink;font.family:deck.host.ff;font.pixelSize:15
        anchors.verticalCenter:parent.verticalCenter
    }
    component Button:Rectangle{
        id:button
        property string title
        property string obj
        property bool lit:false
        signal hit()
        height:44;radius:13;width:46
        color:tap.pressed?"#425672":lit?deck.host.accent:deck.host.neutral
        Label{anchors.horizontalCenter:parent.horizontalCenter;text:button.title;color:button.lit?"#102836":deck.host.ink}
        MouseArea{id:tap;anchors.fill:parent;objectName:button.obj;onPressed:shortcuts.touch();onClicked:button.hit()}
    }
    Item{
        x:14;y:13;width:parent.width-28;height:44
        Button{title:"‹";obj:"deck_back";onHit:deck.host.open(2)}
        Label{x:58;text:"快捷键";font.pixelSize:20;font.weight:Font.DemiBold}
        Button{x:parent.width-122;width:68;title:deck.editing?"完成":"编辑";lit:deck.editing;obj:"deck_edit";onHit:deck.editing=!deck.editing}
        Button{x:parent.width-46;title:"✕";obj:"deck_close";onHit:deck.host.closeMenu()}
    }
    ListView{
        id:tabs;x:14;y:67;width:parent.width-28;height:43;clip:true
        orientation:ListView.Horizontal;spacing:5;boundsBehavior:Flickable.StopAtBounds
        model:deck.catalog.groups
        delegate:Button{
            required property int index
            required property var modelData
            width:Math.max(49,modelData.name.length*15+17);title:modelData.name;lit:deck.selected===index
            obj:"group"+index;onHit:deck.selectGroup(index)
        }
    }
    Flickable{
        id:list;x:14;y:120;width:parent.width-28;height:parent.height-196
        contentWidth:width;contentHeight:tiles.height;clip:true;boundsBehavior:Flickable.StopAtBounds
        Grid{
            id:tiles;columns:3;spacing:7;width:list.width
            Repeater{
                model:deck.rows
                delegate:Rectangle{
                    id:card
                    required property var modelData
                    required property int index
                    width:Math.floor((tiles.width-14)/3);height:Math.max(76,Math.floor((list.height-14)/3));radius:15
                    color:cardTap.pressed?"#3a5570":deck.over===index?"#176062":deck.host.neutral
                    border.color:deck.over===index||deck.editing?deck.host.accent:"#37465d"
                    Column{
                        anchors.centerIn:parent;spacing:1;width:parent.width-8
                        Text{
                            width:parent.width;horizontalAlignment:Text.AlignHCenter;textFormat:Text.PlainText
                            color:deck.host.accent;font.pixelSize:20;text:card.modelData.icon
                        }
                        Text{
                            width:parent.width;horizontalAlignment:Text.AlignHCenter;textFormat:Text.PlainText
                            text:card.modelData.name;font.pixelSize:15;font.weight:Font.Medium;color:deck.host.ink
                            elide:Text.ElideRight;font.family:deck.host.ff
                        }
                        Text{
                            width:parent.width;horizontalAlignment:Text.AlignHCenter;textFormat:Text.PlainText
                            text:card.modelData.steps[0].startsWith("@")?"KDE":card.modelData.label
                            color:deck.host.sub;font.pixelSize:12;fontSizeMode:Text.Fit;minimumPixelSize:10;elide:Text.ElideRight
                        }
                    }
                    MouseArea{
                        id:cardTap;anchors.fill:parent;objectName:"card"+card.index
                        preventStealing:deck.held===card.index
                        onPressed:shortcuts.touch()
                        pressAndHoldInterval:460
                        onPressAndHold:{deck.held=card.index;deck.over=card.index}
                        onPositionChanged:m=>{
                            if(deck.held!==card.index)return
                            let pt=mapToItem(tiles,m.x,m.y)
                            let k=Math.floor(pt.y/(card.height+7))*3+Math.floor(pt.x/(card.width+7))
                            deck.over=pt.x>=0&&pt.x<tiles.width&&k>=0&&k<deck.rows.length?k:-1
                        }
                        onCanceled:{deck.held=-1;deck.over=-1}
                        onReleased:m=>{
                            if(deck.held!==-1){
                                const k=deck.over;deck.held=-1;deck.over=-1
                                if(k>=0)shortcuts.move(deck.selected,card.index,k)
                            }else if(contains(Qt.point(m.x,m.y))){
                                if(deck.editing)deck.launch(card.modelData.id)
                                else shortcuts.fire(card.modelData.id)
                            }
                        }
                    }
                }
            }
        }
    }
    Item{
        x:14;y:parent.height-61;height:46;width:parent.width-28
        Label{
            x:3;width:parent.width-106;color:deck.host.message?deck.host.coral:deck.host.sub
            wrapMode:Text.Wrap;font.pixelSize:13
            text:deck.host.message||(deck.held>=0?"拖到另一格，松手完成排序":deck.editing?"点按修改、固定或删除":deck.rows.length?"点按执行 · 长按拖动排序":"点添加，创建第一个快捷键")
        }
        Button{width:96;x:parent.width-96;lit:true;title:"＋ 添加";obj:"deck_add";onHit:deck.launch("")}
    }
}
