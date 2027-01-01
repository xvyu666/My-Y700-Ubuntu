#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-only
import os,sys,shutil
from pathlib import Path
os.environ.pop("QT_WAYLAND_SHELL_INTEGRATION",None)
os.environ.update(QT_IM_MODULE="fcitx")
from PyQt6.QtWidgets import *
from PyQt6.QtCore import Qt,QTimer
import deckmodel as m
STYLE="""
QWidget {background:#142135;color:#ecf2fc;font:16px "Noto Sans CJK SC"}
QPushButton,QLineEdit,QComboBox {background:#263950;border:1px solid #374f6a;border-radius:10px;padding:4px 11px;min-height:36px}
QPushButton:pressed,QPushButton:checked,QPushButton#go{background:#7fe2d0;color:#102837;border-color:#7fe2d0}
QPushButton:disabled{color:#7086a1}
QPushButton#danger{color:#ffacb1}
QLabel#title{font-size:23px;font-weight:600}
QLabel#hint{font-size:14px;color:#afc2db}
QLabel#preview{background:#0b1727;color:#82e9d3;font-size:20px;padding:10px;border-radius:12px}
QAbstractItemView{background:#263950;selection-background-color:#286b78}
QAbstractItemView::item{min-height:40px}
QCheckBox::indicator{width:24px;height:24px}
QScrollArea{border:none}
"""
def button(txt,fn=None,style=''):
    b=QPushButton(txt);b.setAutoDefault(False);b.setObjectName(style)
    if fn:b.clicked.connect(lambda *_:fn())
    return b
def bar(layout,*items):
    h=QHBoxLayout();h.setSpacing(8);layout.addLayout(h)
    for item in items:
        if isinstance(item,int):h.addStretch(item)
        else:h.addWidget(item)
    return h
def label(s,style=''):
    l=QLabel(s);l.setObjectName(style);l.setTextFormat(Qt.TextFormat.PlainText);return l
def scroll(parent):
    a=QScrollArea();a.setWidgetResizable(True);a.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    QScroller.grabGesture(a.viewport(),QScroller.ScrollerGestureType.TouchGesture)
    body=QWidget();a.setWidget(body);parent.addWidget(a,1);return body
