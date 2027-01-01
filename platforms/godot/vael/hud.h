#pragma once
// Native RGB565 overlay. Text and labels use the same Latin-1 glyph atlas.
constexpr uint16_t rgb(int color) {
    int v=(color>>8&0xf800)|(color>>5&0x7e0)|(color>>3&31);
    return uint16_t((v<<8)|(v>>8));
}
struct Canvas {
    CelerScreen& frame;
    static constexpr auto ink=rgb(0x102328),paper=rgb(0xfff3d1),golden=rgb(0xffce75),
        panel=rgb(0x203b40),muted=rgb(0xa1bcb7),accent=rgb(0x166459),red=rgb(0xde6552);
    void box(int x,int y,int w,int h,uint16_t color) {
        gdBox(frame,max(0,x),max(0,y),min(1024,x+w),min(600,y+h),color);
    }
    int label(int x,int y,const char* p,uint16_t color=paper,int scale=1,int end=1024) {
        while(*p && x+10*scale<=end) {
            auto& ch=font[uint8_t(*p++)];
            for(int r=0;r<18;++r) for(unsigned bits=ch.row[r];bits;bits&=bits-1) {
                int u=x+__builtin_ctz(bits)*scale;
                for(int j=0;j<scale;++j) {
                    auto* dst=frame.px+(y+r*scale+j)*frame.stride+u;
                    for(int i=0;i<scale;++i) dst[i]=color;
                }
            }
            x+=10*scale;
        }
        return x;
    }
    void center(int x,int y,const char* p,uint16_t color=paper,int scale=1) {
        int len=0;while(p[len])++len;
        label(max(0,x-5*len*scale),y,p,color,scale);
    }
    int number(int x,int y,int n,uint16_t color=golden) {
        char tmp[13];char* p=tmp+12; *p=0;
        n=max(n,0);
        do {*--p=char('0'+n%10);n/=10;}while(n);
        return label(x,y,p,color);
    }
    void wrap(int x,int y,const char* p) {
        while(*p && y<435) {
            char line[75];int i=0,last=0;
            while(p[i] && p[i]!='\n' && i<74) {if(p[i]==' ')last=i; ++i;}
            if(i==74 && last) i=last;
            for(int k=0;k<i;++k) line[k]=p[k];
            line[i]=0;label(x,y,line);
            p+=i;while(*p==' ' || *p=='\n')++p;
            y+=24;
        }
    }
    void draw() {
        auto& p=g.save;
        if(g.page==Title || g.page==Death) {
            box(224,109,576,390,ink); box(244,126,536,2,golden);
            center(512,160,"O  S I L \xCA N C I O   D E",golden);
            center(512,187,"V A E L",paper,5);
            if(g.page==Title) {
                box(300,320,424,70,accent); center(512,338,"Nova partida",paper,2);
                box(300,406,424,70,panel);center(512,424,"Continuar",g.slot?paper:muted,2);
            } else {
                center(512,330,"Voc\xEA caiu em combate",red,2);
                center(512,420,g.slot?"Toque para carregar":"Toque para reiniciar");
            }
            return;
        }
        if(g.page==Message) {
            box(96,98,832,420,ink);box(96,98,832,4,golden);
            label(135,127,words+g.caption,golden,2,900);
            wrap(137,190,words+g.message);
            center(512,470,"Toque para voltar",muted);
            return;
        }
        for(int i=0;i<6;++i) {
            box(171*i,0,170,50,g.page==int(Bag)+i && i<4?accent:ink);
            center(171*i+85,16,i==0?"Mochila":i==1?"Di\xE1rio":i==2?"Oficina":i==3?"Mapa":i==4?"Salvar":"Voltar");
        }
        if(g.page==Play) {
            box(0,50,278,41,panel);box(17,66,128,10,ink);
            box(17,66,128*p.hp/maxHp,10,red);
            number(156,63,p.hp,paper);
            number(label(206,63,"Nv ",muted),63,p.level);
            box(812,50,212,41,panel);
            number(label(826,63,"Ouro ",muted),63,p.cash);
            number(label(number(934,63,p.seconds/3600%24),63,"h"),63,p.seconds/60%60);
            if(g.nearby>=0 || g.hit || g.alert) {
                box(319,445,386,40,ink);
                if(g.alert || g.hit) center(512,456,g.alert?"Indispon\xEDvel":"Feito",golden);
                else label(337,456,words+objects[g.nearby].name,golden,1,691);
            }
            for(auto& a:g.mobs) if(a.slot && a.hp && dist(a.x,a.z,p.x,p.z)<100) {
                auto& e=types[objects[a.slot-1].data];
                box(367,63,290,36,ink);
                label(380,70,words+e.title,a.wind?red:paper,1,610);
                if(a.wind) label(622,70,"!",golden);
                box(367,95,290*a.hp/max(e.hp,1),4,red);
                break;
            }
            for(int i=0;i<6;++i) {
                int x=300+121*i;
                box(x,506,119,81,i==1?accent:ink);
                center(x+59,537,i==0?"Interagir":i==1?"Atacar":i==2?"Usar":i==3?"Rolar":i==4?"Saltar":"Pesado");
            }
            box(58,514,172,38,ink);center(144,524,"Arraste");
            if(g.dx || g.dz) box(134+clamp(g.dx,-90,90),488+clamp(g.dz,-76,76),18,18,golden);
            return;
        }
        box(38,72,948,500,ink);
        number(label(number(75,91,g.first/6+1),91," / "),91,(listSize()+5)/6);
        center(512,91,g.page==Craft?"Toque para fabricar":g.page==Map?"Viagem r\xE1pida":
               g.page==Journal?"Miss\xF5""es":"Toque para selecionar",golden);
        for(int j=0;j<6 && j+g.first<listSize();++j) {
            int i=j+g.first,y=125+60*j;
            box(63,y,898,56,panel);
            if(g.page==Bag) {
                int id=bagIndex(i);
                label(86,y+10,words+items[id].label,id==g.chosen?golden:paper,2,811);number(862,y+16,amount(id));
            } else if(g.page==Craft) {
                auto& r=recipes[i]; label(86,y+6,words+r.label,possible(r)?golden:muted,1,700);
                label(780,y+6,words+r.station,muted,1,955);
                int x=86;
                for(int k=0;k<r.n && x<720;++k) {
                    auto& c=costs[r.first+k];if(c.item<0)continue;
                    x=number(x,y+30,c.count,amount(c.item)<c.count?red:paper);
                    x=label(x+8,y+30,words+items[c.item].label,muted,1,945)+17;
                }
            } else if(g.page==Journal) {
                auto& q=quests[i];label(86,y+17,words+q.title,paper,1,720);
                if(p.stage[i]==1) number(label(number(828,y+17,count(i)),y+17," / "),y+17,q.count);
                else label(820,y+17,p.stage[i]?"Conclu\xED""da":"Pendente",muted);
            } else label(86,y+16,words+marks[i].name);
        }
        center(188,522,"< Anterior");center(512,522,g.alert?"Indispon\xEDvel":g.hit?"Feito":"Voltar",golden);
        center(836,522,"Seguinte >");
    }
};
static void paint(CelerScreen& screen) {Canvas{screen}.draw();}
