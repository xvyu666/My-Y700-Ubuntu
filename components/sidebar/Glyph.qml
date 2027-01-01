import QtQuick

Canvas {
    id: glyph
    required property string symbol
    property color ink: "#eaf1fc"
    property real stroke: 1.75
    onSymbolChanged: requestPaint()
    onInkChanged: requestPaint()
    onStrokeChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const c=getContext("2d")
        c.reset()
        c.clearRect(0,0,width,height)
        c.scale(width/24,height/24)
        c.strokeStyle=ink; c.fillStyle=ink
        c.lineWidth=stroke;c.lineJoin="round";c.lineCap="round"
        function lines(...p) {
            c.beginPath(); c.moveTo(p[0],p[1])
            for(let i=2;i<p.length;i+=2)c.lineTo(p[i],p[i+1])
            c.stroke()
        }
        function box(x,y,w,h,r) {
            c.beginPath(); c.roundedRect(x,y,w,h,r,r);c.stroke()
        }
        function circle(x,y,r,filled) {
            c.beginPath(); c.arc(x,y,r,0,Math.PI*2,false);if(filled)c.fill();else c.stroke()
        }
        switch(symbol) {
        case "keys":
            box(1.5,5,21,14,2.6)
            for(let i=0;i<5;i++)circle(5.2+i*3.4,9,.86,true)
            for(let i=0;i<4;i++)circle(6.9+i*3.4,12.1,.86,true)
            lines(8.5,15.4,15.5,15.4);break
        case "mic":
            box(8.7,2,6.6,12,3.3)
            c.beginPath();c.arc(12,10.6,7.05,0,Math.PI,false);c.stroke()
            lines(12,17.7,12,21.5);lines(9,21.5,15,21.5);break
        case "rotation":
            c.save();c.translate(12,12);c.rotate(-Math.PI/4)
            box(-5,-8,10,16,1.8);lines(-1.2,5.5,1.2,5.5);c.restore()
            lines(1.6,10,1.6,4,7.6,4);lines(22.4,14,22.4,20,16.4,20);break
        case "fixed":
            box(3.5,1.7,12.6,20.6,2.3);lines(8.3,19.4,10.7,19.4)
            c.fillStyle="#1c474b";c.fillRect(12,8,10,12)
            box(12.5,12,10,7.7,1.5)
            c.beginPath();c.arc(17.5,12,3.25,Math.PI,2*Math.PI);c.stroke();break
        case "desk":
            lines(2.5,10.5,12,2.5,21.5,10.5)
            lines(4.5,9.5,4.5,20,9.6,20,9.6,14,14.4,14,14.4,20,19.5,20,19.5,9.5);break
        case "top":
            box(2,4,20,16,2.7);lines(2,9,22,9);lines(5.5,6.6,9,6.6);break
        case "settings":
            lines(3,6,7,6);circle(9.5,6,2.4,false);lines(12,6,21,6)
            lines(3,17,12,17);circle(14.5,17,2.4,false);lines(17,17,21,17);break
        case "left":lines(15,5,8,12,15,19);break
        case "right":lines(9,5,16,12,9,19);break
        case "close":lines(6,6,18,18);lines(6,18,18,6);break
        case "stop":c.beginPath();c.roundedRect(5,5,14,14,3,3);c.fill();break
        case "bolt":lines(14,2,4.5,13,11,13,10,22,19.5,11,13,11,14,2);break
        case "cell":box(1,6.5,19,11,2.4);lines(22.5,10.5,22.5,13.5);c.fillRect(4,9.5,10,5);break
        case "tick":lines(4,12,10,18,20,6);break
        }
    }
}
