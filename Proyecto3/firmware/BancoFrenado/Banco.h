#pragma once
#include <Arduino.h>
#include <Preferences.h>
#include <driver/ledc.h>
#include <esp_timer.h>
#include <cstdarg>
#include <atomic>
#include <ctype.h>
#include "ControlCore.h"
#if !defined(CONFIG_IDF_TARGET_ESP32S3)
#error "Selecciona ESP32S3 Dev Module"
#endif
#if ARDUINO_USB_MODE!=1 || ARDUINO_USB_CDC_ON_BOOT!=1
#error "USB Mode Hardware CDC and JTAG; USB CDC On Boot Enabled"
#endif

constexpr int SENSOR=8,SERVO=7,ENA=4,IN1=5,IN2=6;
constexpr ledc_mode_t PWM_MODE=LEDC_LOW_SPEED_MODE;
constexpr ledc_channel_t MOTOR_CH=LEDC_CHANNEL_0,SERVO_CH=LEDC_CHANNEL_2;
constexpr uint32_t TS_US=20000;
constexpr float TWO_PI_F=6.28318530718f;
struct LogMessage {char text[512];bool experiment=false;};
QueueHandle_t logQueue=nullptr;
std::atomic<uint32_t> logLost{0},usbLost{0};
bool ready=false,servoOn=false;
int servoUs=0,motorPwm=0,freeUs=0,contactUs=0,onsetUs=0;
uint32_t manualSince=0,servoSince=0;
uint32_t ppr=1;
float stepU=.25f,targetRpm=80,refW=0,u=0;
control::PID pid;
// V3.6 MOTOR SOSTENIDO: con el motor cortado la caja reductora detiene la rueda en
// ~0,15 s (estimacion por ajuste de desplazamientos, no medicion directa). En este modo el motor queda con PWM constante
// (MPWM) durante el frenado y el freno trabaja contra el; el enunciado permite
// "reducir o desconectar" la alimentacion. Solo aplica con LIBRE0 en PILOTO/OA y PID.
bool holdMode=false,holdRun=false;
float holdRampS=1.5f,holdFloorRpm=30;
constexpr float HOLD_U_MAX=.75f;               // maximo verificado (1305 us)
constexpr uint32_t HOLD_MAX_MS=3000; // limite provisional; no protege corriente
uint32_t motorSinceUs=0,activeSinceUs=0,pidCycles=0;
// V3.7/V3.8 PID EXPERIMENTAL (PIDEXP1). Solo afecta al PID con motor sostenido (SOSTEN1).
// Permite: MPWM80..110, mapa continuo u: I-15 -> P (V3.9), UMAX0.25..1.0,
// UFF (freno inicial/integral precargado) y omitir intervalos sucios sin abortar.
// Ver documentacion/ensayos/Procedimiento_PID_EXP.md (hallazgos y plan de corridas).
bool expMode=false;
float holdUmax=HOLD_U_MAX,holdUff=0;
constexpr float EXP_U_MAX=1.0f;                // V3.8: u=1 -> P calibrado (contacto firme)
constexpr int EXP_PWM_MIN=80,EXP_PWM_MAX=110;
float expSumE2=0,expMaxE=0,expSumU=0;uint32_t expN=0,expSat=0,expSkipDirty=0;bool expSummaryDone=true;
// ===================== V4.0 PUNTOS EXTRA (enunciado, seccion 4) =====================
// Todos APAGADOS al encender y solo disponibles con PIDEXP1 + SOSTEN1. Con todos apagados
// el firmware se comporta exactamente como V3.9 (verificado por regresion).
//  1) ABS1  antibloqueo simplificado: detecta desaceleracion anormal y libera el freno.
//  2) TSxx  periodo de muestreo del PID (20..200 ms); servo y lazo siguen a 20 ms.
//  3) REG1  control por regiones: ganancias KPB/KIB/KDB cuando la referencia < WREG.
//  4) PERT  perturbacion reproducible: escalon del PWM del motor a los PERTMS ms.
//  (5: identificacion semiautomatica = scripts/python/identificar_auto.py + capturar_lote.py)
bool absMode=false;float absThr=1.6f,absKeep=.8f,absFloorRpm=34;uint32_t absRelMs=200;
control::LockDetector lockDet;bool absArmed=true,absReleasing=false;uint32_t absUntilUs=0;unsigned absCount=0;float absOaScale=1;
unsigned pidEvery=1;uint32_t pidTick=0;float pidDtAcc=0;
bool regMode=false,regLow=false,gainsSaved=false;float regSplitRpm=55,kpB=0,kiB=0,kdB=0,kpA=0,kiA=0,kdA=0;unsigned regSwitches=0;
int pertPwm=0,holdPwmNow=0;uint32_t pertMs=2000;bool pertDone=false;
bool extrasOn(){return expMode&&(absMode||pidEvery>1||regMode||pertPwm);}
float wHeld=0;uint32_t wHeldAt=0,holdRejected=0;unsigned holdSkipped=0;
// Legacy V2 commissioning modes remain; sustained braking has separate guards.
float pilotRpm=100; bool autoRpm=true;
constexpr float RPM_MIN=30, RPM_MAX=120; // provisional bench limits, not certified safety limits
// V3.5: conservative commissioning limits for this bench, not hardware safety ratings.
constexpr int PWM_MAX_COMMISSION=160;
constexpr int KICK_MAX_COMMISSION=200;
int pilotPwm=110,kickPwm=110;
constexpr int PREPOSITION_US=1225;
uint32_t kickMs=500;
uint32_t effectiveKickMs(){return kickPwm>PWM_MAX_COMMISSION ? min(kickMs, uint32_t(200)) : kickMs;}
// PID candidate is intentionally locked until coast/plant identification is reviewed.
constexpr bool PID_PHYSICAL_ENABLED=false; // abrir solo tras identificacion y revision experimental
constexpr float PID_RAMP_S=.25f;
constexpr float PID_BASE=.25f, PID_MAX_U=.50f;
control::LimitedPID trialPID;
unsigned pidUpdates=0;
uint32_t pidCut=0, pidFeedbackAt=0;
uint32_t pidLastPulse=0,pidLastAt=0,pidStartUs=0,freeStartUs=0;
float pidStartW=0;
unsigned freeIntervals=0;
constexpr uint32_t PID_STALE_US=250000;
uint32_t freeMs=100,brakeMs=3000,runSinceUs=0,pilotLastPulse=0,pilotLastGap=0;
uint8_t overSpeed=0;
control::Stability stability;
control::PeriodWindow periodWindow;
unsigned badWindows=0;
float windowRpm=0;
uint32_t windowAt=0;
bool windowGood=false;
void resetWindow(){periodWindow.reset(ppr);stability.reset();badWindows=0;windowRpm=0;windowAt=0;windowGood=false;}
enum class Mode {NONE,K,OA,PID,COAST,PILOTO,TESTFRENO,TESTMOTOR};
enum class State {IDLE,SETTLE,KICK,WARM,FREE,ACTIVE,RELEASE};
Mode mode=Mode::NONE;State state=State::IDLE;
uint32_t stateSince=0,runSince=0,nextTick=0,lastTick=0,missedTicks=0,maxLate=0;
float initialW=0;
uint32_t loggedPulse=0,rowSequence=0;
portMUX_TYPE sensorMux=portMUX_INITIALIZER_UNLOCKED;
struct SensorData {
  uint32_t count=0,last=0,period=0,changed=0,sampled=0,rawEdges=0,rejected=0,gaps=0;
  uint32_t shortRaw=0,minHigh=0,minLow=0;
  bool haveRawWidth=false;
  int raw=HIGH,stable=HIGH;
  bool hasPulse=false,hasPeriod=false,armed=false;
};
SensorData sensor;
uint32_t minInterval=100000;
esp_timer_handle_t sensorTimer=nullptr;
struct Measurement {SensorData s;uint32_t age=0,timeout=0,observedAt=0;float w=0;bool valid=false,bound=false;};

