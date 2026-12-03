#pragma once
#include <cmath>
#include <cstdint>
#include <initializer_list>
namespace control {
// At 30 rpm / 8 marks the interval is 250 ms. Three intervals = 750 ms.
// Hard ceiling 800 ms is a watchdog, never evidence that the wheel stopped.
inline uint32_t pulseDeadline(uint32_t period) {
  uint64_t t=uint64_t(period)*3;
  return uint32_t(t<300000?300000:(t>800000?800000:t));
}
inline const char* poweredFault(bool hasPulse,bool hasPeriod,uint32_t period,
    uint32_t age,uint32_t poweredAge,bool gap,bool rejected,unsigned ppr,bool braking) {
  if(gap)return "HUECO_SENSOR_CON_MOTOR_ACTIVO";
  if(rejected)return "PULSO_RECHAZADO_CON_MOTOR_ACTIVO";
  if(!ppr || (hasPeriod&&!period))return "MEDICION_INVALIDA_CON_MOTOR";
  if(!hasPulse){if(poweredAge>=800000)return "SIN_PULSOS_CON_MOTOR";}
  else if(age>=pulseDeadline(period))return "SIN_PULSOS_CON_MOTOR";
  if(braking&&!hasPeriod)return "MEDICION_INVALIDA_CON_MOTOR";
  if(hasPeriod){
    float rpm=60000000.0f/(float(ppr)*period);
    if(rpm>120)return "LIMITE_RPM_SUPERADO";
    if(braking&&rpm<30)return "BAJA_VELOCIDAD_POSIBLE_BLOQUEO";
  }
  return nullptr;
}
inline float clamp(float x,float a,float b) {return x<a?a:(x>b?b:x);}
inline int pulse(float u,int freeUs,int contactUs) {
  return int(std::lround(freeUs+clamp(u,0,1)*(contactUs-freeUs)));
}
inline bool onsetValid(int freeUs,int onsetUs,int maxUs) {
  return freeUs<maxUs ? onsetUs>freeUs&&onsetUs<maxUs : onsetUs<freeUs&&onsetUs>maxUs;
}
inline int brakePulse(float u,int freeUs,int onsetUs,int maxUs) {
  if(u<=0)return freeUs;
  return pulse(u,onsetValid(freeUs,onsetUs,maxUs)?onsetUs:freeUs,maxUs);
}
// Explicit commissioning points: U is a nominal label, not measured force.
inline int immediateBrakePulse(float u) {
  if(std::fabs(u-.25f)<=.0001f)return 1262;
  if(std::fabs(u-.50f)<=.0001f)return 1283;
  if(std::fabs(u-.75f)<=.0001f)return 1305;
  return 0; // reject every other value, including NaN
}
struct Stability {
  float values[3]={}; unsigned n=0;
  void reset(){n=0;}
  void add(float rpm,bool good){
    if(!good||!std::isfinite(rpm)){reset();return;}
    if(n<3)values[n++]=rpm;
    else {values[0]=values[1];values[1]=values[2];values[2]=rpm;}
  }
  bool stable()const{
    if(n!=3)return false;
    float lo=values[0],hi=values[0];
    for(unsigned i=1;i<3;++i){if(values[i]<lo)lo=values[i];if(values[i]>hi)hi=values[i];}
    return hi-lo<=5;
  }
};
// Non-overlapping groups of exactly PPR measured periods. This is a
// revolution-equivalent average ONLY if one edge per physical mark is seen.
// Raw periods remain available and independent overspeed protection remains.
struct PeriodWindow {
  unsigned n=0, size=0;
  uint64_t total=0;
  uint32_t lo=0,hi=0;
  void reset(unsigned ppr){n=0;size=ppr;total=0;lo=hi=0;}
  bool add(uint32_t dt){
    if(!dt||!size||size>20||n>=size)return false;
    if(!n||dt<lo)lo=dt;
    if(!n||dt>hi)hi=dt;
    total+=dt;return ++n==size;
  }
  float rpm()const{return n&&total?60000000.0f*n/(float(size)*total):0;}
  bool quality()const{
    if(!size||n!=size||!total)return false;
    // Commissioning criterion: +/-35% of group mean. Not a proof of geometry.
    return uint64_t(lo)*size*100>=total*65 && uint64_t(hi)*size*100<=total*135;
  }
  bool rawWithinLimit(float limit)const{return lo&&60000000.0f/(float(size)*lo)<=limit;}
};
struct PID {
  float kp=0,ki=0,kd=0,tf=.05f,umax=1;   // umax: maximo verificado de la accion (V3.6)
  float integral=0,derivative=0,previous=0;
  void reset(float w) {integral=0;derivative=0;previous=w;}
  float step(float ref,float w,float dt) {
    if(!std::isfinite(ref)||!std::isfinite(w)||!std::isfinite(dt)||dt<=0||dt>.25f ||
       !std::isfinite(kp)||!std::isfinite(ki)||!std::isfinite(kd)||
       !std::isfinite(tf)||tf<0||!std::isfinite(umax)||umax<=0||umax>1)return 0;
    float e=w-ref,alpha=tf/(tf+dt);
    derivative=alpha*derivative+(1-alpha)*(w-previous)/dt;previous=w;
    float base=kp*e+kd*derivative;
    float next=clamp(integral+ki*e*dt,0,umax);
    float raw=base+next;
    if((raw>=0&&raw<=umax)||(raw>umax&&e<0)||(raw<0&&e>0))integral=next;
    return clamp(base+integral,0,umax);
  }
};
// Bounded commissioning controller; U is a nominal position, not torque.
inline int trialPulse(float u){
  if(!std::isfinite(u)||u<=0)return 1225;
  return int(std::lround(1240+86*clamp(u,0,.5f)));
}
struct LimitedPID {
  float kp=.05f,ki=.02f,kd=.001f,integral=0,derivative=0,previous=0;
  void reset(float w){integral=0;derivative=0;previous=w;}
  float step(float ref,float w,float dt){
    if(!std::isfinite(ref)||!std::isfinite(w)||!std::isfinite(dt)||dt<=0||dt>.25f)return 0;
    float e=w-ref, alpha=.05f/(.05f+dt);
    derivative=alpha*derivative+(1-alpha)*(w-previous)/dt;previous=w;
    float base=.25f+kp*e+kd*derivative;
    float next=clamp(integral+ki*e*dt,-.5f,.5f);
    float raw=base+next;
    if((raw>=0&&raw<=.5f)||(raw>.5f&&e<0)||(raw<0&&e>0))integral=next;
    return clamp(base+integral,0,.5f);
  }
};
// V3.6, motor sostenido: u en [0,.75] sobre los puntos verificados
// 0.25->1262, 0.50->1283, 0.75->1305 us; u<=0 vuelve a la preposicion 1225 us.
inline int heldPulse(float u,float umax=.75f){
  if(!std::isfinite(u)||u<=0)return 1225;
  if(!std::isfinite(umax))umax=.75f;
  return int(std::lround(1240+86*clamp(u,0,clamp(umax,0,1.0f))));
}
// Rampa decreciente alcanzable: de w0 a wFloor en rampS segundos y luego constante.
inline float rampRef(float w0,float wFloor,float t,float rampS){
  if(!std::isfinite(w0)||!std::isfinite(t)||rampS<=0||w0<=wFloor)return w0;
  return w0-(w0-wFloor)*clamp(t/rampS,0,1);
}
// Pure assertions: no pins, PWM, NVS or simulated claims about the physical plant.
inline const char* selftest() {
  if(trialPulse(0)!=1225||trialPulse(.25f)!=1262||trialPulse(.5f)!=1283||trialPulse(1)!=1283)return "trial_pulse";
  LimitedPID z;z.kp=.05f;z.ki=0;z.kd=0;z.reset(8);
  if(std::fabs(z.step(8,8,.1f)-.25f)>.00001f||z.step(0,20,.1f)!=.5f||z.step(20,0,.1f)!=0)return "trial_limits";
  z.ki=.05f;z.reset(8);for(int i=0;i<10;i++)z.step(0,20,.1f);if(z.integral!=0)return "trial_antiwindup";
  if(z.step(0,0,0)!=0)return "trial_invalid_dt";
  if(immediateBrakePulse(.25f)!=1262||immediateBrakePulse(.5f)!=1283||immediateBrakePulse(.75f)!=1305||immediateBrakePulse(0)!=0||immediateBrakePulse(1)!=0||immediateBrakePulse(.4f)!=0||immediateBrakePulse(NAN)!=0)return "immediate_mapping";
  PID p;p.kp=.1f;p.ki=0;p.kd=0;p.reset(10);
  if(std::fabs(p.step(8,10,.02f)-.2f)>.0001f)return "inverse_error";
  if(p.step(12,10,.02f)!=0)return "underspeed_releases";
  p.ki=1;p.reset(10);
  for(int k=0;k<100;++k)if(p.step(-10,10,.02f)!=1)return "upper_saturation";
  if(p.integral!=0)return "conditional_antiwindup";
  p.kp=0;p.ki=0;p.kd=1;p.reset(10);
  if(p.step(0,10,.02f)!=0||p.step(20,10,.02f)!=0)return "no_reference_derivative_kick";
  if(pulse(0,1600,1400)!=1600||pulse(1,1600,1400)!=1400||pulse(.25f,1600,1400)!=1550)return "reversed_servo_mapping";
  if(pulse(-1,1200,1800)!=1200||pulse(2,1200,1800)!=1800)return "servo_clamping";
  if(brakePulse(0,1200,1275,1350)!=1200||brakePulse(.5f,1200,1275,1350)!=1313||brakePulse(1,1200,1275,1350)!=1350)return "deadzone";
  if(brakePulse(.5f,1600,1500,1400)!=1450||brakePulse(.5f,1200,0,1350)!=1275)return "mapping_compatibility";
  Stability q;q.add(91,true);q.add(93,true);q.add(94,true);if(!q.stable())return "stable_window";
  q.add(105,true);if(q.stable())return "unstable_window";
  q.add(100,false);if(q.stable())return "invalid_window";
  PeriodWindow a;a.reset(8);
  for(unsigned i=0;i<8;++i)if(a.add(75000)!=(i==7))return "window_count";
  if(!a.quality()||!a.rawWithinLimit(120)||std::fabs(a.rpm()-100)>.001f)return "window_good";
  a.reset(8);for(auto d:{110000u,120000u,106000u,70000u,89000u,137000u,50000u,110000u})a.add(d);
  if(a.quality()||a.rawWithinLimit(120))return "window_anomaly";
  a.reset(8);for(unsigned i=0;i<8;++i)a.add(60000);
  if(a.rpm()<=120||a.rawWithinLimit(120))return "window_overspeed";
  a.reset(8);a.add(75000);if(a.quality())return "window_incomplete";
  if(heldPulse(0)!=1225||heldPulse(.25f)!=1262||heldPulse(.5f)!=1283||heldPulse(.75f)!=1305||heldPulse(1)!=1305||heldPulse(NAN)!=1225)return "held_mapping";
  if(heldPulse(1,1)!=1326||heldPulse(2,1)!=1326||heldPulse(.75f,1)!=1305||heldPulse(1,NAN)!=1305)return "exp_mapping";
  if(rampRef(10,4,0,2)!=10||std::fabs(rampRef(10,4,1,2)-7)>1e-5f||rampRef(10,4,5,2)!=4||rampRef(3,4,1,2)!=3)return "held_ramp";
  PID h;h.kp=1;h.ki=1;h.umax=.75f;h.reset(10);
  for(int k=0;k<100;++k)if(std::fabs(h.step(0,10,.02f)-.75f)>1e-6f)return "held_saturation";
  if(h.integral!=0)return "held_antiwindup";
  if(h.step(12,10,.02f)!=0)return "held_release";
  return nullptr;
}
}
