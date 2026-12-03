#pragma once
typedef int ledc_mode_t; typedef int ledc_channel_t; typedef int ledc_timer_t;
enum{LEDC_LOW_SPEED_MODE=0,LEDC_CHANNEL_0=0,LEDC_CHANNEL_2=2,LEDC_TIMER_0=0,LEDC_TIMER_1=1,LEDC_TIMER_8_BIT=8,LEDC_TIMER_14_BIT=14,LEDC_AUTO_CLK=0,LEDC_INTR_DISABLE=0};
struct ledc_timer_config_t{int speed_mode,timer_num,duty_resolution,freq_hz,clk_cfg;};
struct ledc_channel_config_t{int gpio_num,speed_mode,channel,intr_type,timer_sel;};
int ledc_set_duty_and_update(int,int,uint32_t,int); int ledc_stop(int,int,int); int ledc_timer_config(const ledc_timer_config_t*); int ledc_channel_config(const ledc_channel_config_t*); int ledc_fade_func_install(int);