void logf(const char *fmt,...) {
  if(!logQueue)return;
  LogMessage msg;va_list args;va_start(args,fmt);int n=vsnprintf(msg.text,sizeof(msg.text),fmt,args);va_end(args);
  if(n<0||size_t(n)>=sizeof(msg.text)){++logLost;return;}
  // Mode is selected before INICIO and cleared only after FIN is queued.
  msg.experiment=mode!=Mode::NONE;
  if(xQueueSend(logQueue,&msg,0)!=pdTRUE)++logLost;
}
void loggerTask(void*) {
  // CDC has a 256-byte ring in this core: a whole log message need not fit.
  // All waits stay in this low-priority task; logf keeps its zero-wait enqueue.
  constexpr size_t USB_CHUNK=64;
  constexpr uint32_t USB_MESSAGE_TIMEOUT_MS=250;
  Serial.setTxTimeoutMs(5); // bound a driver lock/write, not the control period
  auto usbWriteAll=[&](const char *text,size_t length) {
    size_t offset=0;
    const uint32_t since=millis();
    while(offset<length) {
      if(!Serial)return false; // never feed the driver's disconnected FIFO
      const int available=Serial.availableForWrite();
      if(available>0) {
        const size_t chunk=min(length-offset,min(size_t(available),USB_CHUNK));
        const size_t written=Serial.write((const uint8_t*)text+offset,chunk);
        // Retain the unsent suffix after a partial or zero-length write.
        offset+=min(written,chunk);
      }
      // Give the USB ISR/host a frame to drain, including between messages.
      delay(1);
      if(offset==length)return true;
      if(uint32_t(millis()-since)>=USB_MESSAGE_TIMEOUT_MS)return false;
    }
    return true;
  };
  uint32_t reported=0;
  bool resync=false;
  LogMessage msg;
  for(;;)if(xQueueReceive(logQueue,&msg,portMAX_DELAY)==pdTRUE) {
    size_t n=strlen(msg.text);
    if(Serial0.write((const uint8_t*)msg.text,n)!=n)++logLost;
    if(!Serial) {
      // One frame permits a new CDC connection to complete its handshake.
      delay(1);
      if(!Serial) {
        // USB is optional when logging by UART. Do not wait indefinitely.
        if(msg.experiment){++usbLost;resync=true;}
        continue;
      }
    }
    const uint32_t lost=usbLost.load();
    if(lost!=reported || resync) {
      char warning[80];
      const int size=snprintf(warning,sizeof(warning),"%s# LOG_USB_PERDIDO total=%lu\n",resync?"\n":"",(unsigned long)lost);
      // Send the warning separately; never require warning+payload to fit.
      if(!usbWriteAll(warning,size_t(size))) {
        ++usbLost;resync=true;continue;
      }
      reported=lost;resync=false;
    }
    if(!usbWriteAll(msg.text,n)) {
      // Count real timeout/disconnection losses, including status messages.
      // A newline before the next warning isolates any truncated prefix.
      ++usbLost;resync=true;
    }
  }
}
const char *modeName() {
  switch(mode){case Mode::TESTFRENO:return "TESTFRENO";case Mode::TESTMOTOR:return "TESTMOTOR";case Mode::PILOTO:return "PILOTO";case Mode::K:return "K";case Mode::OA:return "OA";case Mode::PID:return "PID";case Mode::COAST:return "COAST";default:return "NONE";}
}
const char *stateName() {
  switch(state){case State::FREE:return "FREE";case State::SETTLE:return "SETTLE";case State::KICK:return "KICK";case State::WARM:return "WARM";case State::ACTIVE:return "ACTIVE";case State::RELEASE:return "RELEASE";default:return "IDLE";}
}
bool setMotor(int pwm) {
  pwm=constrain(pwm,0,255);
  if(!ready && pwm)return false;
  // At zero: disable first, then both directions LOW (coast).
  if(pwm) {digitalWrite(IN2,LOW);digitalWrite(IN1,HIGH);}
  esp_err_t e=ledc_set_duty_and_update(PWM_MODE,MOTOR_CH,pwm,0);
  if(!pwm){digitalWrite(IN1,LOW);digitalWrite(IN2,LOW);}
  if(e!=ESP_OK) {ledc_stop(PWM_MODE,MOTOR_CH,0);digitalWrite(IN1,LOW);digitalWrite(IN2,LOW);ready=false;motorPwm=0;logf("# ERROR_PWM_MOTOR:%d\n",e);return false;}
  if(pwm && !motorPwm)motorSinceUs=micros();
  motorPwm=pwm;return true;
}
bool setServo(int us) {
  if(!ready||us<1200||us>1800)return false;
  uint32_t duty=(uint32_t(us)*16384UL+10000)/20000;
  esp_err_t e=ledc_set_duty_and_update(PWM_MODE,SERVO_CH,duty,0);
  if(e!=ESP_OK) {setMotor(0);ledc_stop(PWM_MODE,SERVO_CH,0);ready=false;servoOn=false;logf("# ERROR_PWM_SERVO:%d\n",e);return false;}
  if(!servoOn)servoSince=millis();servoOn=true;servoUs=us;return true;
}
void servoOff() {
  if(ledc_set_duty_and_update(PWM_MODE,SERVO_CH,0,0)!=ESP_OK){setMotor(0);ledc_stop(PWM_MODE,SERVO_CH,0);ready=false;}
  servoOn=false;servoUs=0;
}
void pidSummary(const char *reason){
  if(expSummaryDone)return;
  expSummaryDone=true;
  float rmse=expN?sqrtf(expSumE2/expN):NAN;
  logf("# PID_RESULTADO ciclos=%lu actualizaciones=%u omitidas=%u sucios_omitidos=%lu razon=%s\n",(unsigned long)pidCycles,pidUpdates,holdSkipped,(unsigned long)expSkipDirty,reason);
  logf("# PID_METRICAS exp=%d n=%lu rmse_rpm=%.2f max_err_rpm=%.2f u_media=%.3f saturado_pct=%.1f kp=%.4f ki=%.4f kd=%.4f uff=%.2f umax=%.2f mpwm=%d\n",
    expMode,(unsigned long)expN,rmse,expMaxE,expN?expSumU/expN:NAN,expN?100.0f*expSat/expN:NAN,gainsSaved?kpA:pid.kp,gainsSaved?kiA:pid.ki,gainsSaved?kdA:pid.kd,holdUff,holdUmax,pilotPwm);   // con REG1: ganancias del usuario (juego ALTA)
}
void extrasEnd(const char *why){
  if(holdRun&&extrasOn()&&(mode==Mode::PID||mode==Mode::PILOTO))
    logf("# EXTRAS_FIN modo=%s razon=%s antibloqueo=%d activaciones=%u ts_pid_ms=%u regiones=%d cambios_region=%u perturbacion=%d aplicada=%d\n",
      modeName(),why,absMode,absCount,pidEvery*20,regMode,regSwitches,pertPwm,pertDone);
  if(gainsSaved){pid.kp=kpA;pid.ki=kiA;pid.kd=kdA;gainsSaved=false;}   // KP/KI/KD del usuario intactos
  absReleasing=false;
}
void emergency(const char *why) {
  const bool summary=mode==Mode::PID&&holdRun&&expN;   // se decide antes de cambiar el modo
  if(ready)setMotor(0);
  else{ledc_stop(PWM_MODE,MOTOR_CH,0);digitalWrite(IN1,LOW);digitalWrite(IN2,LOW);motorPwm=0;}
  if(summary)pidSummary(why);                             // primero se corta el motor, luego se registra
  extrasEnd(why);
  servoOff();state=State::IDLE;mode=Mode::NONE;u=0;
  logf("# PARADA:%s; PWM0, no corta alimentacion fisica\n",why);
}
bool calibrated() {return freeUs>=1200&&freeUs<=1800&&contactUs>=1200&&contactUs<=1800&&abs(contactUs-freeUs)>=20&&abs(contactUs-freeUs)<=400;}
// V3.8/V3.9 PIDEXP1: u se mapea sobre la calibracion real: u=0 -> I-15 (preposicion),
// u=1 -> P (contacto firme), sin saltos. Sin PIDEXP1 sigue 1240+86u.
bool expCalOk(){return calibrated()&&freeUs<contactUs&&control::onsetValid(freeUs,onsetUs,contactUs)&&contactUs-onsetUs>=10;}
int expPrepos(){return max(freeUs,onsetUs-15);}
// V3.9: mapa CONTINUO desde la preposicion (I-15) hasta P. En V3.8 habia un salto de
// 15 us entre u=0 (1225) y u>0 (>=1240): el PID golpeaba la zapata contra la rueda.
int expPulse(float v){if(!std::isfinite(v)||v<=0)return expPrepos();return control::pulse(control::clamp(v,0,1),expPrepos(),contactUs);}
int holdPulseUs(float v){return expMode?expPulse(v):control::heldPulse(v,pid.umax);}
// Antibloqueo: libera el freno (preposicion, sin contacto) durante ABSMS ms y luego lo reaplica
// MODULADO: en PID reduce el integral (x ABSK); en lazo abierto reaplica U x ABSK^n. Asi no vuelve
// a aplicar la misma fuerza que bloqueo la rueda.
void absTrigger(const char *why,float r,uint32_t nowUs){
  ++absCount;absReleasing=true;absUntilUs=nowUs+absRelMs*1000;
  const float before=u;
  if(mode==Mode::PID)pid.integral=control::clamp(pid.integral*absKeep,0,pid.umax);
  else absOaScale*=absKeep;
  u=0;
  if(!setServo(holdPulseUs(0))){emergency("SERVO_ANTIBLOQUEO");return;}
  logf("# ANTIBLOQUEO_LIBERA t_us=%lu causa=%s razon=%.2f umbral=%.2f piso_rpm=%.1f esperado_ms=%.1f u_antes=%.3f integral=%.3f n=%u\n",
    (unsigned long)(nowUs-runSinceUs),why,r,absThr,absFloorRpm,lockDet.expected()/1000.0f,before,pid.integral,absCount);
}
void brake(float command) {if(!std::isfinite(command)){emergency("ACCION_INVALIDA");return;}u=control::clamp(command,0,HOLD_U_MAX);if(!setServo(control::brakePulse(u,freeUs,onsetUs,contactUs)))emergency("SERVO");}
void changeState(State s) {state=s;stateSince=millis();
  if(mode==Mode::PILOTO)logf("# PILOTO_EVENT t_us=%lu estado=%s pwm=%d u=%.4f\n",(unsigned long)(micros()-runSinceUs),stateName(),motorPwm,u);
  if(mode!=Mode::PILOTO)logf("# V3.5_EVENT t_us=%lu estado=%s pwm=%d u=%.4f\n",(unsigned long)(micros()-runSinceUs),stateName(),motorPwm,u);
  logf("# EVENT t_ms=%lu estado=%s modo=%s pwm=%d u=%.4f\n",(unsigned long)(millis()-runSince),stateName(),modeName(),motorPwm,u);}
