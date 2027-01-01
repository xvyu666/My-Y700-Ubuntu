// SPDX-License-Identifier: GPL-3.0-only
#include <QGuiApplication>
#include <QSettings>
#include <QTextStream>
#include <kscreen/config.h>
#include <kscreen/getconfigoperation.h>
#include <kscreen/setconfigoperation.h>
#include <kscreen/output.h>
using Policy=KScreen::Output::AutoRotatePolicy;
int main(int argc,char **argv){
    qunsetenv("QT_WAYLAND_SHELL_INTEGRATION");
    qputenv("QT_IM_MODULE","compose");
    QGuiApplication app(argc,argv);
    if(argc!=2)return 2;
    const QString cmd=app.arguments()[1];
    if(cmd!="toggle" && cmd!="status")return 2;
    auto *fetch=new KScreen::GetConfigOperation();
    if(!fetch->exec())return 3;
    auto cfg=fetch->config();
    if(!cfg)return 3;
    for(const auto &o:cfg->outputs()){
        if(o->name()!="DSI-1" || !o->isEnabled() || !o->isConnected())continue;
        auto target=o->autoRotatePolicy();
        const int before=int(o->rotation());
        if(cmd=="toggle"){
            QSettings settings("Y700","Orientation");
            if(target!=Policy::Never){
                settings.setValue("restore",int(target));settings.sync();
                if(settings.status()!=QSettings::NoError)return 6;
                target=Policy::Never;
            }else{
                target=settings.value("restore",1).toInt()==2?Policy::Always:Policy::InTabletMode;
            }
            // Reuse the active transform and mode. Only change the internal panel's policy.
            o->setAutoRotatePolicy(target);
            auto *apply=new KScreen::SetConfigOperation(cfg);
            if(!apply->exec())return 4;
        }
        QTextStream(stdout)<<int(target)<<" "<<before<<Qt::endl;
        return 0;
    }
    return 5;
}