class Editor(QWidget):
    def __init__(self,index,key):
        super().__init__();self.setWindowTitle("Y700 · 快捷键")
        self.d=m.read();self.token=key;self.old=m.item(self.d,key)
        self.index=max(0,min(index,len(self.d['groups'])-1))
        self.outcome=None
        self.setMinimumSize(580,295)
        geo=QApplication.primaryScreen().availableGeometry()
        self.resize(min(826,geo.width()-25),min(646,geo.height()-36))
        layout=QVBoxLayout(self);layout.setSpacing(10);layout.setContentsMargins(20,14,20,16)
        self.new=not self.old
        bar(layout,label("新建快捷键" if self.new else "编辑快捷键","title"),1,
            button("分组",self.groupMenu),button("导入 / 导出",self.transfer))
        box=QVBoxLayout(scroll(layout));box.setContentsMargins(2,4,8,4);box.setSpacing(11)
        self.name=QLineEdit();self.name.setMaxLength(12);self.name.setPlaceholderText("名称，例如 命令面板")
        self.icon=QLineEdit("⌘");self.icon.setMaxLength(3);self.icon.setFixedWidth(76);self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.group=QComboBox();self.groups(self.index)
        bar(box,label('图标'),self.icon,self.name,label('分组'),self.group).setStretch(2,2)
        self.kind=QComboBox();self.kind.addItems(['按键 / 组合键','KDE 系统操作'])
        self.pin=QComboBox();self.pin.addItems(['不固定','胶囊上方','胶囊下方'])
        bar(box,self.kind,1,label('常驻位置'),self.pin)
        self.combo=QWidget();grid=QVBoxLayout(self.combo);grid.setContentsMargins(0,0,0,0)
        self.mods={}
        for mod in m.MOD:
            b=button(mod,self.preview);b.setCheckable(True);self.mods[mod]=b
        self.key=button('A   ▾',self.pick);self.key.setMinimumWidth(105)
        self.primary='A'
        bar(grid,*self.mods.values(),label('＋'),self.key)
        self.seq=[]
        self.undo=button("撤回上一步",self.back)
        bar(grid,button('＋ 下一组组合键',self.append),self.undo,1,label('按顺序发送，最多 6 组','hint'))
        box.addWidget(self.combo)
        self.system=QComboBox()
        for k,v in m.SYSTEM.items():self.system.addItem(v,k)
        box.addWidget(self.system)
        self.summary=label('','preview');self.summary.setWordWrap(True);box.addWidget(self.summary)
        self.help=label('单键可直接选主键。Super 是否生效取决于应用，窗口操作建议选 KDE 系统操作。','hint')
        self.help.setWordWrap(True);box.addWidget(self.help)
        self.smart=QCheckBox('终端中将 Ctrl+C / V 作为复制和粘贴')
        self.smart.setChecked(False);box.addWidget(self.smart)
        self.auto=QCheckBox('根据当前应用自动切换分组');self.auto.setChecked(self.d['auto']);box.addWidget(self.auto)
        box.addStretch()
        self.remove=button("删除",self.delete,"danger");self.remove.setVisible(not self.new)
        bar(layout,self.remove,1,button("取消",self.close),button("保存并返回",self.save,"go"))
        self.kind.currentIndexChanged.connect(self.preview);self.system.currentIndexChanged.connect(self.preview)
        if self.old:
            self.name.setText(self.old['name']);self.icon.setText(self.old['icon'])
            self.smart.setChecked(self.old['smart'])
            if key in self.d['pins']:self.pin.setCurrentIndex(self.d['pins'].index(key)+1)
            steps=self.old['steps']
            if steps[0].startswith('@'):
                self.system.setCurrentIndex(self.system.findData(steps[0][1:]));self.kind.setCurrentIndex(1)
            else:
                self.seq=list(steps[:-1]);self.setChord(steps[-1])
        self.preview();self.key.setFocus()
    def groups(self,i):
        self.group.clear();self.group.addItems([g['name'] for g in self.d['groups']]);self.group.setCurrentIndex(i)
    def setChord(self,chord):
        pieces=chord.split('+')
        for key,b in self.mods.items():b.setChecked(key in pieces[:-1])
        self.primary=pieces[-1];self.key.setText(self.primary+'   ▾');self.preview()
    def chord(self):
        return '+'.join([k for k,b in self.mods.items() if b.isChecked()]+[self.primary])
    def preview(self,*args):
        system=bool(self.kind.currentIndex())
        self.system.setVisible(system);self.combo.setVisible(not system)
        self.smart.setVisible(not system)
        self.undo.setEnabled(bool(self.seq))
        self.steps=['@'+self.system.currentData()] if system else self.seq+[self.chord()]
        self.summary.setText(m.caption(self.steps))
    def append(self):
        if len(self.seq)>=5:return
        self.seq.append(self.chord());self.setChord('A')
    def back(self):
        if self.seq:self.setChord(self.seq.pop())
    def pick(self):
        dlg=QDialog(self);dlg.setWindowTitle('选择主按键')
        dlg.resize(min(784,self.width()),min(600,self.height()+20))
        v=QVBoxLayout(dlg);bar(v,label('选择主按键','title'),1,button('返回',dlg.reject))
        grid=QGridLayout(scroll(v));grid.setSpacing(6)
        def select(k):
            self.primary=k;self.key.setText(k+'   ▾');self.preview();dlg.accept()
        keys=list('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')+list(m.KEYS)[-27:]+[k for k in m.KEYS if len(k)==1 and not k.isalnum()]
        keys=list(dict.fromkeys(keys+list(m.KEYS)))
        for i,k in enumerate(keys):
            b=button(k,lambda k=k:select(k));b.setStyleSheet("padding:2px");b.setMinimumHeight(44)
            grid.addWidget(b,i//8,i%8)
        dlg.exec()
    def groupMenu(self):
        d=QDialog(self);d.setWindowTitle('管理分组')
        v=QVBoxLayout(d);i=self.group.currentIndex();groups=self.d['groups']
        t=QLineEdit(groups[i]['name']);t.setMaxLength(10);t.selectAll()
        v.addWidget(label('分组更改会随快捷键一起保存。','hint'));v.addWidget(t)
        def rename(new):
            s=t.text().strip()
            if not s or s in [g['name'] for g in groups] or (new and len(groups)>=20):
                return self.fail("名称为空、重复或分组已满")
            if new:groups.append(dict(id=m.uid(),name=s,items=[]))
            else:groups[i]['name']=s
            self.groups(len(groups)-1 if new else i);d.accept()
        def drop():
            if i<6 or groups[i]['items']:return self.fail("只能删除空的自建分组")
            groups.pop(i);self.groups(0);d.accept()
        bar(v,button("新建",lambda:rename(True)),button("重命名",lambda:rename(False)),button("删除空组",drop,"danger"))
        d.exec()
    def transfer(self):
        d=QDialog(self);d.setWindowTitle('配置文件')
        v=QVBoxLayout(d)
        v.addWidget(label('导入前会备份当前配置。导出包含已保存的按钮。','hint'))
        def process(imp):
            try:
                fn=QFileDialog.getOpenFileName if imp else QFileDialog.getSaveFileName
                s,_=fn(self,'导入配置' if imp else '导出配置',str(Path.home()/'Y700-shortcuts.json'),'JSON (*.json)')
                if not s:return
                if imp:
                    new=m.read(Path(s))
                    if not self.confirm("导入将替换现有快捷键，继续吗？"):return
                    shutil.copyfile(m.PATH,m.PATH.with_suffix('.before-import.json'))
                    m.write(new);d.accept();self.finish(0,2)
                else:m.write(m.read(),Path(s));d.accept()
            except Exception:self.fail("文件格式无效或无法读写")
        bar(v,button("导出",lambda:process(False)),button("导入",lambda:process(True)))
        d.exec()
    def confirm(self,s):
        return QMessageBox.question(self,'确认',s)==QMessageBox.StandardButton.Yes
    def fail(self,s):QMessageBox.warning(self,'快捷键',s)
    def finish(self,i,p):
        self.outcome=(i,p);print(i,p,flush=True);self.close()
    def delete(self):
        if self.confirm('删除这个快捷键吗？'):self.save(True)
    def save(self,remove=False):
        try:
            from copy import deepcopy
            d=deepcopy(self.d);d['auto']=self.auto.isChecked()
            idx=self.group.currentIndex()
            key=self.old['id'] if self.old else m.uid()
            row=dict(id=key,steps=self.steps,icon=self.icon.text().strip() or '⌘',name=self.name.text().strip() or m.caption(self.steps)[:12],smart=self.smart.isChecked())
            position=len(d['groups'][idx]['items'])
            for i,g in enumerate(d['groups']):
                for j,r in enumerate(g['items']):
                    if r['id']==key:
                        g['items'].pop(j)
                        if i==idx:position=j
                        break
            if not remove:d['groups'][idx]['items'].insert(position,row)
            pin=-1
            if key in d['pins']:
                pin=d['pins'].index(key);d['pins'][pin]=''
            if not remove and self.pin.currentIndex()>0:
                n=self.pin.currentIndex()-1
                if d['pins'][n] and not self.confirm('替换该位置固定的快捷键？'):return
                d['pins'][n]=key
                pin=n
            m.write(d);self.finish(idx,pin)
        except (ValueError,OSError) as e:self.fail(str(e))
if __name__=='__main__':
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(STYLE)
    win=Editor(int(sys.argv[1]),sys.argv[2]);win.show()
    app.exec()
