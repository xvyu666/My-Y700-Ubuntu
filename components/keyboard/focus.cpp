// SPDX-License-Identifier: GPL-3.0-only
// Only signal input focus and field type. Never access keystrokes or text.
#include <fcitx/addoninstance.h>
#include <fcitx/addonmanager.h>
#include <fcitx/addonfactory.h>
#include <fcitx/inputcontext.h>
#include <fcitx/instance.h>
#include <fcitx/event.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <vector>
namespace {
using namespace fcitx;
class Focus final: public AddonInstance {
    Instance *inst;
    sockaddr_un target{};
    int fd = -1;
    std::vector<std::unique_ptr<HandlerTableEntry<EventHandler>>> watches;
    void sendState(char flag) const {
        if(fd>=0)sendto(fd,&flag,1,MSG_DONTWAIT|MSG_NOSIGNAL,
                       reinterpret_cast<const sockaddr*>(&target),sizeof(target));
    }
    char kind(InputContext *ic) const {
        auto f=ic->capabilityFlags();
        if(f.testAny(CapabilityFlag::PasswordOrSensitive))return 'P';
        if(f.test(CapabilityFlag::NoOnScreenKeyboard)||f.test(CapabilityFlag::Disable))return 'X';
        if(f.test(CapabilityFlag::Terminal) || ic->program()=="konsole")return 'T';
        return 'I';
    }
public:
    explicit Focus(Instance *i):inst(i){
        const char *dir=std::getenv("XDG_RUNTIME_DIR");
        if(!dir||dir[0]!='/')return;
        target.sun_family=AF_UNIX;
        int n=std::snprintf(target.sun_path,sizeof(target.sun_path),"%s/y700-focus.sock",dir);
        if(n<=0||static_cast<size_t>(n)>=sizeof(target.sun_path))return;
        fd=socket(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
        for(auto t:{EventType::InputContextFocusIn,EventType::InputContextFocusOut,EventType::InputContextCapabilityChanged}){
            watches.emplace_back(inst->watchEvent(t,EventWatcherPhase::Default,[this,t](Event &ev){
                auto *ic=static_cast<InputContextEvent&>(ev).inputContext();
                if(t==EventType::InputContextFocusOut){sendState('O');return;}
                if(t==EventType::InputContextFocusIn){sendState(kind(ic));return;}
                if(ic->hasFocus())sendState(std::tolower(kind(ic)));
            }));
        }
        // A same-field click in GTK may move or reset the caret without a new FocusIn.
        // Report a boolean hint only. Never read coordinates or text.
        for(auto t:{EventType::InputContextCursorRectChanged,EventType::InputContextReset}){
            watches.emplace_back(inst->watchEvent(t,EventWatcherPhase::Default,[this](Event &ev){
                auto *ic=static_cast<InputContextEvent&>(ev).inputContext();
                if(ic && ic->hasFocus() && kind(ic)!='X')sendState('C');
            }));
        }
        watches.emplace_back(inst->watchEvent(EventType::InputMethodModeChanged,EventWatcherPhase::Default,[this](Event&){
            if(inst->inputMethodMode()==InputMethodMode::PhysicalKeyboard)sendState('H');
        }));
    }
    ~Focus() override {if(fd>=0)close(fd);}
};
class Factory final:public AddonFactory {
    AddonInstance *create(AddonManager *m) override { return new Focus(m->instance()); }
};
}
FCITX_ADDON_FACTORY_V2(y700focus,Factory)