void normalStop(const char *why) {
  const bool summary=mode==Mode::PID&&holdRun&&expN;
  if(!setMotor(0)){emergency(why);return;}
  if(summary)pidSummary(why);
  extrasEnd(why);
  u=0;
  if(freeUs>=1200&&freeUs<=1800) {if(!setServo(freeUs)){emergency("LIBERAR");return;}changeState(State::RELEASE);}
  else {servoOff();state=State::IDLE;mode=Mode::NONE;}
  logf("# DETENIDO:%s\n",why);
}
void sampleSensor(void*) {
  portENTER_CRITICAL(&sensorMux);
  // Serialize the clock and GPIO snapshot with resetSensor. A timestamp read
  // before locking could precede a concurrent reset's sampled timestamp and
  // turn unsigned subtraction into a false sensor gap (also across rollover).
  uint32_t now=micros();int level=digitalRead(SENSOR);
  if(now-sensor.sampled>3000) {
    ++sensor.gaps;sensor.raw=level;sensor.stable=level;sensor.changed=now;
    sensor.armed=false;sensor.hasPulse=false;sensor.hasPeriod=false;sensor.haveRawWidth=false;
  } else if(level!=sensor.raw){
    uint32_t width=now-sensor.changed;
    if(sensor.haveRawWidth){
      uint32_t &minimum=sensor.raw==HIGH?sensor.minHigh:sensor.minLow;
      if(!minimum||width<minimum)minimum=width;
      if(width<5000)++sensor.shortRaw;
    }
    sensor.haveRawWidth=true;
    sensor.raw=level;sensor.changed=now;if(level==HIGH)++sensor.rawEdges;
  }
  sensor.sampled=now;
  if(now-sensor.changed>=5000) {
    bool changed=sensor.stable!=sensor.raw;sensor.stable=sensor.raw;
    if(sensor.stable==LOW)sensor.armed=true;
    else if(changed&&sensor.armed) {
      sensor.armed=false;uint32_t dt=sensor.changed-sensor.last;
      if(!sensor.hasPulse||dt>=minInterval) {
        if(sensor.hasPulse){sensor.period=dt;sensor.hasPeriod=true;}
        sensor.last=sensor.changed;sensor.hasPulse=true;++sensor.count;
      }else ++sensor.rejected;
    }
  }
  portEXIT_CRITICAL(&sensorMux);
}
Measurement measure() {
  Measurement m;portENTER_CRITICAL(&sensorMux);m.s=sensor;portEXIT_CRITICAL(&sensorMux);
  m.observedAt=micros();m.age=m.s.hasPulse?m.observedAt-m.s.last:0;
  m.timeout=uint32_t(constrain(uint64_t(m.s.period)*3,1500000ULL,10000000ULL));
  m.valid=m.s.hasPeriod&&m.s.period>0&&m.age<=m.timeout;
  if(m.valid) {
    // Beyond the last period this is only an upper bound on average speed,
    // not a fresh observation. Both raw period and bound flag are in CSV.
    uint32_t effective=max(m.s.period,m.age);m.bound=m.age>m.s.period;
    m.w=TWO_PI_F*1000000.0f/(float(ppr)*effective);
  }
  return m;
}
void resetSensor() {
  // Full raw/filter history plus the control-thread revolution estimator.
  // start() calls this with motor=0 before SETTLE; manual use is idle-only.
  portENTER_CRITICAL(&sensorMux);
  sensor=SensorData{};sensor.raw=digitalRead(SENSOR);sensor.stable=sensor.raw;
  sensor.changed=micros();sensor.sampled=sensor.changed;minInterval=100000/ppr;
  portEXIT_CRITICAL(&sensorMux);loggedPulse=0;resetWindow();
}
void status() {
  Measurement m=measure();
  logf("# ESTADO V3.5 listo=%d modo=%s estado=%s pwm=%d servo_us=%d libre=%d contacto=%d calibrado=%d ppr=%lu rpm=%.2f valido=%d\n",ready,modeName(),stateName(),motorPwm,servoUs,freeUs,contactUs,calibrated(),(unsigned long)ppr,m.w*60/TWO_PI_F,m.valid);
  logf("# PILOTO_AJUSTES rpm_obj=%.2f pwm_preparacion=%d libre_ms=%lu freno_ms=%lu\n",pilotRpm,pilotPwm,(unsigned long)freeMs,(unsigned long)brakeMs);
  logf("# V3.5 auto=%d min_rpm=%.0f max_rpm=%.0f inicio_contacto=%d compensado=%d\n",autoRpm,RPM_MIN,RPM_MAX,onsetUs,control::onsetValid(freeUs,onsetUs,contactUs));
  logf("# RPM_DIAG estado=%s rpm_grupo=%.2f grupo_valido=%d grupos_malos=%u\n",stateName(),windowRpm,windowGood,badWindows);
  logf("# INMEDIATO libre0=1 prepos_us=%d freno_us=%d U=%.3f opciones_U=%s PID_exploratorio=0\n",expMode&&holdMode?expPrepos():PREPOSITION_US,expMode&&holdMode?expPulse(stepU):control::immediateBrakePulse(stepU),stepU,expMode&&holdMode?"0..1_sobre_I..P":"0.25/0.50/0.75");
  logf("# ARRANQUE kick_pwm=%d kick_ms=%lu max_pwm_continuo=%d pid_habilitado=%d\n",kickPwm,(unsigned long)effectiveKickMs(),PWM_MAX_COMMISSION,PID_PHYSICAL_ENABLED);
  logf("# V3.6_SOSTEN modo=%d pwm=%d rampa_s=%.3f wmin_rpm=%.2f umax=%.2f\n",holdMode,pilotPwm,holdRampS,holdFloorRpm,HOLD_U_MAX);
  logf("# V4.0_EXTRAS antibloqueo=%d umbral=%.2f piso_rpm=%.1f liberar_ms=%lu conservar_integral=%.2f ts_pid_ms=%u regiones=%d wreg_rpm=%.1f kpb=%.6f kib=%.6f kdb=%.6f perturbacion_pwm=%d perturbacion_ms=%lu\n",
    absMode,absThr,absFloorRpm,(unsigned long)absRelMs,absKeep,pidEvery*20,regMode,regSplitRpm,kpB,kiB,kdB,pertPwm,(unsigned long)pertMs);
  logf("# V3.9_PIDEXP exp=%d umax=%.2f uff=%.2f mpwm_permitido=%d..%d intervalos_sucios=%s calibracion_ok=%d mapa_u0_us=%d mapa_u1_us=%d inicio_contacto_us=%d u_inicio_contacto=%.3f\n",expMode,holdUmax,holdUff,expMode?EXP_PWM_MIN:110,expMode?EXP_PWM_MAX:110,expMode?"omitir":"abortar",expCalOk(),expPrepos(),contactUs,onsetUs,contactUs>expPrepos()?float(onsetUs-expPrepos())/float(contactUs-expPrepos()):NAN);
  logf("# AJUSTES kp=%.6f ki=%.6f kd=%.6f ref_rpm=%.2f U=%.3f atrasos=%lu max_us=%lu log_perdido=%lu huecos_sensor=%lu\n",pid.kp,pid.ki,pid.kd,targetRpm,stepU,(unsigned long)missedTicks,(unsigned long)maxLate,(unsigned long)logLost.load(),(unsigned long)m.s.gaps);
}
bool saveCalibration() {
  Preferences prefs;if(!prefs.begin("banco_freno",false))return false;
  bool ok=prefs.putInt("libre",freeUs)==4&&prefs.putInt("contacto",contactUs)==4&&prefs.putInt("inicio",onsetUs)==4;
  prefs.end();resetSensor();return ok;
}
void start(Mode wanted) {
  if(wanted==Mode::PID&&!PID_PHYSICAL_ENABLED&&!(holdMode&&expMode)){logf("# PID_BLOQUEADO: usar SOSTEN1 + PIDEXP1 (experimental); PID sin SOSTEN sigue bloqueado\n");return;}
  if(holdMode && (wanted==Mode::PID||wanted==Mode::PILOTO) && (freeMs!=0||ppr!=8||kickPwm!=110||brakeMs>HOLD_MAX_MS||holdFloorRpm<30||(expMode?(pilotPwm<EXP_PWM_MIN||pilotPwm>EXP_PWM_MAX):pilotPwm!=110))){logf("# SOSTEN_BLOQUEADO: LIBRE0 PPR8 KICK110 FRENO<=3000 WMIN>=30; MPWM110 (con PIDEXP1: MPWM80..110 en OA y PID)\n");return;}
  if(wanted==Mode::PID && holdMode && expMode && regMode && (kpB<=0||kpB>3||kiB>3||kdB>.5f)){logf("# REGIONES_BLOQUEADO: requiere 0<KPB<=3 KIB<=3 KDB<=.5\n");return;}
  if(wanted==Mode::PID && holdMode && (freeMs!=0 || (expMode ? !expCalOk() : (freeUs!=1200 || onsetUs!=1240 || contactUs!=1350)) || ppr!=8 || pid.kp<=0 || pid.kp>3 || pid.ki>3 || pid.kd>.5f || brakeMs<uint32_t(holdRampS*1000)+500)){logf("# PID_SOSTENIDO_BLOQUEADO: requiere calibracion %s, PPR8 LIBRE0 0<KP<=3 KI<=3 KD<=.5 FRENO>=RAMPA+500ms\n",expMode?"L<I<P (calibracion_ok=1 en ?)":"1200/1240/1350");return;}
  if(wanted==Mode::PID && !holdMode && (!PID_PHYSICAL_ENABLED || freeMs!=0 || freeUs!=1200 || onsetUs!=1240 || contactUs!=1350 || ppr!=8 || pilotPwm!=110 || kickPwm!=110 || kickMs!=500 || brakeMs!=1000 || pid.kp<=0 || pid.kp>.1f || pid.ki>.05f || pid.kd>.005f)){logf("# PID_BLOQUEADO: requiere calibracion1200/1240/1350 PPR8 MPWM110 KICK110 KICKMS500 LIBRE0 FRENO1000 0<KP<=.1 KI<=.05 KD<=.005\n");return;}
  if(!ready||state!=State::IDLE||!freeUs||(wanted!=Mode::K&&!calibrated())) {logf("# BLOQUEADO: necesita reposo y L; PILOTO tambien P. ?:estado\n");return;}
  if(wanted!=Mode::TESTFRENO && kickPwm>PWM_MAX_COMMISSION && (wanted!=Mode::TESTMOTOR || ppr!=8)){logf("# BLOQUEADO: KICK alto solo TESTMOTOR con PPR8\n");return;}
  const bool immediate=(wanted==Mode::PILOTO || wanted==Mode::PID) && freeMs==0;
  if(freeMs==0 && wanted==Mode::COAST){logf("# BLOQUEADO: COAST requiere LIBRE100..5000\n");return;}
  if(immediate && wanted==Mode::PILOTO && (expMode&&holdMode ? (!expCalOk()||ppr!=8||stepU<=0||stepU>1) : (freeUs!=1200 || onsetUs!=1240 || contactUs!=1350 || ppr!=8 || (!holdMode && (pilotPwm!=110 || kickPwm!=110)) || control::immediateBrakePulse(stepU)==0))){
    logf("# BLOQUEADO: LIBRE0 requiere L1200 I1240 P1350 PPR8 U0.25/0.50/0.75 (sin SOSTEN1 tambien MPWM110 KICK110). Con PIDEXP1+SOSTEN1: L<I<P calibrados y U0..1\n");return;
  }
  if(!setMotor(0)||!setServo(immediate?(expMode&&holdMode?expPrepos():PREPOSITION_US):freeUs)){emergency("LIBERAR");return;}
  resetSensor();pid.reset(0);u=0;refW=0;mode=wanted;runSince=millis();runSinceUs=micros();missedTicks=0;maxLate=0;
  resetWindow();pilotLastPulse=0;pilotLastGap=0;overSpeed=0;freeIntervals=0;pidLastPulse=0;pidLastAt=0;pidStartUs=0;freeStartUs=0;pidStartW=0;pidUpdates=0;pidCut=0;pidFeedbackAt=0;
  rowSequence=0;pidCycles=0;activeSinceUs=0;holdRun=false;wHeld=0;wHeldAt=0;holdRejected=0;holdSkipped=0;
  lockDet.reset();absArmed=true;absReleasing=false;absUntilUs=0;absCount=0;absOaScale=1;pidTick=0;pidDtAcc=0;
  regLow=false;regSwitches=0;gainsSaved=false;pertDone=false;holdPwmNow=pilotPwm;
  logf("# V3.5_CONFIG modo=%s auto=%d inicio_contacto=%d limite_rpm=%.0f..%.0f\n",modeName(),autoRpm,onsetUs,RPM_MIN,RPM_MAX);
  logf("# PILOTO_CONFIG rpm_obj=%.2f tolerancia_rpm=5 pwm_preparacion=%d U=%.4f libre_ms=%lu freno_ms=%lu ppr=%lu\n",pilotRpm,pilotPwm,stepU,(unsigned long)freeMs,(unsigned long)brakeMs,(unsigned long)ppr);
  if(wanted==Mode::PID&&!holdMode)logf("# PID_EXPLORATORIO kp=%.6f ki=%.6f kd=%.6f base=.25 max=.50 rampa_s=.25; sin planta identificada\n",pid.kp,pid.ki,pid.kd);
  if(wanted==Mode::PID&&holdMode)logf("# PID_EXP kp=%.6f ki=%.6f kd=%.6f umax=%.2f uff=%.2f mapa_us=%d..%d prepos_us=%d\n",pid.kp,pid.ki,pid.kd,holdUmax,holdUff,expPulse(1e-6f),expPulse(holdUmax),expPrepos());
  if(immediate && wanted==Mode::PILOTO)logf("# INMEDIATO prepos_us=%d freno_us=%d; U nominal, no fuerza medida\n",expMode&&holdMode?expPrepos():PREPOSITION_US,expMode&&holdMode?expPulse(stepU):control::immediateBrakePulse(stepU));
  logf("# ESTIMADOR grupos_no_solapados=%lu tolerancia_periodo_pct=35 grupos_estables=3; CSV conserva periodo bruto\n",(unsigned long)ppr);
  logf("# ARRANQUE kick_pwm=%d kick_ms=%lu max_pwm_continuo=%d\n",kickPwm,(unsigned long)effectiveKickMs(),PWM_MAX_COMMISSION);
  const bool holdPlanned=holdMode&&freeMs==0&&(wanted==Mode::PID||wanted==Mode::PILOTO);
  logf("# V3.6_SOSTEN activo=%d pwm_sostenido=%d rampa_s=%.3f wmin_rpm=%.2f umax=%.2f\n",holdPlanned,holdPlanned?pilotPwm:0,holdRampS,holdFloorRpm,HOLD_U_MAX);
  if(holdPlanned&&extrasOn())logf("# V4.0_EXTRAS antibloqueo=%d umbral=%.2f piso_rpm=%.1f liberar_ms=%lu conservar_integral=%.2f ts_pid_ms=%u regiones=%d wreg_rpm=%.1f kpb=%.6f kib=%.6f kdb=%.6f perturbacion_pwm=%d perturbacion_ms=%lu\n",
    absMode,absThr,absFloorRpm,(unsigned long)absRelMs,absKeep,pidEvery*20,regMode,regSplitRpm,kpB,kiB,kdB,pertPwm,(unsigned long)pertMs);
  logf("# INICIO modo=%s PPR=%lu secuencias=1; motor %s durante frenado\n",modeName(),(unsigned long)ppr,holdPlanned?"SOSTENIDO":"deshabilitado");
  logf("t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr\n");
  changeState(State::SETTLE);
}
void controlTick(float dt,uint32_t late) {
  Measurement m=measure();uint32_t elapsed=millis()-stateSince;
  if(!ready){if(state!=State::IDLE)emergency("PERIFERICOS");return;}
  if(state!=State::IDLE&&state!=State::RELEASE&&millis()-runSince>=15000){normalStop("TIEMPO_TOTAL_15S");return;}
  if(motorPwm){
    const char *fault=control::poweredFault(m.s.hasPulse,m.s.hasPeriod,m.s.period,m.age,
      uint32_t(m.observedAt-motorSinceUs),m.s.gaps!=pilotLastGap,m.s.rejected!=0,
      ppr,holdRun&&state==State::ACTIVE,(expMode&&absMode&&holdRun)?20.0f:30.0f);   // V4.0: 20 rpm solo con antibloqueo
    if(fault){normalStop(fault);return;}
  }
  if(state==State::RELEASE&&motorPwm!=0){
    if(!setMotor(0)){emergency("CORTE_MOTOR");return;}
    logf("# CORTE_MOTOR_FIN t_us=%lu pwm=0\n",(unsigned long)(micros()-runSinceUs));
  }
  // Inspect fresh raw periods during BOTH powered stages. No averaging of
  // overspeed readings and no use of retained/absence-derived speed.
  if(state==State::KICK||state==State::WARM){
    if(m.s.rejected){normalStop("PULSO_RECHAZADO_CON_MOTOR_ACTIVO");return;}
    if(m.s.gaps!=pilotLastGap){normalStop("HUECO_SENSOR_CON_MOTOR_ACTIVO");return;}
    if(m.s.count!=pilotLastPulse){
      uint32_t difference=m.s.count-pilotLastPulse;pilotLastPulse=m.s.count;
      if(difference!=1){normalStop("PULSOS_NO_PROCESADOS_CON_MOTOR_ACTIVO");return;}
      bool observed=m.s.hasPeriod&&m.s.period>0;
      if(observed&&m.valid&&!m.bound)lockDet.push(m.s.period);else lockDet.reset();   // historia para el antibloqueo (no cambia nada mas)
      float rpm=observed?60000000.0f/(float(ppr)*m.s.period):0;
      overSpeed=observed&&rpm>RPM_MAX?min(int(overSpeed)+1,2):0;
      if(overSpeed>=1){normalStop("LIMITE_RPM_SUPERADO");return;}
      if(observed&&m.valid&&!m.bound){
        // The raw guard above is never replaced by this average.
        if(rpm>RPM_MAX){stability.reset();windowGood=false;}
        if(periodWindow.add(m.s.period)){
          windowRpm=periodWindow.rpm();windowAt=m.s.last;
          bool quality=periodWindow.quality();
          bool rawSafe=periodWindow.rawWithinLimit(RPM_MAX);
          windowGood=quality&&rawSafe&&windowRpm>=RPM_MIN&&windowRpm<=RPM_MAX&&(autoRpm||fabsf(windowRpm-pilotRpm)<=5);
          logf("# RPM_GRUPO t_us=%lu pulsos=%lu rpm=%.2f min_us=%lu max_us=%lu calidad=%d bruto_seguro=%d valido=%d flancos=%lu cortos=%lu min_high_us=%lu min_low_us=%lu\n",
            (unsigned long)(m.s.last-runSinceUs),(unsigned long)m.s.count,windowRpm,(unsigned long)periodWindow.lo,(unsigned long)periodWindow.hi,quality,rawSafe,windowGood,(unsigned long)m.s.rawEdges,(unsigned long)m.s.shortRaw,(unsigned long)m.s.minHigh,(unsigned long)m.s.minLow);
          periodWindow.reset(ppr);
          if(windowRpm>RPM_MAX){normalStop("LIMITE_RPM_GRUPO");return;}
          if(state==State::WARM){
            stability.add(windowRpm,windowGood);
            if(!quality||!rawSafe)++badWindows;else badWindows=0;
            if(badWindows>=3){normalStop("PERIODOS_IRREGULARES_REVISAR_SENSOR");return;}
          }
        }
      }else if(m.s.hasPeriod){resetWindow();}

    }
  }
  if(state==State::SETTLE&&elapsed>=500){
    if(mode==Mode::TESTFRENO){
      if(motorPwm!=0){emergency("MOTOR_ACTIVO");return;}
      brake(stepU);if(state==State::SETTLE)changeState(State::ACTIVE);
    }else if(setMotor(kickPwm)) {pilotLastGap=m.s.gaps;pilotLastPulse=m.s.count;resetWindow();changeState(State::KICK);}else emergency("MOTOR");
  }
  else if(state==State::KICK&&elapsed>=effectiveKickMs()){if(setMotor(pilotPwm)){resetWindow();changeState(State::WARM);}else emergency("MOTOR");}
  else if(state==State::WARM) {
    // A stale interval cannot authorize starting FREE. Allow variable spacing
    // while collecting a group, but invalidate stability on extended silence.
    if(!m.valid||m.age>250000){stability.reset();windowGood=false;periodWindow.reset(ppr);}
    if(kickPwm>PWM_MAX_COMMISSION && elapsed>=500 && (!m.valid || m.age>250000))normalStop("ARRANQUE_ALTO_SIN_PULSOS_VALIDOS");
    else if(elapsed>=3500&&!m.valid)normalStop("SIN_DOS_PULSOS_EN_ARRANQUE");
    else if(elapsed>=5000&&stability.stable()&&windowGood&&m.valid&&!m.bound&&uint32_t(m.observedAt-windowAt)<=uint32_t(60000000.0f/windowRpm)+250000) {
      initialW=windowRpm*TWO_PI_F/60;refW=0;
      logf("# RPM_INICIAL=%.2f modo=%s\n",initialW*60/TWO_PI_F,modeName());
      const bool holdNow=holdMode&&freeMs==0&&(mode==Mode::PID||mode==Mode::PILOTO);
      if(!holdNow&&!setMotor(0)){emergency("CORTE_MOTOR");return;}
      holdRun=holdNow;
      if(holdNow&&mode==Mode::PID){
        // Pulsos crudos cortos ya los descarta el filtro de 5 ms: no abortan.
        if(m.s.rejected||m.s.gaps!=pilotLastGap){normalStop("PID_SENSOR_RUIDOSO");return;}
        pidStartUs=micros();activeSinceUs=pidStartUs;pidFeedbackAt=pidStartUs;pidLastPulse=m.s.count;holdRejected=m.s.rejected;
        pidStartW=initialW;refW=initialW;wHeld=TWO_PI_F*1000000.0f/(float(ppr)*m.s.period);wHeldAt=m.s.last;
        pid.umax=expMode?holdUmax:HOLD_U_MAX;pid.reset(wHeld);u=0;if(expMode&&holdUff>0){pid.integral=control::clamp(holdUff,0,pid.umax);u=pid.integral;}
        expSumE2=0;expMaxE=0;expSumU=0;expN=0;expSat=0;expSkipDirty=0;expSummaryDone=false;
        if(expMode&&regMode){kpA=pid.kp;kiA=pid.ki;kdA=pid.kd;gainsSaved=true;}   // juego ALTA = KP/KI/KD; se restauran al terminar
        if(!setServo(holdPulseUs(u))){emergency("SERVO_PID");return;}
        logf("# FRENO_SOSTENIDO t_us=%lu pwm=%d\n",(unsigned long)(pidStartUs-runSinceUs),motorPwm);
        logf("# PID_SOSTENIDO_INICIO t_us=%lu w0=%.4f wmin=%.4f rampa_s=%.3f kp=%.6f ki=%.6f kd=%.6f umax=%.2f uff=%.2f exp=%d mpwm=%d ts_ms=%lu\n",
          (unsigned long)(pidStartUs-runSinceUs),pidStartW,holdFloorRpm*TWO_PI_F/60,holdRampS,pid.kp,pid.ki,pid.kd,pid.umax,u,expMode,pilotPwm,(unsigned long)(TS_US/1000));
        changeState(State::ACTIVE);
      }else if(mode==Mode::PID){
        if(m.s.shortRaw||m.s.rejected||m.s.gaps!=pilotLastGap){normalStop("PID_SENSOR_RUIDOSO");return;}
        pidCut=micros();pidStartUs=pidCut;pidStartW=initialW;refW=initialW;
        pidLastPulse=m.s.count;pidFeedbackAt=pidCut;trialPID.reset(initialW);
        trialPID.kp=pid.kp;trialPID.ki=pid.ki;trialPID.kd=pid.kd;
        u=PID_BASE;
        if(!setServo(control::trialPulse(u))){emergency("SERVO_PID");return;}
        logf("# CORTE_MOTOR t_us=%lu pwm=0\n",(unsigned long)(pidCut-runSinceUs));
        logf("# PID_ORDEN t_us=%lu u=%.4f actualizaciones=0 inicial=1\n",(unsigned long)(micros()-runSinceUs),u);
        changeState(State::ACTIVE);
      }else if(mode==Mode::PILOTO && freeMs==0){
        uint32_t cut=micros()-runSinceUs;
        activeSinceUs=micros();
        const int brakeUs=expMode&&holdRun?expPulse(stepU):control::immediateBrakePulse(stepU);
        if(!brakeUs || !setServo(brakeUs)){emergency("SERVO_INMEDIATO");return;}
        u=stepU;
        if(holdNow)logf("# FRENO_SOSTENIDO t_us=%lu pwm=%d\n",(unsigned long)cut,motorPwm);
        else logf("# CORTE_MOTOR t_us=%lu pwm=0\n",(unsigned long)cut);
        logf("# ESCALON t_us=%lu u=%.4f pwm=%d servo_us=%d\n",(unsigned long)cut,u,motorPwm,servoUs);
        changeState(State::ACTIVE);
      }else{
        brake(0);
        if(state==State::WARM){freeStartUs=micros();pidLastPulse=m.s.count;changeState(mode==Mode::TESTMOTOR?State::RELEASE:State::FREE);}
      }
    }else if(elapsed>=15000)normalStop("NO_ALCANZO_RPM_ESTABLE_SEGURA");
  }else if(state==State::FREE) {
    if(motorPwm!=0){emergency("PILOTO_PWM_DISTINTO_CERO");return;}
    if(mode==Mode::PID&&m.s.count!=pidLastPulse){
      uint32_t diff=m.s.count-pidLastPulse;pidLastPulse=m.s.count;
      if(diff==1&&m.valid&&!m.bound&&m.s.period&&uint32_t(m.s.last-freeStartUs)<0x80000000UL&&uint32_t(m.s.last-freeStartUs)>=m.s.period&&m.s.gaps==pilotLastGap)++freeIntervals;
      else freeIntervals=0;
    }
    if(elapsed>=freeMs) {
      if(mode==Mode::COAST||mode==Mode::TESTMOTOR){
        brake(0);if(state==State::FREE)changeState(State::RELEASE);
      }else if(mode==Mode::PID){
        if(freeIntervals<2||!m.valid||m.bound||m.age>PID_STALE_US||m.s.gaps!=pilotLastGap){normalStop("PID_DATOS_LIBRES_INSUFICIENTES");return;}
        pidStartUs=micros();pidStartW=m.w;refW=pidStartW;pid.reset(m.w);pidLastAt=m.s.last;pidLastPulse=m.s.count;
        brake(0);if(state==State::FREE)changeState(State::ACTIVE);
      }else{brake(stepU);if(state==State::FREE)changeState(State::ACTIVE);}
    }
  }else if(state==State::ACTIVE) {
    if(motorPwm!=0&&!holdRun){emergency("PILOTO_PWM_DISTINTO_CERO");return;}
    if(holdRun&&motorPwm!=(pertDone?holdPwmNow:pilotPwm)){emergency("PWM_SOSTENIDO_ALTERADO");return;}   // solo la perturbacion (EXTRA 4) cambia el PWM esperado
    bool newPulse=false;
    if(holdRun){
      if(uint32_t(m.s.count-pilotLastPulse)>1){normalStop("PULSOS_NO_PROCESADOS_CON_MOTOR_ACTIVO");return;}
      newPulse=m.s.count!=pilotLastPulse;
      pilotLastPulse=m.s.count;
    }
    if(holdRun&&expMode&&(mode==Mode::PID||mode==Mode::PILOTO)){
      const uint32_t nowUs=m.observedAt;
      // EXTRA 4: perturbacion reproducible (escalon del PWM del motor) a los PERTMS ms del frenado.
      if(pertPwm&&!pertDone&&uint32_t(nowUs-activeSinceUs)>=pertMs*1000){
        const int before=motorPwm;
        if(!setMotor(pertPwm)){emergency("MOTOR_PERTURBACION");return;}
        holdPwmNow=pertPwm;pertDone=true;
        logf("# PERTURBACION t_us=%lu pwm_antes=%d pwm_despues=%d\n",(unsigned long)(nowUs-runSinceUs),before,pertPwm);
      }
      // EXTRA 1: antibloqueo simplificado.
      if(absMode){
        if(newPulse){
          const bool good=m.valid&&m.s.period&&!m.bound;
          const float r=good&&lockDet.ready()?lockDet.ratio(m.s.period):0;
          const float wc=good&&lockDet.ready()?lockDet.rpmFor(m.s.period):0;      // rpm corregida por geometria
          if(good)lockDet.push(m.s.period);else lockDet.reset();
          if(!absReleasing&&absArmed&&r>absThr){absTrigger("DESACELERACION",r,nowUs);if(state!=State::ACTIVE)return;}
          else if(!absReleasing&&absArmed&&wc>0&&wc<absFloorRpm){absTrigger("VELOCIDAD_BAJA",r,nowUs);if(state!=State::ACTIVE)return;}
          absArmed=true;                                   // una deteccion por intervalo
        }else if(!absReleasing&&absArmed&&lockDet.ready()&&m.s.hasPulse){
          const uint32_t age=uint32_t(nowUs-m.s.last);                // la marca se esta tardando demasiado
          const float r=lockDet.ratio(age),wb=lockDet.rpmFor(age);        // wb: cota superior de la rpm actual
          if(r>absThr){absArmed=false;absTrigger("DESACELERACION_ESPERA",r,nowUs);if(state!=State::ACTIVE)return;}
          else if(wb<absFloorRpm){absArmed=false;absTrigger("VELOCIDAD_BAJA_ESPERA",r,nowUs);if(state!=State::ACTIVE)return;}
        }
        if(absReleasing&&int32_t(nowUs-absUntilUs)>=0){
          absReleasing=false;
          if(mode==Mode::PILOTO){u=stepU*absOaScale;if(!setServo(expPulse(u))){emergency("SERVO_ANTIBLOQUEO");return;}}
          logf("# ANTIBLOQUEO_REAPLICA t_us=%lu u=%.3f integral=%.3f\n",(unsigned long)(nowUs-runSinceUs),mode==Mode::PILOTO?u:pid.integral,pid.integral);
        }
      }
    }
    // Motor sostenido contra el freno: si no llegan pulsos la rueda pudo detenerse.
    if(elapsed>=brakeMs || (holdRun&&elapsed>=HOLD_MAX_MS)){normalStop("TIEMPO_FRENO");return;}   // normalStop corta el motor y luego imprime PID_RESULTADO/PID_METRICAS
    else if(mode==Mode::PID&&holdRun){
      // PID periodico cada Ts=20 ms. La velocidad se retiene entre marcas y solo
      // se actualiza con un intervalo completo y limpio entre dos marcas.
      if(m.s.gaps!=pilotLastGap){normalStop("PID_HUECO_SENSOR");return;}
      bool fresh=false;
      if(m.s.count!=pidLastPulse){
        uint32_t diff=m.s.count-pidLastPulse;pidLastPulse=m.s.count;
        bool clean=diff==1&&m.valid&&m.s.period&&!m.bound&&m.s.rejected==holdRejected;
        holdRejected=m.s.rejected;
        if(!clean&&!expMode){normalStop("PID_INTERVALO_INVALIDO");return;}
        // PIDEXP1: un intervalo sucio no aborta; se conserva la ultima velocidad buena.
        // Si no llega ninguna buena, el corte SIN_PULSOS_RECIENTES de abajo sigue activo.
        if(!clean)++expSkipDirty;
        // Excluir el intervalo que cruza la entrada a ACTIVE. No es una actualizacion.
        else if(uint32_t(m.s.last-activeSinceUs)<0x80000000UL && uint32_t(m.s.last-activeSinceUs)>=m.s.period){
          float w=TWO_PI_F*1000000.0f/(float(ppr)*m.s.period);
          if(w*60/TWO_PI_F>RPM_MAX){normalStop("PID_RPM_INVALIDA");return;}
          wHeld=w;wHeldAt=m.s.last;++pidUpdates;fresh=true;
        }else ++holdSkipped;
      }
      if(uint32_t(m.observedAt-wHeldAt)>=control::pulseDeadline(m.s.period)){
        normalStop("PID_SIN_PULSOS");return;   // sin pulsos recientes: rueda posiblemente detenida
      }
      refW=control::rampRef(pidStartW,holdFloorRpm*TWO_PI_F/60,float(m.observedAt-pidStartUs)*1e-6f,holdRampS);
      if(!expMode){
        u=pid.step(refW,wHeld,dt);
        if(!setServo(holdPulseUs(u))){emergency("SERVO_PID");return;}
      }else{
        pidDtAcc+=dt;
        if(absMode&&absReleasing){u=0;pidDtAcc=0;}            // freno liberado por el antibloqueo
        else if(control::pidDue(pidTick,pidEvery)){            // EXTRA 2: PID cada TS ms (u retenida entre calculos)
          if(regMode){                                          // EXTRA 3: region segun la referencia
            const bool low=refW*60/TWO_PI_F<regSplitRpm;
            if(low!=regLow){regLow=low;++regSwitches;logf("# REGION t_us=%lu region=%s ref_rpm=%.2f\n",(unsigned long)(m.observedAt-runSinceUs),low?"BAJA":"ALTA",refW*60/TWO_PI_F);}
            pid.kp=low?kpB:kpA;pid.ki=low?kiB:kiA;pid.kd=low?kdB:kdA;
          }
          u=pid.step(refW,wHeld,pidDtAcc);pidDtAcc=0;
          if(!setServo(holdPulseUs(u))){emergency("SERVO_PID");return;}
        }
        ++pidTick;
      }
      {float er=(wHeld-refW)*60/TWO_PI_F;expSumE2+=er*er;expMaxE=max(expMaxE,fabsf(er));expSumU+=u;++expN;if(u>=pid.umax-1e-4f)++expSat;}
      ++pidCycles;
      if(extrasOn())logf("# PID_CICLO t_us=%lu w_usada=%.4f e=%.4f ref=%.4f u=%.4f nuevo=%d ciclos=%lu actualizaciones=%u liberado=%d region=%d pwm=%d\n",(unsigned long)(m.observedAt-runSinceUs),wHeld,wHeld-refW,refW,u,fresh,(unsigned long)pidCycles,pidUpdates,absReleasing,regLow,motorPwm);
      else logf("# PID_CICLO t_us=%lu w_usada=%.4f e=%.4f ref=%.4f u=%.4f nuevo=%d ciclos=%lu actualizaciones=%u\n",(unsigned long)(m.observedAt-runSinceUs),wHeld,wHeld-refW,refW,u,fresh,(unsigned long)pidCycles,pidUpdates);
    }
    else if(mode==Mode::PID){
      refW=pidStartW*control::clamp(1-float(m.observedAt-pidStartUs)*1e-6f/PID_RAMP_S,0,1);
      if(!m.valid||m.s.gaps!=pilotLastGap||m.s.rejected||m.s.shortRaw||uint32_t(m.observedAt-pidFeedbackAt)>PID_STALE_US){
        logf("# PID_RESULTADO actualizaciones=%u razon=SIN_REALIMENTACION_FRESCA; no implica rueda detenida\n",pidUpdates);
        normalStop("PID_SIN_REALIMENTACION_FRESCA");return;
      }
      if(m.s.count!=pidLastPulse){
        uint32_t diff=m.s.count-pidLastPulse;pidLastPulse=m.s.count;
        if(diff!=1||!m.s.period||m.bound){normalStop("PID_INTERVALO_INVALIDO");return;}
        uint32_t sinceCut=m.s.last-pidCut;
        if(sinceCut<0x80000000UL && sinceCut>=m.s.period){
          float w=TWO_PI_F*1000000.0f/(float(ppr)*m.s.period);
          if(w*60/TWO_PI_F>RPM_MAX){normalStop("PID_RPM_INVALIDA");return;}
          float mid=(float(sinceCut)-.5f*m.s.period)*1e-6f;
          float r=pidStartW*control::clamp(1-mid/PID_RAMP_S,0,1);
          float delta=float(m.s.last-pidFeedbackAt)*1e-6f;
          if(delta<=0||delta>.25f){normalStop("PID_DT_INVALIDO");return;}
          u=trialPID.step(r,w,delta);
          if(!setServo(control::trialPulse(u))){emergency("SERVO_PID");return;}
          pidFeedbackAt=m.s.last;++pidUpdates;
          logf("# PID_ORDEN t_us=%lu u=%.4f actualizaciones=%u inicial=0\n",(unsigned long)(micros()-runSinceUs),u,pidUpdates);
        }
      }

    }
  }else if(state==State::RELEASE&&elapsed>=2000) {
    setMotor(0);servoOff();logf("# FIN modo=%s perdidas=%lu filas=%lu\n",modeName(),(unsigned long)logLost.load(),(unsigned long)rowSequence);state=State::IDLE;mode=Mode::NONE;refW=0;u=0;
  }
  // No automatic signal cuts during an experiment. Manual calibration has a 60s watchdog.
  if(state==State::IDLE&&servoOn&&millis()-manualSince>=60000){servoOff();logf("# FIN_CALIBRACION_60S\n");}
  static uint32_t lastLog=0;
  if(state!=State::IDLE&&(millis()-lastLog>=100||m.s.count!=loggedPulse)) {
    lastLog=millis();m=measure();bool fresh=m.s.count!=loggedPulse;loggedPulse=m.s.count;
    logf("# FILA seq=%lu\n%lu,%.4f,%.4f,%.4f,%.4f,%.2f,%lu,%lu,%d,%ld,%d,%d,%d,%d,%s,%s,%lu,%lu,%lu,%lu,%lu,%lu,%lu\n",(unsigned long)++rowSequence,(unsigned long)(millis()-runSince),refW,m.valid?m.w:NAN,m.valid?m.w-refW:NAN,u,m.valid?m.w*60/TWO_PI_F:NAN,(unsigned long)m.s.count,(unsigned long)m.s.period,fresh,m.s.hasPulse?long(m.age/1000):-1L,m.valid,m.bound,motorPwm,servoUs,stateName(),modeName(),(unsigned long)m.s.gaps,(unsigned long)m.s.rejected,(unsigned long)late,(unsigned long)logLost.load(),(unsigned long)(m.observedAt-runSinceUs),(unsigned long)m.age,(unsigned long)ppr);
  }
}
bool number(const char *s,float &v) {if(!*s)return false;char *end;v=strtof(s,&end);return end!=s&&!*end&&std::isfinite(v);}
void help() {
  logf("# PILOTO/COAST/TESTMOTOR: AUTO o RPM100; MPWM80..160; LIBRE0 o 100..5000; FRENO500..6000; U0..0.75; PPR1..20\n");
  logf("# LIBRE0: PILOTO inmediato solo calibracion 1200/1240/1350, PPR8, MPWM110 KICK110 U0.25/0.50/0.75\n");
  logf("# KICK80..200 independiente de MPWM; >160 solo TESTMOTOR PPR8 max 200ms; KICKMS100..500; SENSORRESET / SENSOR? en reposo; PID exploratorio LIBRE0 FRENO1000; KP/KI/KD limitados\n");
  logf("# RPM_GRUPO: promedio de PPR periodos; no sustituye limites brutos; diagnostico de anchuras\n");
  logf("# TESTFRENO motor apagado; I guarda inicio de contacto entre L y P; P guarda maximo suave comprobado\n");
  logf("# C/V/F+/F-/L/P calibracion; ? estado; S para/libera; X/! corta. Ningun arranque automatico\n");
  logf("# V3.6: SOSTEN1/SOSTEN0 motor sostenido solo MPWM110 KICK110 PPR8 FRENO<=3000; RAMPA0.5..5 s; WMIN30..100 rpm; PID u<=.75\n");
  logf("# V4.0 EXTRAS (requieren PIDEXP1+SOSTEN1): ABS1/ABS0 ABSR1.3..3 ABSV25..60 ABSMS40..400 ABSK0.3..1 | TS20..200 (multiplo de 20) | REG1/REG0 KPB KIB KDB WREG30..100 | PERT0 o PERT80..140 PERTMS300..2800; ver Procedimiento_Extras_V40.md\n");
  logf("# V3.9 EXPERIMENTAL: PIDEXP1/PIDEXP0; con PIDEXP1+SOSTEN1: OA y PID usan u=0->I-15 y u=1->P (continuo), U0..1, MPWM80..110, UMAX0.25..1.0, UFF0..0.5; ver Procedimiento_PID_EXP.md\n");
  logf("# PID sin SOSTEN bloqueado; PID con SOSTEN1 solo con PIDEXP1 (experimental). Protecciones software no limitan corriente\n");
}
void command(char *s) {
  while(isspace((unsigned char)*s))++s;
  char *end=s+strlen(s);while(end>s&&isspace((unsigned char)end[-1]))*--end=0;
  for(char *p=s;*p;++p)*p=toupper((unsigned char)*p);
  if(!*s)return;
  if(!strcmp(s,"X")||!strcmp(s,"!")){emergency("USUARIO");return;}
  if(!strcmp(s,"S")||!strcmp(s,"R")){normalStop("USUARIO");return;}
  if(!strcmp(s,"?")){status();return;}
  if(!strcmp(s,"H")){help();return;}
  if(state!=State::IDLE){logf("# OCUPADO: S para/libera; X emergencia\n");return;}
  if(!strcmp(s,"SELFTEST")){const char *err=control::selftest();logf("# SELFTEST %s %s; sin mover actuadores\n",err?"FAIL":"PASS",err?err:"inverse_error underspeed_releases upper_saturation conditional_antiwindup no_reference_derivative_kick reversed_servo_mapping servo_clamping period_windows");return;}
  if(!strcmp(s,"PILOTO")||!strcmp(s,"OA")){start(Mode::PILOTO);return;}
  if(!strcmp(s,"PID")){start(Mode::PID);return;}
  if(!strcmp(s,"SENSORRESET")){
    if(motorPwm!=0){logf("# SENSOR_RESET_BLOQUEADO: requiere motor=0 y reposo\n");return;}
    resetSensor();logf("# SENSOR_RESET; reinicio logico en reposo, no verifica desconexion fisica\n");return;
  }
  if(!strcmp(s,"SENSOR?")){Measurement m=measure();logf("# SENSOR_ANCHOS cortos=%lu min_high_us=%lu min_low_us=%lu; muestreo 1ms filtro 5ms\n",(unsigned long)m.s.shortRaw,(unsigned long)m.s.minHigh,(unsigned long)m.s.minLow);logf("# SENSOR pulsos=%lu flancos=%lu descartes=%lu huecos=%lu periodo_us=%lu\n",(unsigned long)m.s.count,(unsigned long)m.s.rawEdges,(unsigned long)m.s.rejected,(unsigned long)m.s.gaps,(unsigned long)m.s.period);return;}
  if(!strcmp(s,"TESTFRENO")){start(Mode::TESTFRENO);return;}
  if(!strcmp(s,"TESTMOTOR")){start(Mode::TESTMOTOR);return;}
  if(!strcmp(s,"COAST")){start(Mode::COAST);return;}
  if(!strcmp(s,"AUTO")){autoRpm=true;status();return;}
  int wanted=-1;float val;
  if(!strncmp(s,"RPM",3)&&number(s+3,val)&&val>=RPM_MIN&&val<=RPM_MAX){autoRpm=false;pilotRpm=val;logf("# RPM_OBJ=%.2f tolerancia=5\n",pilotRpm);return;}
  if(!strncmp(s,"MPWM",4)&&number(s+4,val)&&val>=40&&val<=PWM_MAX_COMMISSION&&val==floorf(val)){pilotPwm=int(val);logf("# PWM_PREPARACION=%d\n",pilotPwm);return;}
  if(!strncmp(s,"KICKMS",6)&&number(s+6,val)&&val>=100&&val<=500&&val==floorf(val)){kickMs=uint32_t(val);status();return;}
  if(!strncmp(s,"KICK",4)&&number(s+4,val)&&val>=80&&val<=KICK_MAX_COMMISSION&&val==floorf(val)){kickPwm=int(val);status();return;}
  if(!strncmp(s,"LIBRE",5)&&number(s+5,val)&&(val==0||(val>=100&&val<=5000))&&val==floorf(val)){freeMs=uint32_t(val);logf("# LIBRE_MS=%lu\n",(unsigned long)freeMs);return;}
  if(!strncmp(s,"FRENO",5)&&number(s+5,val)&&val>=500&&val<=6000&&val==floorf(val)){brakeMs=uint32_t(val);logf("# FRENO_MS=%lu\n",(unsigned long)brakeMs);return;}
  if(!strcmp(s,"C"))wanted=1500;
  else if(!strcmp(s,"+"))wanted=servoOn?servoUs+50:1500;
  else if(!strcmp(s,"-"))wanted=servoOn?servoUs-50:1500;
  else if(!strcmp(s,"F+"))wanted=servoOn?servoUs+10:1500;
  else if(!strcmp(s,"F-"))wanted=servoOn?servoUs-10:1500;
  else if(s[0]=='V'&&number(s+1,val))wanted=int(std::lround(val));
  if(wanted!=-1) {
    if(wanted<1200||wanted>1800){logf("# LIMITE_CALIBRACION 1200..1800us\n");return;}
    if(setServo(wanted)){manualSince=millis();logf("# SERVO_US=%d continuo hasta60s; X corta. No es medida de angulo\n",servoUs);}else emergency("CALIBRACION");return;
  }
  if(!strcmp(s,"L")||!strcmp(s,"P")||!strcmp(s,"I")) {
    if(!servoOn){logf("# CALIBRAR: primero C o V... con brazo libre\n");return;}
    if(s[0]=='L'){freeUs=servoUs;contactUs=0;onsetUs=0;}
    else if(s[0]=='I'){
      if(!calibrated()||!control::onsetValid(freeUs,servoUs,contactUs)){logf("# I_INVALIDA: requiere L/P y posicion intermedia\n");return;}
      onsetUs=servoUs;if(!setServo(freeUs)){emergency("LIBERAR");return;}
    }else {
      if(!freeUs||abs(servoUs-freeUs)<20||abs(servoUs-freeUs)>400){logf("# P_INVALIDA: primero L, diferencia20..400us; contacto SUAVE\n");return;}
      contactUs=servoUs;onsetUs=0;if(!setServo(freeUs)){emergency("LIBERAR");return;}
    }
    bool ok=saveCalibration();manualSince=millis();logf("# CALIBRACION libre=%d contacto=%d inicio=%d guardado=%d\n",freeUs,contactUs,onsetUs,ok);return;
  }
  // ---- V4.0 extras (solo en reposo; los que activan algo requieren PIDEXP1) ----
  if(!strcmp(s,"ABS1")||!strcmp(s,"ABS0")){if(s[3]=='1'&&!expMode){logf("# EXTRA_BLOQUEADO: requiere PIDEXP1\n");return;}absMode=s[3]=='1';logf("# ANTIBLOQUEO=%d umbral=%.2f piso_rpm=%.1f liberar_ms=%lu conservar=%.2f (corte baja velocidad 20 rpm con ABS1)\n",absMode,absThr,absFloorRpm,(unsigned long)absRelMs,absKeep);return;}
  if(!strncmp(s,"ABSMS",5)&&number(s+5,val)){if(val<40||val>400||val!=floorf(val)){logf("# ABSMS_INVALIDO: 40..400 ms\n");return;}absRelMs=uint32_t(val);logf("# ANTIBLOQUEO liberar_ms=%lu\n",(unsigned long)absRelMs);return;}
  if(!strncmp(s,"ABSR",4)&&number(s+4,val)){if(val<1.3f||val>3){logf("# ABSR_INVALIDO: 1.3..3.0\n");return;}absThr=val;logf("# ANTIBLOQUEO umbral=%.2f\n",absThr);return;}
  if(!strncmp(s,"ABSV",4)&&number(s+4,val)){if(val<25||val>60){logf("# ABSV_INVALIDO: 25..60 rpm\n");return;}absFloorRpm=val;logf("# ANTIBLOQUEO piso_rpm=%.1f\n",absFloorRpm);return;}
  if(!strncmp(s,"ABSK",4)&&number(s+4,val)){if(val<.3f||val>1){logf("# ABSK_INVALIDO: 0.3..1.0\n");return;}absKeep=val;logf("# ANTIBLOQUEO conservar_integral=%.2f\n",absKeep);return;}
  if(!strncmp(s,"TS",2)&&number(s+2,val)){if(!expMode||val<20||val>200||val!=floorf(val)||int(val)%20){logf("# TS_INVALIDO: requiere PIDEXP1 y 20..200 ms multiplo de 20\n");return;}pidEvery=unsigned(val)/20;logf("# TS_PID_MS=%u (lazo y servo a 20 ms; PID cada %u ticks)\n",pidEvery*20,pidEvery);return;}
  if(!strcmp(s,"REG1")||!strcmp(s,"REG0")){if(s[3]=='1'&&!expMode){logf("# EXTRA_BLOQUEADO: requiere PIDEXP1\n");return;}regMode=s[3]=='1';logf("# REGIONES=%d wreg_rpm=%.1f baja: kp=%.6f ki=%.6f kd=%.6f\n",regMode,regSplitRpm,kpB,kiB,kdB);return;}
  if(!strncmp(s,"WREG",4)&&number(s+4,val)){if(val<30||val>100){logf("# WREG_INVALIDO: 30..100 rpm\n");return;}regSplitRpm=val;logf("# WREG_RPM=%.1f\n",regSplitRpm);return;}
  if(!strncmp(s,"KPB",3)&&number(s+3,val)){if(val<0||val>3){logf("# KPB_INVALIDO: 0..3\n");return;}kpB=val;logf("# KPB=%.6f\n",kpB);return;}
  if(!strncmp(s,"KIB",3)&&number(s+3,val)){if(val<0||val>3){logf("# KIB_INVALIDO: 0..3\n");return;}kiB=val;logf("# KIB=%.6f\n",kiB);return;}
  if(!strncmp(s,"KDB",3)&&number(s+3,val)){if(val<0||val>.5f){logf("# KDB_INVALIDO: 0..0.5\n");return;}kdB=val;logf("# KDB=%.6f\n",kdB);return;}
  if(!strncmp(s,"PERTMS",6)&&number(s+6,val)){if(val<300||val>2800||val!=floorf(val)){logf("# PERTMS_INVALIDO: 300..2800 ms\n");return;}pertMs=uint32_t(val);logf("# PERTURBACION_MS=%lu\n",(unsigned long)pertMs);return;}
  if(!strncmp(s,"PERT",4)&&number(s+4,val)){if(val!=floorf(val)||(val!=0&&(!expMode||val<80||val>140))){logf("# PERT_INVALIDO: PERT0 o, con PIDEXP1, PERT80..140\n");return;}pertPwm=int(val);logf("# PERTURBACION_PWM=%d (0 = apagada)\n",pertPwm);return;}
  if(!strcmp(s,"PIDEXP1")||!strcmp(s,"PIDEXP0")){expMode=s[6]=='1';if(!expMode){holdUmax=HOLD_U_MAX;holdUff=0;absMode=false;pidEvery=1;regMode=false;pertPwm=0;}logf("# PIDEXP=%d umax=%.2f uff=%.2f (experimental, solo PID con SOSTEN1)\n",expMode,holdUmax,holdUff);return;}
  if(!strncmp(s,"UMAX",4)&&number(s+4,val)){if(!expMode||val<.25f||val>EXP_U_MAX){logf("# UMAX_INVALIDO: requiere PIDEXP1 y 0.25..1.0 (1.0 = P calibrado)\n");return;}holdUmax=val;if(holdUff>holdUmax)holdUff=holdUmax;logf("# UMAX=%.2f servo_max_us=%d\n",holdUmax,expPulse(holdUmax));return;}
  if(!strncmp(s,"UFF",3)&&number(s+3,val)){if(!expMode||val<0||val>.5f||val>holdUmax){logf("# UFF_INVALIDO: requiere PIDEXP1 y 0..0.5<=UMAX\n");return;}holdUff=val;logf("# UFF=%.2f freno inicial al arrancar el PID\n",holdUff);return;}
  if(!strcmp(s,"SOSTEN1")||!strcmp(s,"SOSTEN0")){holdMode=s[6]=='1';logf("# SOSTEN=%d: motor %s durante el frenado de PILOTO/OA y PID con LIBRE0\n",holdMode,holdMode?"SOSTENIDO con MPWM":"cortado");return;}
  if(!strncmp(s,"RAMPA",5)&&number(s+5,val)&&val>=.5f&&val<=5){holdRampS=val;logf("# RAMPA_S=%.3f\n",holdRampS);return;}
  if(!strncmp(s,"WMIN",4)&&number(s+4,val)&&val>=30&&val<=100){holdFloorRpm=val;logf("# WMIN_RPM=%.2f\n",holdFloorRpm);return;}
  if(!strncmp(s,"PPR",3)&&number(s+3,val)&&val>=1&&val<=20&&val==floorf(val)){ppr=(uint32_t)val;resetSensor();logf("# PPR=%lu debe coincidir con marcas reales\n",(unsigned long)ppr);return;}
  if(!strncmp(s,"REF",3)&&number(s+3,val)&&val>=10&&val<=500){targetRpm=val;status();return;}
  if(s[0]=='U'&&number(s+1,val)&&val>=0&&val<=(expMode?1.0f:HOLD_U_MAX)){stepU=val;status();return;}
  if(!strncmp(s,"KP",2)&&number(s+2,val)&&val>=0&&val<=5){pid.kp=val;status();return;}
  if(!strncmp(s,"KI",2)&&number(s+2,val)&&val>=0&&val<=5){pid.ki=val;status();return;}
  if(!strncmp(s,"KD",2)&&number(s+2,val)&&val>=0&&val<=1){pid.kd=val;status();return;}
  help();
}
void readPort(Stream &port,char *buffer,uint8_t &length,bool &discard) {
  int budget=64;
  while(port.available()&&budget--) {
    char c=char(port.read());
    if(c=='!'){emergency("USUARIO");length=0;discard=false;}
    else if(c=='\n'||c=='\r'){if(!discard){buffer[length]=0;command(buffer);}length=0;discard=false;}
    else if(!discard){if(length<63)buffer[length++]=c;else{emergency("ORDEN_LARGA");length=0;discard=true;}}
  }
}
esp_err_t configurePwm() {
  ledc_timer_config_t t={};t.speed_mode=PWM_MODE;t.timer_num=LEDC_TIMER_0;t.duty_resolution=LEDC_TIMER_8_BIT;t.freq_hz=5000;t.clk_cfg=LEDC_AUTO_CLK;
  esp_err_t e=ledc_timer_config(&t);if(e!=ESP_OK)return e;
  t.timer_num=LEDC_TIMER_1;t.duty_resolution=LEDC_TIMER_14_BIT;t.freq_hz=50;
  if((e=ledc_timer_config(&t))!=ESP_OK)return e;
  ledc_channel_config_t c={};c.gpio_num=ENA;c.speed_mode=PWM_MODE;c.channel=MOTOR_CH;c.intr_type=LEDC_INTR_DISABLE;c.timer_sel=LEDC_TIMER_0;
  if((e=ledc_channel_config(&c))!=ESP_OK)return e;
  c.gpio_num=SERVO;c.channel=SERVO_CH;c.timer_sel=LEDC_TIMER_1;
  if((e=ledc_channel_config(&c))!=ESP_OK)return e;
  if((e=ledc_fade_func_install(0))!=ESP_OK)return e;
  if((e=ledc_set_duty_and_update(PWM_MODE,MOTOR_CH,0,0))!=ESP_OK)return e;
  return ledc_set_duty_and_update(PWM_MODE,SERVO_CH,0,0);
}
void setup() {
  for(int pin:{ENA,IN1,IN2,SERVO}){digitalWrite(pin,LOW);pinMode(pin,OUTPUT);}
  Serial0.setTxBufferSize(2048);Serial0.begin(115200);Serial.begin(115200);
  logQueue=xQueueCreate(48,sizeof(LogMessage));
  // HWCDC installs its ISR in Serial.begin() on this core. Keep its FIFO
  // flushes and ISR copies serialized on one core; logger waits always yield.
  if(!logQueue||xTaskCreatePinnedToCore(loggerTask,"log_banco",4096,nullptr,1,nullptr,ARDUINO_RUNNING_CORE)!=pdPASS)while(true)delay(1000);
  esp_err_t e=configurePwm();ready=e==ESP_OK;
  pinMode(SENSOR,INPUT_PULLUP);resetSensor();
  esp_timer_create_args_t args={};args.callback=sampleSensor;args.name="rpm_banco";args.dispatch_method=ESP_TIMER_TASK;args.skip_unhandled_events=true;
  if(e==ESP_OK)e=esp_timer_create(&args,&sensorTimer);
  if(e==ESP_OK)e=esp_timer_start_periodic(sensorTimer,1000);
  ready=e==ESP_OK;
  Preferences prefs;if(prefs.begin("banco_freno",true)){freeUs=prefs.getInt("libre",0);contactUs=prefs.getInt("contacto",0);onsetUs=prefs.getInt("inicio",0);prefs.end();}
  if(freeUs<1200||freeUs>1800){freeUs=0;contactUs=0;}
  if(contactUs&&!calibrated())contactUs=0;
  if(!control::onsetValid(freeUs,onsetUs,contactUs))onsetUs=0;
  const char *test=control::selftest();if(test)ready=false;
  logf("# BANCO_PILOTO_V40_EXTRAS listo=%d error=%d SELFTEST=%s. MOTOR PWM0 y SERVO SIN PULSOS al arrancar\n",ready,e,test?test:"PASS");
  help();status();lastTick=micros();nextTick=lastTick+TS_US;
}
void loop() {
  static char usb[64]={},uart[64]={};static uint8_t nu=0,nr=0;static bool du=false,dr=false;
  readPort(Serial,usb,nu,du);readPort(Serial0,uart,nr,dr);
  uint32_t now=micros();
  if(int32_t(now-nextTick)>=0) {
    uint32_t late=now-nextTick;maxLate=max(maxLate,late);missedTicks+=late/TS_US;
    float dt=(now-lastTick)*1e-6f;lastTick=now;nextTick+=(late/TS_US+1)*TS_US;
    if(state!=State::IDLE&&dt>.10f)normalStop("ATRASO_CONTROL_MAYOR100MS");
    else controlTick(dt,late);
  }
  delay(1);
}
