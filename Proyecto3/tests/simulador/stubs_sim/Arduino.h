#pragma once
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <cstdio>
#include <algorithm>
using std::min; using std::max;
#define CONFIG_IDF_TARGET_ESP32S3 1
#define ARDUINO_USB_MODE 1
#define ARDUINO_USB_CDC_ON_BOOT 1
#define HIGH 1
#define LOW 0
#define INPUT_PULLUP 2
#define OUTPUT 1
#define constrain(x,a,b) ((x)<(a)?(a):((x)>(b)?(b):(x)))
uint32_t micros(); uint32_t millis(); void delay(uint32_t);
int digitalRead(int); void digitalWrite(int,int); void pinMode(int,int);
struct Stream{int available();int read();size_t write(const uint8_t*,size_t);int availableForWrite();explicit operator bool();void begin(long);void setTxBufferSize(int);void setTxTimeoutMs(uint32_t){}};
#define ARDUINO_RUNNING_CORE 1
extern Stream Serial, Serial0;
typedef int esp_err_t; enum{ESP_OK=0};
typedef int portMUX_TYPE;
#define portMUX_INITIALIZER_UNLOCKED 0
void portENTER_CRITICAL(portMUX_TYPE*); void portEXIT_CRITICAL(portMUX_TYPE*);
typedef void* QueueHandle_t; typedef int BaseType_t;
#define pdTRUE 1
#define pdPASS 1
#define portMAX_DELAY 0xffffffff
QueueHandle_t xQueueCreate(int,int); BaseType_t xQueueSend(QueueHandle_t,const void*,uint32_t); BaseType_t xQueueReceive(QueueHandle_t,void*,uint32_t);
BaseType_t xTaskCreatePinnedToCore(void(*)(void*),const char*,int,void*,int,void*,int);
