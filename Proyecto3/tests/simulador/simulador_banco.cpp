// Simulador de escritorio del banco (V4.0). Ejecuta el firmware REAL (Banco.h) contra una
// planta simulada: motor DC, friccion, freno con retardo de servo (50 ms + 1er orden 80 ms)
// y sensor de 8 marcas con espaciado desigual (+-~7 %).
//   FRENO_REAL=1 -> curva estatica del freno medida el 03/12/2026 (recomendado).
//   GAIN, FTAU, FFRAC -> modelo lineal anterior (solo para comparar).
//   SEED=n -> posicion y desigualdad de las marcas.
// Modos:  simulador ORDEN1 ORDEN2 wait3000 ...   (ordenes por argumento)
//         simulador --interactivo                  (stdin: una orden por linea; "@wait N" avanza
//                                                   N ms simulados y responde "@@ok")
// No reemplaza el banco: sirve para probar logica, protecciones y scripts sin hardware.
#include "Arduino.h"
#include "Preferences.h"
#include "esp_timer.h"
#include "driver/ledc.h"
#include <deque>
#include <string>
#include <iostream>
#include <vector>
// ---------------- simulated world ----------------
static uint64_t simUs=0; static double theta=0, w=0, brakeEff=0, servoCmdUs=0;
static int duty=0, servoDuty=0, in1=0, in2=0;
static void (*sensorCb)(void*)=nullptr;
static std::deque<double> servoDelay;
// Planta: J=1, motor A*d - B*w, friccion C + D*w (41 rad/s^2 a 8.4 rad/s), freno 8 rad/s^2 por cada 0.25 de u
const double A=153.6,B=3.0,C=25.0,D=1.9;
static double GAIN=getenv("GAIN")?atof(getenv("GAIN")):3.0, FADE_TAU=getenv("FTAU")?atof(getenv("FTAU")):0.35, FADE_FRAC=getenv("FFRAC")?atof(getenv("FFRAC")):0.85;
static double brakeFromUs(double us){
  if(getenv("FRENO_REAL")){  // curva estatica medida el 03/12 (MPWM110): 1238->65, 1244->63, 1250->51 rpm, bloqueo ~1258+
    static const double xs[]={1225,1236,1238,1244,1250,1256,1262,1270,1350}, ys[]={0,0,7.8,8.7,14.8,25,45,70,200};
    if(us<=xs[0]) return 0; for(int i=1;i<9;i++) if(us<=xs[i]) return ys[i-1]+(ys[i]-ys[i-1])*(us-xs[i-1])/(xs[i]-xs[i-1]); return 200; }
  if(us<1240) return 0; return (us-1240)/21.5*8.0; }
