#pragma once
// Host-only peripherals. No serial ports or physical GPIO are opened.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>
#include <functional>
using std::min;using std::max;
#define constrain(x,a,b) ((x)<(a)?(a):((x)>(b)?(b):(x)))
#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define ESP_OK 0
#define pdTRUE 1
#define pdPASS 1
#define portMAX_DELAY 0
#define portMUX_INITIALIZER_UNLOCKED 0
// Optional deterministic interleaving immediately before acquiring the lock.
inline std::function<void()> criticalEnterHook;
inline unsigned criticalDepth=0;
inline void enterCritical(){if(criticalEnterHook){auto fn=criticalEnterHook;criticalEnterHook=nullptr;fn();}++criticalDepth;}
#define portENTER_CRITICAL(x) enterCritical()
#define portEXIT_CRITICAL(x) (--criticalDepth)
#define CONFIG_IDF_TARGET_ESP32S3 1
#define ARDUINO_USB_MODE 1
#define ARDUINO_USB_CDC_ON_BOOT 1
#define ARDUINO_RUNNING_CORE 1
using esp_err_t=int;using portMUX_TYPE=int;using QueueHandle_t=void*;
inline uint32_t fakeNow=1000000;
inline std::vector<std::string> actions,logs;
inline int failChannel=-1;
inline std::function<uint32_t()> millisHook;
inline uint32_t micros(){return fakeNow;}
inline uint32_t millis(){return millisHook?millisHook():fakeNow/1000;}
inline std::function<void(int)> delayHook;
inline void delay(int ms){if(delayHook)delayHook(ms);}
inline void digitalWrite(int,int){}
inline void pinMode(int,int){}
inline int sensorLevel=HIGH;
inline int digitalRead(int){return sensorLevel;}
struct Stream {
  std::string input;
  std::function<bool()> connectedHook;
  std::function<int()> availableWriteHook;
  std::function<size_t(const uint8_t*,size_t)> writeHook;
  uint32_t txTimeout=0;
  int available(){return int(input.size());}
  int read(){char c=input.front();input.erase(0,1);return c;}
  operator bool()const{return connectedHook?connectedHook():true;}
  int availableForWrite(){return availableWriteHook?availableWriteHook():4096;}
  size_t write(const uint8_t* p,size_t n){return writeHook?writeHook(p,n):n;}
  void setTxTimeoutMs(uint32_t ms){txTimeout=ms;}
  void begin(int){}void setTxBufferSize(int){}
};
inline Stream Serial,Serial0;
inline int lastQueueSendWait=-1;
inline int xQueueSend(QueueHandle_t,const void *p,int wait){lastQueueSendWait=wait;logs.emplace_back(static_cast<const char*>(p));return pdTRUE;}
inline std::function<int(void*)> queueReceiveHook;
inline int xQueueReceive(QueueHandle_t,void* p,int){return queueReceiveHook?queueReceiveHook(p):0;}
inline QueueHandle_t xQueueCreate(int,int){return reinterpret_cast<void*>(1);}
inline int lastCreatedTaskCore=-1;
inline int xTaskCreatePinnedToCore(void(*)(void*),const char*,int,void*,int,void*,int core){lastCreatedTaskCore=core;return pdPASS;}
