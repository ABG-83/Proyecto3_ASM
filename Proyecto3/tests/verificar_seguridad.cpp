#include <iostream>
#include <stdexcept>
#include "Banco.h"
void require(bool ok,const char *name){if(!ok)throw std::runtime_error(name);}
void prepare(Mode m=Mode::PILOTO){
  fakeNow=1000000;actions.clear();logs.clear();failChannel=-1;logQueue=xQueueCreate(1,1);
  ready=true;state=State::ACTIVE;mode=m;stateSince=millis();runSince=0;runSinceUs=0;
  motorPwm=110;pilotPwm=kickPwm=110;motorSinceUs=100000;
  holdRun=true;holdMode=true;servoOn=true;freeUs=1200;onsetUs=1240;contactUs=1350;
  ppr=8;brakeMs=1000;u=.25f;pidLastPulse=pilotLastPulse=1;pilotLastGap=0;
  pidUpdates=pidCycles=0;holdSkipped=0;activeSinceUs=pidStartUs=900000;
  wHeld=pidStartW=7.0f;wHeldAt=900000;holdRejected=0;
  pid.kp=.1f;pid.ki=pid.kd=0;pid.umax=.75f;pid.reset(wHeld);
  sensor=SensorData{};sensor.hasPulse=sensor.hasPeriod=true;sensor.period=100000;sensor.last=900000;sensor.count=1;
  lockDet.reset();absArmed=true;absReleasing=false;absCount=0;absOaScale=1;pidTick=0;pidDtAcc=0;pertDone=false;regLow=false;regSwitches=0;gainsSaved=false;
}
void stopped(const char *name){require(motorPwm==0 && (state==State::RELEASE||state==State::IDLE),name);}
void reason(const char *text){require(std::any_of(logs.begin(),logs.end(),[&](const std::string &l){return l.find(text)!=std::string::npos;}),text);}
int main(){try{
  require(!holdMode,"sosten0_default");
  require(!control::selftest(),"selftest");
  prepare();fakeNow+=1000000;sensor.last=fakeNow;controlTick(.02f,0);stopped("normal_finish");
  reason("DETENIDO:TIEMPO_FRENO");
  require(actions.size()>=2&&actions[0]=="motor:0"&&actions[1].find("servo:")==0,"motor_before_release");
  for(const char *cmd:{"S","R","X","!"}){
    prepare();char b[4];std::strcpy(b,cmd);command(b);stopped("stop_commands");
    require(actions.front()=="motor:0","emergency_motor_first");
  }
  prepare();failChannel=2;require(!setServo(1305),"servo_failure_result");require(motorPwm==0&&!ready,"servo_failure_cuts_motor");
  prepare();failChannel=0;normalStop("TEST");stopped("motor_pwm_failure");require(!ready,"motor_pwm_failure_latches");
  prepare();fakeNow+=3000000;sensor.last=fakeNow;brakeMs=6000;
  controlTick(.02f,0);stopped("held_time_ceiling");reason("DETENIDO:TIEMPO_FRENO");
  prepare();runSince=millis()-15000;controlTick(.02f,0);stopped("global_time_limit");reason("DETENIDO:TIEMPO_TOTAL_15S");
  prepare();lastTick=fakeNow-100001;nextTick=fakeNow;loop();stopped("control_lateness");reason("ATRASO_CONTROL_MAYOR100MS");
  prepare();Serial.input="BAD!";char buffer[64]={};uint8_t length=0;bool discard=false;
  readPort(Serial,buffer,length,discard);require(state==State::IDLE&&motorPwm==0,"immediate_emergency_partial_command");
  for(Mode m:{Mode::PILOTO,Mode::PID}){
    prepare(m);sensor.hasPulse=sensor.hasPeriod=false;controlTick(.02f,0);stopped("sensor_loss_without_hasPulse");reason("DETENIDO:SIN_PULSOS_CON_MOTOR");
    prepare(m);sensor.period=60000;controlTick(.02f,0);stopped("overspeed");reason("DETENIDO:LIMITE_RPM_SUPERADO");
    prepare(m);sensor.period=260000;controlTick(.02f,0);stopped("low_speed_blockage");reason("DETENIDO:BAJA_VELOCIDAD_POSIBLE_BLOQUEO");
    prepare(m);sensor.gaps=1;controlTick(.02f,0);stopped("sensor_gap");reason("DETENIDO:HUECO_SENSOR_CON_MOTOR_ACTIVO");
    prepare(m);sensor.rejected=1;controlTick(.02f,0);stopped("rejected_pulse");reason("DETENIDO:PULSO_RECHAZADO_CON_MOTOR_ACTIVO");
    prepare(m);sensor.period=0;controlTick(.02f,0);stopped("invalid_period");reason("DETENIDO:MEDICION_INVALIDA_CON_MOTOR");
    prepare(m);sensor.count+=2;controlTick(.02f,0);stopped("unprocessed_pulses");reason("DETENIDO:PULSOS_NO_PROCESADOS_CON_MOTOR_ACTIVO");
  }
  require(control::pulseDeadline(250000)==750000&&control::pulseDeadline(400000)==800000,"timeout_spacing");
  require(!control::poweredFault(true,true,250000,749999,999999,false,false,8,true),"timeout_before");
  require(control::poweredFault(true,true,250000,750000,999999,false,false,8,true),"timeout_at");
  require(!control::poweredFault(false,false,0,0,799999,false,false,8,false),"startup_before_timeout");
  require(control::poweredFault(false,false,0,0,800000,false,false,8,false),"startup_at_timeout");
  prepare();fakeNow=100000;sensor.last=uint32_t(100000-400000);sensor.period=100000;
  controlTick(.02f,0);stopped("sensor_age_rollover");
  reason("DETENIDO:SIN_PULSOS_CON_MOTOR");
  prepare(Mode::PID);controlTick(.02f,0);require(state==State::ACTIVE&&pidCycles==1&&pidUpdates==0&&wHeld==7,"pid_hold_between_marks");
  prepare(Mode::PID);sensor.count=2;sensor.last=950000;controlTick(.02f,0);require(pidUpdates==0&&wHeld==7&&holdSkipped==1,"cross_state_interval_excluded");
  prepare(Mode::PID);sensor.count=2;sensor.last=1000000;controlTick(.02f,0);require(pidUpdates==1&&std::fabs(wHeld-7.8539816f)<.0001,"complete_interval_update");
  require(std::any_of(logs.begin(),logs.end(),[](const std::string &l){return l.find("# PID_CICLO")!=std::string::npos&&l.find("w_usada=")!=std::string::npos;}),"pid_used_speed_logged");
  prepare();state=State::IDLE;char c[]="PID";command(c);require(state==State::IDLE&&actions.empty(),"unvalidated_pid_locked");
  prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=500;
  start(Mode::PILOTO);require(state==State::SETTLE&&motorPwm==0,"hold_start_pwm110");
  prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=500;pilotPwm=90;
  start(Mode::PILOTO);require(state==State::IDLE&&actions.empty(),"unverified_pwm_locked");
  control::PID p;p.kp=1;p.ki=1;p.umax=.75f;p.reset(10);
  for(int i=0;i<100;++i)require(p.step(0,10,.02f)==.75f,"pid_saturation");
  require(p.integral==0,"pid_antiwindup");require(p.step(0,10,NAN)==0&&p.integral==0,"pid_invalid_dt");
  require(p.step(0,NAN,.02f)==0&&p.integral==0,"pid_invalid_measurement");
  prepare();logf("%0600d",0);require(logLost.load()>0&&logs.empty(),"log_truncation_counted");
  // V3.7 PIDEXP: experimental, apagado por defecto y acotado.
  require(!expMode&&holdUmax==HOLD_U_MAX&&holdUff==0,"exp_default_off");
  prepare();state=State::IDLE;{char c[]="UMAX1";command(c);}require(holdUmax==HOLD_U_MAX,"exp_umax_requires_pidexp");
  prepare();state=State::IDLE;{char c[]="PIDEXP1";command(c);}require(expMode,"exp_on");
  {char c[]="UMAX1.1";command(c);}require(holdUmax==HOLD_U_MAX,"exp_umax_range");
  {char c[]="UMAX1";command(c);}require(holdUmax==1.0f,"exp_umax_set");
  {char c[]="UFF0.6";command(c);}require(holdUff==0,"exp_uff_range");
  {char c[]="UFF0.2";command(c);}require(std::fabs(holdUff-.2f)<1e-6f,"exp_uff_set");
  prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=500;pilotPwm=90;
  start(Mode::PILOTO);require(state==State::SETTLE&&motorPwm==0,"exp_pwm90_allowed");
  prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=500;pilotPwm=75;
  start(Mode::PILOTO);require(state==State::IDLE&&actions.empty(),"exp_pwm75_locked");
  prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=3000;holdRampS=1.5f;pid.kp=.04f;pid.ki=.25f;
  start(Mode::PID);require(state==State::SETTLE,"exp_hold_pid_starts");
  prepare();state=State::IDLE;motorPwm=0;holdMode=false;freeMs=0;brakeMs=1000;pid.kp=.04f;
  start(Mode::PID);require(state==State::IDLE&&actions.empty(),"exp_pid_without_hold_locked");
  require(control::heldPulse(1,1)==1326&&control::heldPulse(1,.75f)==1305,"exp_mapping");
  prepare();expMode=true;require(expCalOk()&&expPulse(0)==1225&&expPulse(.12f)==1240&&expPulse(.5f)==1288&&expPulse(1)==1350&&expPulse(2)==1350,"exp_v39_continuous_mapping");
  prepare();expMode=true;onsetUs=1300;contactUs=1340;require(expCalOk()&&expPulse(0)==1285&&expPulse(.5f)==1313&&holdPulseUs(1)==1340,"exp_v39_recalibrated");
  prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=500;pilotPwm=90;onsetUs=1300;contactUs=1340;stepU=.6f;
  start(Mode::PILOTO);require(state==State::SETTLE&&servoUs==1285,"exp_v38_oa_recalibrated_starts");
  prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=3000;onsetUs=1300;contactUs=1340;pid.kp=.04f;pid.ki=.25f;
  start(Mode::PID);require(state==State::SETTLE,"exp_v38_pid_recalibrated_starts");
  expMode=false;prepare();state=State::IDLE;motorPwm=0;freeMs=0;brakeMs=500;onsetUs=1300;contactUs=1340;stepU=.25f;
  start(Mode::PILOTO);require(state==State::IDLE,"v36_still_requires_1240_1350");expMode=true;
  {prepare();state=State::IDLE;char c[]="PIDEXP0";command(c);}require(!expMode&&holdUmax==HOLD_U_MAX&&holdUff==0,"exp_off_resets");
  // ===== V4.0 puntos extra: apagados por defecto, acotados y sin tocar lo demas =====
  auto cmd=[](const char *t){char b[64];std::strcpy(b,t);command(b);};
  auto servoWrites=[](){return std::count_if(actions.begin(),actions.end(),[](const std::string &a){return a.rfind("servo:",0)==0;});};
  auto has=[](const char *t){return std::any_of(logs.begin(),logs.end(),[&](const std::string &l){return l.find(t)!=std::string::npos;});};
  require(!absMode&&pidEvery==1&&!regMode&&pertPwm==0&&!extrasOn(),"v40_extras_off_by_default");
  prepare();state=State::IDLE;expMode=false;
  cmd("ABS1");cmd("TS60");cmd("REG1");cmd("PERT120");
  require(!absMode&&pidEvery==1&&!regMode&&pertPwm==0,"v40_extras_require_pidexp");
  cmd("PIDEXP1");cmd("TS50");require(pidEvery==1,"v40_ts_multiple_of_20");
  cmd("TS60");require(pidEvery==3,"v40_ts60");cmd("TS220");require(pidEvery==3,"v40_ts_range");
  cmd("ABSR0.5");cmd("ABSV20");cmd("ABSMS10");cmd("ABSK0.1");require(absThr==1.6f&&absFloorRpm==34&&absRelMs==200&&absKeep==.8f,"v40_abs_ranges");
  cmd("PERT150");cmd("KPB4");require(pertPwm==0&&kpB==0,"v40_pert_gain_ranges");
  cmd("ABS1");cmd("REG1");cmd("PERT120");cmd("KPB0.01");require(absMode&&regMode&&pertPwm==120&&kpB==.01f,"v40_extras_set");
  cmd("PIDEXP0");require(!absMode&&pidEvery==1&&!regMode&&pertPwm==0&&!expMode,"v40_pidexp0_resets_extras");
  // Antibloqueo, causa DESACELERACION_ESPERA: historia uniforme de 100 ms y 180 ms sin marca.
  prepare(Mode::PID);expMode=absMode=true;lockDet.reset();for(int i=0;i<9;++i)lockDet.push(100000);
  sensor.period=100000;sensor.last=fakeNow-180000;wHeldAt=sensor.last;controlTick(.02f,0);
  require(state==State::ACTIVE&&absReleasing&&absCount==1&&servoUs==expPrepos()&&u==0,"v40_abs_release_on_slow_mark");
  require(has("ANTIBLOQUEO_LIBERA")&&has("DESACELERACION_ESPERA"),"v40_abs_logged");
  {const size_t before=actions.size();fakeNow+=20000;controlTick(.02f,0);require(absReleasing&&absCount==1&&u==0,"v40_abs_holds_release");(void)before;}
  fakeNow+=200000;sensor.count=2;sensor.last=fakeNow;sensor.period=230000;wHeldAt=sensor.last;controlTick(.02f,0);
  require(!absReleasing&&has("ANTIBLOQUEO_REAPLICA")&&absCount==1,"v40_abs_reapply_once_per_interval");
  // Antibloqueo, causa VELOCIDAD_BAJA: ~35,7 rpm estables y un intervalo de 225 ms (33 rpm < 34).
  prepare(Mode::PID);expMode=absMode=true;lockDet.reset();for(int i=0;i<9;++i)lockDet.push(210000);
  sensor.period=210000;sensor.last=fakeNow;sensor.count=1;fakeNow+=225000;sensor.count=2;sensor.last=fakeNow;sensor.period=225000;wHeldAt=sensor.last;
  controlTick(.02f,0);require(state==State::ACTIVE&&absCount==1&&has("VELOCIDAD_BAJA"),"v40_abs_speed_floor");
  // Marcas desiguales a velocidad constante: no dispara.
  prepare(Mode::PID);expMode=absMode=true;lockDet.reset();
  {const uint32_t g[8]={85,105,110,102,106,115,103,105};for(int r=0;r<2;++r)for(int i=0;i<8;++i)lockDet.push(g[i]*1000);
   sensor.last=fakeNow;fakeNow+=85000;sensor.count=2;sensor.last=fakeNow;sensor.period=85000;wHeldAt=sensor.last;controlTick(.02f,0);}
  require(state==State::ACTIVE&&absCount==0,"v40_abs_ignores_mark_geometry");
  // Con ABS1 el corte por baja velocidad baja a 20 rpm; sin ABS sigue en 30 (prueba low_speed_blockage).
  prepare(Mode::PID);expMode=absMode=true;sensor.period=260000;controlTick(.02f,0);require(state==State::ACTIVE,"v40_abs_min_rpm_20");
  prepare(Mode::PID);expMode=true;absMode=false;sensor.period=260000;controlTick(.02f,0);stopped("v40_no_abs_min_rpm_30");
  // Perturbacion: cambia el PWM esperado solo cuando se aplica.
  prepare(Mode::PID);expMode=true;pertPwm=125;pertMs=300;pertDone=false;activeSinceUs=fakeNow-300000;controlTick(.02f,0);
  require(state==State::ACTIVE&&motorPwm==125&&pertDone&&has("PERTURBACION"),"v40_perturbation_applied");
  fakeNow+=20000;controlTick(.02f,0);require(state==State::ACTIVE,"v40_perturbation_no_false_alarm");
  prepare(Mode::PID);expMode=true;pertPwm=0;motorPwm=125;controlTick(.02f,0);require(state==State::IDLE&&motorPwm==0,"v40_pwm_change_still_alarms");
  pertPwm=0;
  // Periodo de muestreo: con TS60 el servo solo se actualiza cada 3 ticks.
  prepare(Mode::PID);expMode=true;pidEvery=3;pidTick=0;actions.clear();
  for(int k=0;k<6;++k){fakeNow+=20000;sensor.last=fakeNow-1000;wHeldAt=sensor.last;controlTick(.02f,0);}
  require(state==State::ACTIVE&&servoWrites()==2,"v40_ts_decimation");
  prepare(Mode::PID);expMode=true;pidEvery=1;pidTick=0;actions.clear();
  for(int k=0;k<6;++k){fakeNow+=20000;sensor.last=fakeNow-1000;wHeldAt=sensor.last;controlTick(.02f,0);}
  require(servoWrites()==6,"v40_ts20_every_tick");
  // Regiones: usa el juego BAJA bajo WREG y restaura KP/KI/KD del usuario al terminar.
  prepare(Mode::PID);expMode=regMode=true;kpB=.01f;kiB=.02f;kdB=0;kpA=pid.kp;kiA=pid.ki;kdA=pid.kd;gainsSaved=true;regSplitRpm=100;
  controlTick(.02f,0);require(pid.kp==.01f&&pid.ki==.02f&&regLow&&has("REGION"),"v40_regions_low_set");
  normalStop("TEST");require(pid.kp==.1f&&pid.ki==0&&!gainsSaved,"v40_regions_restore_gains");
  require(has("EXTRAS_FIN"),"v40_extras_summary");
  regMode=false;expMode=false;pidEvery=1;
  std::cout<<"PASS: motor_before_release stop_commands servo_failure_cuts_motor motor_pwm_failure sensor_loss_without_hasPulse overspeed low_speed_blockage sensor_gap rejected_pulse invalid_period timeout_spacing timeout_before timeout_at pid_hold_between_marks cross_state_interval_excluded complete_interval_update pid_used_speed_logged unvalidated_pid_locked pid_saturation pid_antiwindup pid_invalid_dt exp_pidexp(default_off ranges pwm80..110 hold_only mapping reset) v40_extras(off_by_default ranges abs_release abs_floor abs_geometry abs_min_rpm perturbation ts_decimation regions)\n";
}catch(const std::exception &e){std::cerr<<"FAIL: "<<e.what()<<'\n';return 1;}}
