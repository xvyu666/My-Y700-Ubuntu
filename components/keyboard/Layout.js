// SPDX-License-Identifier: GPL-3.0-only
// Adaptation of KDE Plasma Keyboard src/layouts/zh_CN (Qt Company 2021).
.pragma library
function key(k,w,alt) {return {k:k,w:w||1,alt:alt||""}}
function row(s,alternates){
    return s.split("").map((c,i)=>key(c,1,alternates ? alternates[i] : ""))
}
function keys(a){return a.map(k=>typeof k==="string"?key(k):k)}
function make(letters,dev,page){
    const a=letters.slice(0,10),b=letters.slice(10,19),c=letters.slice(19)
    const common=[key("numbers",1.15),key("symbols",1.08),key(","),key("left",0.88),
        key("space",3.1),key("right",0.88),key("."),key("lang",1.15),key("enter",1.45)]
    if(page===1)return [
        row("1234567890"),row("@#$%&*-+()"),
        keys(["symbols","/","=",":",";","'","\"","?","!",key("back",1.25)]),
        keys([key("abc",1.4),",","left",key("space",3.3),"right",".",dev?"selectAll":"lang",key("enter",1.4)])]
    if(page===2)return [
        row("~"+String.fromCharCode(96)+"|\\^_[]{}"),row("!@#$%&*()="),
        keys(["numbers","-","+",":",";","'","\"","<",">",key("back",1.3)]),
        keys([key("abc",1.3),"?", "/",",",key("space",2.2),".","left","right",dev?"selectAll":"lang",key("enter",1.35)])]
    if(dev){
        let top=keys(["esc","tab","ctrl","alt","fn","home","end","pgup","pgdn","ins","del"])
        if(page===3)top=Array.from({length:12},(_,i)=>key("F"+(i+1))).concat([key("fn")])
        return [top,row(String.fromCharCode(96)+"1234567890-=","~!@#$%^&*()_+").concat([key("back",1.5)]),
            row(a+"[]\\","1234567890{}|"),
            [key("pad",0.4)].concat(row(b+";'","@#$%&*-+?:\""),[key("enter",1.75)]),
            [key("shift",1.55)].concat(row(c+",./","_=:;!()<>?"),[key("up")]),
            keys(["symbols","selectAll","copy","paste",key("space",3.4),"left","down","right"])]
    }
    return [row(a,"1234567890"),[key("pad",.5)].concat(row(b,"@#$%&*-+?"),[key("pad",.5)]),
        [key("shift",1.5)].concat(row(c,"_=:;!()"),[key("back",1.5)]),common]
}
function label(k,cn,shift,dev){
    let d={selectAll:"全选",ctrl:"Ctrl",alt:"Alt",fn:"Fn",esc:"Esc",tab:"Tab",home:"Home",end:"End",pgup:"PgUp",pgdn:"PgDn",ins:"Ins",del:"Del",
           shift:"⇧",back:"⌫",lang:"中/英",numbers:"123",symbols:"符号",space:cn?"微信拼音":"English",enter:dev?"Enter":"换行",
           left:"←",right:"→",up:"↑",down:"↓",copy:"复制",paste:"粘贴",abc:"ABC"}
    if(d[k])return d[k]
    if(shift&&dev && k.length===1){
        let i=(String.fromCharCode(96)+"1234567890-=[]\\;',./").indexOf(k)
        if(i>=0)return "~!@#$%^&*()_+{}|:\"<>?"[i]
    }
    if(cn && !dev && k===",")return "，"
    if(cn && !dev && k===".")return "。"
    return shift?k.toUpperCase():k
}