static void physics(double dt){
  double d = (in1&&!in2)? duty/255.0 : 0;
  double us = servoDuty? servoDuty*20000.0/16384 : 0;
  servoDelay.push_back(us); if(servoDelay.size()>500) servoDelay.pop_front();      // 50 ms de retardo (pasos de 0.1 ms)
  double target = brakeFromUs(servoDelay.front());
  brakeEff += dt*(target-brakeEff)/0.08;                                              // servo de 1er orden
  static double fade=0; fade += dt*(brakeEff-fade)/FADE_TAU;                         // efecto que se desvanece (datos reales)
  double drive = d>0 ? A*d - B*w : 0;
  double resist = (w>0? C + D*w : 0) + (getenv("FRENO_REAL")?1.0:GAIN)*(brakeEff - FADE_FRAC*fade);
  if(w<=0 && drive<=resist){ w=0; return; }
  w += dt*(drive-resist); if(w<0) w=0;
  theta += w*dt;
}
uint32_t micros(){return (uint32_t)simUs;} uint32_t millis(){return (uint32_t)(simUs/1000);}
static void advance(uint32_t us){ for(uint32_t k=0;k<us/100;k++){ physics(1e-4); simUs+=100; if(simUs%1000==0 && sensorCb) sensorCb(nullptr);} }
void delay(uint32_t ms){ advance(ms*1000); }
static double marks[8]; static void initMarks(unsigned seed){ srand(seed); for(int k=0;k<8;k++) marks[k]=k*M_PI/4 + ((rand()%1000)/1000.0-0.5)*0.12; theta=(rand()%1000)/1000.0*2*M_PI; }
int digitalRead(int){ double a=fmod(theta,2*M_PI); for(int k=0;k<8;k++){ double d=a-marks[k]; if(d<0) d+=2*M_PI; if(d < M_PI/8) return LOW; } return HIGH; }
void digitalWrite(int p,int v){ if(p==5) in1=v; if(p==6) in2=v; } void pinMode(int,int){}
static std::deque<char> rx;
int Stream::available(){ return this==&Serial ? (int)rx.size() : 0; }
int Stream::read(){ char c=rx.front(); rx.pop_front(); return c; }
size_t Stream::write(const uint8_t*b,size_t n){ if(this==&Serial0) fwrite(b,1,n,stdout); return n; }
int Stream::availableForWrite(){return 0;} Stream::operator bool(){return false;} void Stream::begin(long){} void Stream::setTxBufferSize(int){}
Stream Serial, Serial0;
void portENTER_CRITICAL(portMUX_TYPE*){} void portEXIT_CRITICAL(portMUX_TYPE*){}
struct LogMessage; 
QueueHandle_t xQueueCreate(int,int){return (void*)1;}
BaseType_t xQueueSend(QueueHandle_t,const void*m,uint32_t){ fputs((const char*)m, stdout); return pdTRUE; }
BaseType_t xQueueReceive(QueueHandle_t,void*,uint32_t){return 0;}
BaseType_t xTaskCreatePinnedToCore(void(*)(void*),const char*,int,void*,int,void*,int){return pdPASS;}
bool Preferences::begin(const char*,bool){return true;} size_t Preferences::putInt(const char*,int){return 4;}
int Preferences::getInt(const char*k,int){ if(!strcmp(k,"libre"))return 1200; if(!strcmp(k,"contacto"))return 1350; if(!strcmp(k,"inicio"))return 1240; return 0;} void Preferences::end(){}
int esp_timer_create(const esp_timer_create_args_t*a,esp_timer_handle_t*){ sensorCb=a->callback; return 0;} int esp_timer_start_periodic(esp_timer_handle_t,uint64_t){return 0;}
int ledc_set_duty_and_update(int,int ch,uint32_t d,int){ if(ch==0) duty=d; else servoDuty=d; return 0;}
int ledc_stop(int,int,int){return 0;} int ledc_timer_config(const ledc_timer_config_t*){return 0;} int ledc_channel_config(const ledc_channel_config_t*){return 0;} int ledc_fade_func_install(int){return 0;}
#include "Banco.h"
static bool echo=true;
static void send(const std::string&s){ if(echo) printf(">> %s\n",s.c_str()); for(char c:s) rx.push_back(c); rx.push_back('\n'); }
static void run(uint32_t ms){ uint64_t end=simUs+ms*1000ULL; while(simUs<end) loop(); }
int main(int argc,char**argv){
  initMarks(getenv("SEED")?atoi(getenv("SEED")):1);
  setup();
  if(argc>1&&std::string(argv[1])=="--interactivo"){
    echo=false; std::string l; fflush(stdout);
    while(std::getline(std::cin,l)){
      if(l.rfind("@wait",0)==0){ run(atoi(l.c_str()+5)); printf("@@ok\n"); fflush(stdout); }
      else if(!l.empty()) send(l);
    }
    return 0;
  }
  for(int i=1;i<argc;i++){ std::string a=argv[i]; if(a.rfind("wait",0)==0) run(atoi(a.c_str()+4)); else { send(a); run(50);} }
}
