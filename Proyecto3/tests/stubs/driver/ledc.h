#pragma once
#include <Arduino.h>
using ledc_mode_t=int;using ledc_channel_t=int;
constexpr int LEDC_LOW_SPEED_MODE=0,LEDC_CHANNEL_0=0,LEDC_CHANNEL_2=2,
LEDC_TIMER_0=0,LEDC_TIMER_1=1,LEDC_TIMER_8_BIT=8,LEDC_TIMER_14_BIT=14,
LEDC_AUTO_CLK=0,LEDC_INTR_DISABLE=0;
struct ledc_timer_config_t{int speed_mode,timer_num,duty_resolution,freq_hz,clk_cfg;};
struct ledc_channel_config_t{int gpio_num,speed_mode,channel,intr_type,timer_sel;};
inline int ledc_set_duty_and_update(int,int channel,uint32_t value,int){
  actions.push_back(std::string(channel==0?"motor:":"servo:")+std::to_string(value));
  if(failChannel==channel){failChannel=-1;return -1;}return ESP_OK;
}
inline int ledc_stop(int,int channel,int){actions.push_back(channel==0?"stop_motor":"stop_servo");return ESP_OK;}
inline int ledc_timer_config(ledc_timer_config_t*){return ESP_OK;}
inline int ledc_channel_config(ledc_channel_config_t*){return ESP_OK;}
inline int ledc_fade_func_install(int){return ESP_OK;}
