// SPDX-License-Identifier: GPL-3.0-only
#include <libei.h>
#include <stdio.h>
#include <stdlib.h>
#include <poll.h>
#include <unistd.h>
#include <math.h>
#include <string.h>
#include <errno.h>
static struct ei_device *absdev,*wheel;
static struct ei *ctx;
static int ready(void) {return absdev && wheel;}
static void send_frame(struct ei_device *d){ei_device_frame(d,ei_now(ctx));}
static int eventloop(void){
    struct ei_event *e;
    ei_dispatch(ctx);
    while((e=ei_get_event(ctx))){
        int type=ei_event_get_type(e);
        struct ei_device *d=ei_event_get_device(e);
        int was=ready();
        if(type==EI_EVENT_DISCONNECT){ei_event_unref(e);return 0;}
        if(type==EI_EVENT_SEAT_ADDED){
            struct ei_seat *s=ei_event_get_seat(e);
            ei_seat_bind_capabilities(s,EI_DEVICE_CAP_POINTER,EI_DEVICE_CAP_POINTER_ABSOLUTE,EI_DEVICE_CAP_SCROLL,NULL);
        }else if(type==EI_EVENT_DEVICE_RESUMED){
            static unsigned serial=0;
            if(ei_device_has_capability(d,EI_DEVICE_CAP_POINTER_ABSOLUTE))absdev=d;
            if(ei_device_has_capability(d,EI_DEVICE_CAP_SCROLL) && (!wheel || d==absdev))wheel=d;
            if(d==absdev || d==wheel)ei_device_start_emulating(d,++serial);
        }else if(type==EI_EVENT_DEVICE_PAUSED || type==EI_EVENT_DEVICE_REMOVED){
            if(absdev==d)absdev=NULL;
            if(wheel==d)wheel=NULL;
        }
        if(ready()&&!was){
            struct ei_region *r=ei_device_get_region(absdev,0);
            if(!r||ei_device_get_region(absdev,1)){puts("layout");return 0;}
            printf("ready %u %u %u %u\n",ei_region_get_x(r),ei_region_get_y(r),ei_region_get_width(r),ei_region_get_height(r));
        }else if(was&&!ready())puts("pause");
        ei_event_unref(e);
    }
    return 1;
}
int main(int argc,char **argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    setvbuf(stdin,NULL,_IONBF,0);
    if(argc!=2)return 2;
    ctx=ei_new_sender(NULL);
    ei_configure_name(ctx,"Y700 Side Wheel");
    if(ei_setup_backend_fd(ctx,atoi(argv[1]))<0)return 3;
    struct pollfd p[2]={{ei_get_fd(ctx),POLLIN,0},{0,POLLIN,0}};
    char line[128];
    while(1){
        if(poll(p,2,-1)<0){if(errno==EINTR)continue;break;}
        if(p[0].revents&&!eventloop())break;
        if(p[1].revents){
            if(!fgets(line,sizeof(line),stdin)||line[0]=='q')break;
            if(!ready())continue;
            double x,y;
            if(line[0]=='e'){ei_device_scroll_stop(wheel,false,true);send_frame(wheel);continue;}
            if(sscanf(line+1,"%lf %lf",&x,&y)!=2||!isfinite(x)||!isfinite(y)||!ei_device_get_region_at(absdev,x,y))continue;
            if(line[0]=='p'){ei_device_pointer_motion_absolute(absdev,x,y);send_frame(absdev);}
            else {
                double delta;
                if(sscanf(line+1,"%lf %lf %lf",&x,&y,&delta)!=3||!isfinite(delta)||fabs(delta)>1800)continue;
                if(line[0]=='s')ei_device_scroll_delta(wheel,0,delta);
                else if(line[0]=='d')ei_device_scroll_discrete(wheel,0,(int)delta);
                else continue;
                send_frame(wheel);
            }
        }
    }
    ei_unref(ctx);return 0;
}
