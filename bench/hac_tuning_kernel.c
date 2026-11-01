/* Offline thermal simulation using the UNMODIFIED deployed controller source.
 * This file is compiled as a PC shared library; it is never linked into firmware.
 * Only the nine existing HAC SQM parameters are optimized by the caller.
 */
#include "controllers.h"
#include <math.h>
#include <stddef.h>
#include <string.h>

size_t hc_ctrl_size(void) { return sizeof(ctrl_t); }

/* arrays: AB has two (A[9], B[9]) ZOH matrix pairs; env rows are [Ta,V,air_index].
 * metrics: measured RMS, command TV/min, ready, overshoot, true RMS, mean, energy.
 * Optional trace has n rows [true temperature, held measurement, u, PWM duty]. */
int hc_sim(int kind, const float *params, int np, int n, const double *ab,
           const double *env, const double *noise, const unsigned char *fresh,
           const double *initial, double self_w, double resistance, double delay,
           int quantize_pwm, double *metrics, double *trace)
{
    const double dt = .32;
    if (delay < 0 || delay > 8 || n < 10 || resistance <= 0) return -2;
    ctrl_t ctrl;
    if (ctrl_configure(&ctrl, (ctrl_kind_t)kind, params, np)) return -1;
    ctrl_reset(&ctrl, 40.f);
    double x[3]; memcpy(x, initial, sizeof(x));
    double history[32];
    for (int j=0;j<32;j++) history[j]=x[1];
    int li=(int)(delay/dt); double lw=delay/dt-li;
    double y=x[1], u=0, gate[10]={0}, ready=NAN, overshoot=0;
    double sum_error2=0, sum_true2=0, sum_error=0, tv=0, energy=0, previous=0;
    int ns=0, nt=0, have_previous=0, gate_n=0;
    for (int k=0;k<n;k++) {
        double t=k*dt;
        history[k%32]=x[1];
        if (fresh[k]) {
            double sensed=(1-lw)*history[(k-li+64)%32]+lw*history[(k-li-1+64)%32]+noise[k];
            y=nearbyint(sensed/.125)*.125;
            u=ctrl_update(&ctrl,(float)y,1);
            double err=y-40.;
            if (err>overshoot) overshoot=err;
            gate[gate_n%10]=y; gate_n++;
            if (isnan(ready) && gate_n>=10) {
                double low=gate[0], high=gate[0];
                for(int j=1;j<10;j++) { if(gate[j]<low)low=gate[j]; if(gate[j]>high)high=gate[j]; }
                if(low>=39.5 && high<=40.5 && high-low<=.125) ready=t;
            }
            if(t>=600 && t<900) {
                sum_error2+=err*err; sum_error+=err; ns++;
                if(have_previous)tv+=fabs(u-previous);
                previous=u; have_previous=1;
            }
        }
        if(t>=600 && t<900) { double err=x[1]-40; sum_true2+=err*err; nt++; }
        double v=env[3*k+1];
        double cap=.05*fmax((24./v)*(24./v),1.); if(cap>.07)cap=.07;
        double duty=fmin(fmax(u*.05,0),cap);
        if(quantize_pwm)duty=floor(duty*10000+.5)/10000.;
        double power=duty*v*v/resistance;
        if(trace) { trace[4*k]=x[1]; trace[4*k+1]=y; trace[4*k+2]=u; trace[4*k+3]=duty; }
        energy+=power*dt/3600.;
        int air=env[3*k+2]>.5 ? 1:0;
        const double *a=ab+air*18, *b=a+9;
        double next[3];
        for(int j=0;j<3;j++)next[j]=a[3*j]*x[0]+a[3*j+1]*x[1]+a[3*j+2]*x[2]
            +b[3*j]*power+b[3*j+1]*self_w+b[3*j+2]*env[3*k];
        memcpy(x,next,sizeof(x));
        if(!isfinite(x[1]) || x[1]>65 || x[1]<-20)return -3;
    }
    if(!ns || !nt)return -4;
    metrics[0]=sqrt(sum_error2/ns); metrics[1]=tv/5.; metrics[2]=isnan(ready)?900:ready;
    metrics[3]=overshoot; metrics[4]=sqrt(sum_true2/nt); metrics[5]=sum_error/ns; metrics[6]=energy;
    return 0;
}
