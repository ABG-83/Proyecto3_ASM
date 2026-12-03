// Runs the actual loggerTask with bounded CDC buffers, no hardware or actuators.
#include <deque>
#include <iostream>
#include <limits>
#include <stdexcept>
#include "Banco.h"

void require(bool ok,const char *why){if(!ok)throw std::runtime_error(why);}
struct EndOfQueue {};
struct Endpoint {
  size_t capacity=64,occupied=0,maxAccepted=std::numeric_limits<size_t>::max();
  bool connected=true,stalled=false;
  uint32_t resumeMs=0;
  unsigned calls=0,zeroEvery=0;
  std::string accepted;
  std::vector<size_t> requests;
  std::function<size_t(size_t)> limit;
  int available(){return stalled||millis()<resumeMs?0:int(capacity-occupied);}
  size_t write(const uint8_t *p,size_t n){
    require(connected,"write while disconnected");
    require(n>0&&n<=size_t(available()),"write exceeds available buffer");
    requests.push_back(n);++calls;
    if(zeroEvery&&calls%zeroEvery==0)return 0;
    size_t acceptedCount=min(n,maxAccepted);
    if(limit)acceptedCount=min(acceptedCount,limit(acceptedCount));
    accepted.append(reinterpret_cast<const char*>(p),acceptedCount);occupied+=acceptedCount;
    return acceptedCount;
  }
  void tick(){if(!stalled&&millis()>=resumeMs)occupied=0;}
};
LogMessage message(const std::string &text,bool experiment=true){
  require(text.size()<sizeof(LogMessage::text),"fixture exceeds message size");
  LogMessage result{};std::memcpy(result.text,text.c_str(),text.size()+1);result.experiment=experiment;return result;
}
std::string textOf(const std::vector<LogMessage> &messages){std::string text;for(const auto &m:messages)text+=m.text;return text;}
void reset(){
  Serial=Stream{};Serial0=Stream{};delayHook=nullptr;millisHook=nullptr;queueReceiveHook=nullptr;
  fakeNow=0;logs.clear();actions.clear();logLost=0;usbLost=0;logQueue=xQueueCreate(1,1);
  state=State::IDLE;mode=Mode::NONE;ready=true;motorPwm=0;servoOn=false;
}
void runLogger(Endpoint &usb,const std::vector<LogMessage> &messages,std::string &uart,
    std::function<void(size_t)> beforeReceive={},std::function<void()> yielded={}){
  size_t next=0;
  Serial.connectedHook=[&]{return usb.connected;};
  Serial.availableWriteHook=[&]{return usb.available();};
  Serial.writeHook=[&](const uint8_t *p,size_t n){return usb.write(p,n);};
  Serial0.writeHook=[&](const uint8_t *p,size_t n){uart.append(reinterpret_cast<const char*>(p),n);return n;};
  delayHook=[&](int ms){fakeNow+=uint32_t(ms)*1000;usb.tick();if(yielded)yielded();};
  queueReceiveHook=[&](void *p){
    if(next==messages.size())throw EndOfQueue{};
    if(beforeReceive)beforeReceive(next);
    *static_cast<LogMessage*>(p)=messages[next++];return pdTRUE;
  };
  try{loggerTask(nullptr);}catch(const EndOfQueue&){}
  require(uart==textOf(messages),"UART order/content changed");
}
void test_message_larger_than_usb_buffer(){
  reset();Endpoint usb;usb.capacity=32;std::string uart;
  const auto payload=std::string(510,'L')+'\n';
  runLogger(usb,{message(payload)},uart);
  require(usb.accepted==payload,"long message omitted or truncated");
  require(usbLost==0&&logLost==0,"false loss on long message");
  require(Serial.txTimeout==5,"driver write timeout not bounded");
}
void test_temporary_backpressure_retries(){
  reset();Endpoint usb;usb.resumeMs=40;std::string uart;
  runLogger(usb,{message("# RPM_GRUPO t_us=100000 rpm=77.42\n"),message("# FIN filas=83\n")},uart);
  require(usb.accepted==uart&&usbLost==0,"buffer temporarily full lost messages");
  require(millis()>=40,"did not wait for buffer to drain");
}
void test_partial_writes_resume_suffix(){
  reset();Endpoint usb;usb.maxAccepted=7;std::string uart;
  runLogger(usb,{message("# FILA seq=36\n"+std::string(280,'a')+"\n"),message("# FILA seq=37\nnext\n")},uart);
  require(usb.accepted==uart,"partial write duplicated or omitted suffix");
  require(usbLost==0&&usb.calls>40,"partial writes not exercised");
  require(*std::max_element(usb.requests.begin(),usb.requests.end())<=64,"USB chunk exceeds one packet");
}
void test_zero_length_writes_retry(){
  reset();Endpoint usb;usb.maxAccepted=17;usb.zeroEvery=2;std::string uart;
  runLogger(usb,{message(std::string(255,'z')+'\n')},uart);
  require(usb.accepted==uart&&usbLost==0,"zero write discarded pending bytes");
  require(usb.calls>20,"zero write path not exercised");
}
void test_consecutive_long_messages(){
  reset();Endpoint usb;usb.capacity=256;std::string uart;std::vector<LogMessage> messages;
  for(char ch='a';ch<='f';++ch)messages.push_back(message(std::string(510,ch)+'\n'));
  runLogger(usb,messages,uart);
  require(usb.accepted==uart&&usbLost==0,"consecutive messages reordered/truncated");
}
void test_warning_sent_separately_from_payload(){
  reset();Endpoint usb;usb.capacity=16;usb.maxAccepted=11;usbLost=18;std::string uart;
  runLogger(usb,{message(std::string(510,'w')+'\n'),message("# FIN filas=83\n")},uart);
  require(usb.accepted=="# LOG_USB_PERDIDO total=18\n"+uart,"warning requires payload to fit or swallows it");
  require(usbLost==18,"warning generated additional false losses");
}
void test_timeout_bounded_uart_and_control_continue(){
  reset();Endpoint usb;usb.stalled=true;std::string uart;unsigned ticks=0;
  runLogger(usb,{message("first\n"),message("second\n"),message("status\n",false)},uart,{},[&]{
    if(millis()%20==0){++ticks;controlTick(.02f,0);}
  });
  require(usb.accepted.empty()&&usbLost==3,"real stalled messages not counted");
  require(millis()>=750&&millis()<800,"USB stall has no finite deadline");
  require(ticks>=30&&motorPwm==0&&state==State::IDLE,"cooperative waits prevent control progress");
  require(logLost==0,"USB stall incorrectly changes UART loss counter");
}
void test_partial_timeout_resynchronizes(){
  reset();Endpoint usb;std::string uart;bool first=true;
  usb.limit=[&](size_t n){if(first){first=false;usb.resumeMs=300;return size_t(5);}return n;};
  runLogger(usb,{message("ABCDEFGHIJK\n"),message("SECOND\n")},uart);
  require(usb.accepted=="ABCDE\n# LOG_USB_PERDIDO total=1\nSECOND\n","truncated prefix not isolated on recovery");
  require(usbLost==1,"timeout counted incorrectly");
}
void test_disconnected_usb_preserves_uart(){
  reset();Endpoint usb;usb.connected=false;std::string uart;
  runLogger(usb,{message("boot\n",false),message("row\n"),message("fin\n")},uart);
  require(usb.accepted.empty()&&usbLost==2,"disconnected experiment losses missing");
  require(millis()<=3,"closed optional USB stalls UART queue");
}
void test_disconnect_mid_message_then_reconnect(){
  reset();Endpoint usb;std::string uart;bool first=true;
  usb.limit=[&](size_t n){if(first){first=false;usb.connected=false;return size_t(7);}return n;};
  runLogger(usb,{message("ABCDEFGHIJK\n"),message("RECONNECTED\n")},uart,[&](size_t index){if(index==1)usb.connected=true;});
  require(usb.accepted=="ABCDEFG\n# LOG_USB_PERDIDO total=1\nRECONNECTED\n","reconnection corrupts next line");
  require(usbLost==1,"disconnect not counted once");
}
void test_connected_status_loss_counted(){
  reset();Endpoint usb;usb.stalled=true;std::string uart;
  runLogger(usb,{message("# ESTADO estado=IDLE pwm=0\n",false)},uart);
  require(usbLost==1,"connected idle status loss remains silent");
}
void test_synthetic_83_rows_with_group_bursts(){
  reset();Endpoint usb;usb.capacity=64;usb.maxAccepted=19;usb.zeroEvery=5;std::string uart;
  std::vector<LogMessage> messages={message("# INICIO modo=TESTMOTOR secuencias=1\n"),message("t_ms,ref,w,e,u,rpm,pulsos,periodo_us,nuevo,edad_ms,valido,cota,pwm,servo_us,estado,modo,huecos,descartes,atraso_us,log_perdido,t_us,edad_us,ppr\n")};
  for(unsigned i=1;i<=83;++i){
    if(i==36||i==44||i==52||i==60||i==64||i==72)
      messages.push_back(message("# RPM_GRUPO t_us="+std::to_string(i*20000)+" pulsos=24 rpm=77.42 min_us=90000 max_us=110000 calidad=1 bruto_seguro=1 valido=1 flancos=24 cortos=0 min_high_us=10000 min_low_us=10000\n"));
    messages.push_back(message("# FILA seq="+std::to_string(i)+"\n"+std::to_string(i*20)+",0.0000,8.1074,8.1074,0.0000,77.42,24,96875,1,6,1,0,110,1200,WARM,TESTMOTOR,0,0,10,0,"+std::to_string(i*20000)+",6000,8\n"));
  }
  messages.push_back(message("# FIN modo=TESTMOTOR perdidas=0 filas=83\n"));
  runLogger(usb,messages,uart);
  require(usb.accepted==uart,"83-row synthetic fixture loses rows or group messages");
  require(usbLost==0&&logLost==0,"synthetic workload has transport losses");
  for(unsigned i:{36,44,52,60,64})require(usb.accepted.find("# FILA seq="+std::to_string(i)+"\n")!=std::string::npos,"historically missing sequence not delivered");
}
void test_producer_never_waits_for_usb(){
  reset();Serial.connectedHook=[]()->bool{throw std::runtime_error("producer inspects USB");};
  Serial.writeHook=[](const uint8_t*,size_t)->size_t{throw std::runtime_error("producer writes USB");};
  for(unsigned i=0;i<200;++i)logf("# event %u\n",i);
  require(logs.size()==200&&fakeNow==0&&lastQueueSendWait==0,"logf no longer enqueues with zero wait");
}
void test_logger_shares_usb_isr_core(){
  reset();setup();
  require(lastCreatedTaskCore==ARDUINO_RUNNING_CORE,"logger and USB ISR remain on different cores");
  require(motorPwm==0&&state==State::IDLE,"setup started an actuator");
}
int main(){
  struct Test{const char *name;void(*run)();};
  const Test tests[]={
    {"message_larger_than_usb_buffer",test_message_larger_than_usb_buffer},
    {"temporary_backpressure_retries",test_temporary_backpressure_retries},
    {"partial_writes_resume_suffix",test_partial_writes_resume_suffix},
    {"zero_length_writes_retry",test_zero_length_writes_retry},
    {"consecutive_long_messages",test_consecutive_long_messages},
    {"warning_sent_separately_from_payload",test_warning_sent_separately_from_payload},
    {"timeout_bounded_uart_and_control_continue",test_timeout_bounded_uart_and_control_continue},
    {"partial_timeout_resynchronizes",test_partial_timeout_resynchronizes},
    {"disconnected_usb_preserves_uart",test_disconnected_usb_preserves_uart},
    {"disconnect_mid_message_then_reconnect",test_disconnect_mid_message_then_reconnect},
    {"connected_status_loss_counted",test_connected_status_loss_counted},
    {"synthetic_83_rows_with_group_bursts",test_synthetic_83_rows_with_group_bursts},
    {"producer_never_waits_for_usb",test_producer_never_waits_for_usb},
    {"logger_shares_usb_isr_core",test_logger_shares_usb_isr_core},
  };
  for(const auto &test:tests){try{test.run();std::cout<<"PASS: "<<test.name<<'\n';}
    catch(const std::exception &error){std::cerr<<"FAIL: "<<test.name<<": "<<error.what()<<'\n';return 1;}}
  std::cout<<"PASS: 14 logger tests; synthetic workload is not a physical trial\n";
}
