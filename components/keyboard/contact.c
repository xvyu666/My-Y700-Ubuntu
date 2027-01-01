// SPDX-License-Identifier: GPL-3.0-only
// Y700 touch confirmation. No coordinates, key codes other than BTN_TOUCH, or text.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/input.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <unistd.h>
static int filter(int fd,int type,int code){
    unsigned char bits[128]={0};
    if(code>=0)bits[code/8]|=1u<<(code%8);
    struct input_mask mask={.type=type,.codes_size=sizeof(bits),.codes_ptr=(uintptr_t)bits};
    return ioctl(fd,EVIOCSMASK,&mask);
}
static int allow(int fd){
    // Apply a per-descriptor kernel filter, leaving KWin's device stream untouched.
    unsigned char bits[128]={0};
    bits[EV_SYN/8]|=1u<<(EV_SYN%8);
    bits[EV_KEY/8]|=1u<<(EV_KEY%8);
    bits[EV_ABS/8]|=1u<<(EV_ABS%8);
    struct input_mask types={.type=0,.codes_size=sizeof(bits),.codes_ptr=(uintptr_t)bits};
    if(ioctl(fd,EVIOCSMASK,&types)<0 || filter(fd,EV_KEY,BTN_TOUCH)<0 ||
       filter(fd,EV_ABS,ABS_MT_TRACKING_ID)<0)return -1;
    return 0;
}
int main(void){
    const char *u=getenv("SUDO_UID"), *g=getenv("SUDO_GID");
    if(getuid()!=0 || !u || !g || !*u || !*g ||
       strspn(u,"0123456789")!=strlen(u) || strspn(g,"0123456789")!=strlen(g))return 2;
    unsigned long uid=strtoul(u,NULL,10),gid=strtoul(g,NULL,10);
    if(!uid || !gid || uid>=UINT32_MAX || gid>=UINT32_MAX)return 2;
    struct pollfd p[3]={{.fd=STDOUT_FILENO,.events=0}};
    int n=1;
    for(int i=0;i<32 && n<3;i++){
        char path[64],name[128]={0};
        snprintf(path,sizeof(path),"/sys/class/input/event%d/device/name",i);
        FILE *fp=fopen(path,"re");
        if(!fp)continue;
        if(!fgets(name,sizeof(name),fp))name[0]=0;
        fclose(fp);
        name[strcspn(name,"\n")]=0;
        if(strcmp(name,"NVTCapacitiveTouchScreen") && strcmp(name,"NVTCapacitivePen"))continue;
        snprintf(path,sizeof(path),"/dev/input/event%d",i);
        int fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if(fd<0)continue;
        char check[128]={0};
        if(ioctl(fd,EVIOCGNAME(sizeof(check)),check)<0 || strcmp(check,name) || allow(fd)<0){close(fd);continue;}
        p[n++]=(struct pollfd){.fd=fd,.events=POLLIN};
    }
    if(setgroups(0,NULL)||setresgid(gid,gid,gid)||setresuid(uid,uid,uid)||
       prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)||prctl(PR_SET_DUMPABLE,0)||n<2)return 3;
    int down[3]={0},fingers[3]={0};
    if(write(1,"!",1)!=1)return 4;
    for(;;){
        int result=poll(p,n,-1);
        if(result<0&&errno==EINTR)continue;
        if(result<=0||p[0].revents)return 0;
        for(int j=1;j<n;j++){
            if(!p[j].revents)continue;
            if(p[j].revents&(POLLHUP|POLLERR|POLLNVAL))return 5;
            struct input_event ev[24];
            ssize_t count=read(p[j].fd,ev,sizeof(ev));
            if(count<=0)continue;
            for(int k=0;k<count/(ssize_t)sizeof(*ev);k++){
                char signal=0;
                if(ev[k].type==EV_KEY&&ev[k].code==BTN_TOUCH){
                    if(ev[k].value==1 && !down[j]){
                        down[j]=1;signal=(down[1]+down[2]==1 && fingers[j]<=1)?'D':'X';
                    }else if(!ev[k].value&&down[j]){
                        down[j]=0;signal='U';
                    }
                }else if(ev[k].type==EV_ABS&&ev[k].code==ABS_MT_TRACKING_ID){
                    if(ev[k].value<0){if(fingers[j]>0)--fingers[j];}
                    else if(++fingers[j]>1)signal='X';
                }else if(ev[k].type==EV_SYN&&ev[k].code==SYN_DROPPED){
                    down[j]=fingers[j]=0;signal='X';
                }
                if(signal && write(1,&signal,1)!=1)return 0;
            }
        }
    }
}
