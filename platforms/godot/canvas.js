// Mesmas operacoes de canvas.gd no canvas nativo do CelerOS.
function c3dCanvas(S,commands,fast) {
    for (var i=0;i<commands.length;i++) {
        var op=commands[i], x=op[1], y=op[2];
        switch(op[0]) {
        case 0:
            if (op[5]) S.fillRoundRect(x,y,op[3],op[4],op[5],op[6]);
            else S.fillRect(x,y,op[3],op[4],op[6]);
            break;
        case 6: S.drawCircle(x,y,op[3],op[4]); break;
        case 1:
            if (fast && S.fillCircle) S.fillCircle(x,y,op[3],op[4]);
            else S.fillSmoothCircle(x,y,op[3],op[4]);
            break;
        case 2: S.drawWideLine(x,y,op[3],op[4],op[5],op[6]); break;
        case 5: S.fillTriangle(x,y,op[3],op[4],op[5],op[6],op[7]); break;
        case 3: case 4:
            S.setTextDatum(op[0]===3?5:4); S.setTextSize(op[4]); S.setTextColor(op[5]);
            S.drawString(op[3],x,y,2);
            break;
        }
    }
}
