// Deterministic host-only concurrency and restart regressions; no device access.
#include <iostream>
#include <stdexcept>
#include "Banco.h"
void check(bool ok,const char *name){if(!ok)throw std::runtime_error(name);}
void dirty(){
  sensor.count=44;sensor.last=700000;sensor.period=120000;sensor.changed=710000;
  sensor.sampled=720000;sensor.rawEdges=60;sensor.rejected=2;sensor.gaps=3;
  sensor.shortRaw=9;sensor.minHigh=1000;sensor.minLow=2000;sensor.haveRawWidth=true;
  sensor.raw=sensor.stable=LOW;sensor.hasPulse=sensor.hasPeriod=sensor.armed=true;
  loggedPulse=44;windowRpm=99;windowAt=700000;windowGood=true;badWindows=2;
  periodWindow.reset(8);periodWindow.add(100000);stability.add(79,true);
}
void clean(){
  check(!sensor.count&&!sensor.last&&!sensor.period&&!sensor.rawEdges&&!sensor.rejected&&!sensor.gaps,"reset_counters_periods_timestamps");
  check(!sensor.shortRaw&&!sensor.minHigh&&!sensor.minLow&&!sensor.haveRawWidth,"reset_short_width_history");
  check(!sensor.hasPulse&&!sensor.hasPeriod&&!sensor.armed,"reset_validity_and_arming");
  check(sensor.raw==sensorLevel&&sensor.stable==sensorLevel&&sensor.changed==fakeNow&&sensor.sampled==fakeNow,"reset_filter_resampled_level_clock");
  check(!loggedPulse&&!windowGood&&!windowAt&&!windowRpm&&!badWindows&&!periodWindow.n&&!periodWindow.total&&!periodWindow.lo&&!periodWindow.hi&&periodWindow.size==8,"reset_revolution_estimator");
  check(!measure().valid&&!measure().bound,"reset_measurement_invalid");
  check(minInterval==12500,"reset_ppr_rejection_threshold");
}
void configure(){
  ready=true;state=State::IDLE;mode=Mode::NONE;motorPwm=0;
  freeUs=1200;onsetUs=1240;contactUs=1350;ppr=8;
  pilotPwm=kickPwm=110;freeMs=0;brakeMs=1000;holdMode=true;
  logQueue=xQueueCreate(1,1);failChannel=-1;sensorLevel=HIGH;fakeNow=1000000;
  actions.clear();logs.clear();
}
int main(){try{
  configure();dirty();resetSensor();clean();
  sensorLevel=LOW;dirty();resetSensor();clean();
  // Old callback reads now BEFORE this hook resets sampled to a later instant.
  configure();dirty();
  criticalEnterHook=[](){fakeNow+=200;resetSensor();};
  sampleSensor(nullptr);
  check(sensor.gaps==0&&sensor.sampled==fakeNow,"reset_callback_interleaving_no_false_gap");
  check(!sensor.hasPulse&&!sensor.hasPeriod&&!sensor.count,"reset_callback_no_phantom_pulse");
  // Same race across micros rollover: unsigned timestamp arithmetic stays valid.
  configure();fakeNow=0xffffff80;resetSensor();
  criticalEnterHook=[](){fakeNow+=200;resetSensor();};sampleSensor(nullptr);
  check(sensor.gaps==0&&sensor.sampled==fakeNow,"reset_callback_rollover");
  for(Mode m:{Mode::PILOTO,Mode::TESTMOTOR,Mode::COAST,Mode::OA,Mode::TESTFRENO,Mode::K}){
    configure();if(m==Mode::COAST)freeMs=100;dirty();
    start(m);check(state==State::SETTLE&&motorPwm==0,"start_motor_off_during_reset");clean();
    check(actions.size()>=2&&actions[0]=="motor:0","start_cuts_motor_before_servo_and_reset");
    check(std::none_of(actions.begin(),actions.end(),[](const std::string &a){return a.find("motor:")==0&&a!="motor:0";}),"start_never_energizes_before_reset");
    // At SETTLE end the normal path can energize only with reset completed.
    fakeNow+=500000;sensor.sampled=fakeNow;controlTick(.02f,0);
    if(m==Mode::TESTFRENO)check(state==State::ACTIVE&&motorPwm==0,"brake_test_never_energizes");
    else check(state==State::KICK&&motorPwm==110&&sensor.count==0&&sensor.shortRaw==0,"kick_after_clean_settle");
  }
  configure();dirty();char manual[]="SENSORRESET";command(manual);clean();
  // A full debounced low/high cycle produces only the first pulse, not speed.
  auto levelFor=[](int level,unsigned ms){sensorLevel=level;for(unsigned i=0;i<ms;++i){fakeNow+=1000;sampleSensor(nullptr);}};
  levelFor(LOW,50);levelFor(HIGH,50);
  check(sensor.count==1&&!measure().valid&&!sensor.hasPeriod,"first_pulse_after_reset_has_no_period");
  levelFor(LOW,50);levelFor(HIGH,50);
  check(sensor.count==2&&sensor.period==100000&&measure().valid&&!sensor.shortRaw,"second_pulse_new_period_only");
  configure();dirty();state=State::ACTIVE;command(manual);
  check(sensor.count==44&&sensor.shortRaw==9,"manual_reset_blocked_while_active");
  configure();dirty();motorPwm=110;command(manual);
  check(sensor.count==44&&sensor.shortRaw==9,"manual_reset_blocked_with_motor_in_idle");
  configure();dirty();failChannel=2;start(Mode::PILOTO);
  check(!ready&&motorPwm==0,"startup_servo_failure_cannot_energize");
  configure();state=State::IDLE;start(Mode::PID);
  check(state==State::IDLE&&actions.empty()&&!PID_PHYSICAL_ENABLED,"physical_pid_remains_locked");
  std::cout<<"PASS: reset_all_fields filter_level_clock revolution_estimator invalid_measurement startup_order reset_callback_interleaving_no_false_gap rollover active_manual_reset_blocked servo_failure pid_locked\n";
}catch(const std::exception &e){std::cerr<<"FAIL: "<<e.what()<<'\n';return 1;}}
